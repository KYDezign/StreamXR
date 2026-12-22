// Снимки физических дисплеев Windows.
use base64::{engine::general_purpose::STANDARD as B64, Engine};
use screenshots::Screen;
use serde::Serialize;
use std::{ffi::OsString, io::{Cursor, Write}};
use tauri::Manager;

#[derive(Serialize)]
pub struct Display {
    id: u32,
    title: String,
    x: i32,
    y: i32,
    width: u32,
    height: u32,
}

#[derive(Serialize)]
pub struct Capture {
    id: u32,
    title: String,
    width: u32,
    height: u32,
    png_base64: String,
    bytes: usize,
    note: String,
}

fn displays() -> Result<Vec<Screen>, String> {
    Screen::all().map_err(|e| format!("Не удалось получить список дисплеев: {e}"))
}

fn info(s: &Screen) -> Display {
    let d = s.display_info;
    Display {
        id: d.id,
        title: format!("Дисплей {}{}", d.id, if d.is_primary { " (основной)" } else { "" }),
        width: d.width, height: d.height, x: d.x, y: d.y,
    }
}

fn png(id: Option<u32>) -> Result<(Display, Vec<u8>), String> {
    let screens = displays()?;
    let screen = screens.iter().find(|s| match id {
        Some(value) => s.display_info.id == value,
        None => s.display_info.is_primary,
    }).ok_or("Дисплей недоступен. Обновите список.")?;
    let img = screen.capture().map_err(|e| format!("Ошибка захвата: {e}"))?;
    let mut display = info(screen);
    (display.width, display.height) = img.dimensions();
    let mut buffer = Cursor::new(Vec::new());
    img.write_to(&mut buffer, image::ImageOutputFormat::Png).map_err(|e| e.to_string())?;
    Ok((display, buffer.into_inner()))
}

fn preview(id: Option<u32>) -> Result<Capture, String> {
    let (d, bytes) = png(id)?;
    Ok(Capture {
        id: d.id, title: d.title, width: d.width, height: d.height,
        bytes: bytes.len(), png_base64: B64.encode(bytes),
        note: "Снимок выбранного дисплея Windows.".into(),
    })
}

#[tauri::command]
pub async fn screen_list() -> Result<Vec<Display>, String> {
    Ok(displays()?.iter().map(info).collect())
}

#[tauri::command]
pub async fn screen_capture(id: u32) -> Result<Capture, String> {
    preview(Some(id))
}

#[tauri::command]
pub async fn screen_selfcheck() -> Result<Capture, String> {
    preview(None)
}

#[cfg(windows)]
async fn webview_png(app: &tauri::AppHandle) -> Result<Vec<u8>, String> {
    use webview2_com::CallDevToolsProtocolMethodCompletedHandler;
    use windows::core::w;

    let window = app.get_webview_window("main").ok_or("Окно СТРИМа недоступно.")?;
    let (tx, rx) = tokio::sync::oneshot::channel();
    window.with_webview(move |view| {
        let core = match unsafe { view.controller().CoreWebView2() } {
            Ok(core) => core,
            Err(error) => { let _ = tx.send(Err(error.to_string())); return; }
        };
        let completed = CallDevToolsProtocolMethodCompletedHandler::create(Box::new(move |status, response| {
            let _ = tx.send(status.map(|_| response).map_err(|error| error.to_string()));
            Ok(())
        }));
        let _ = unsafe {
            core.CallDevToolsProtocolMethod(
                w!("Page.captureScreenshot"),
                w!(r#"{"format":"png","fromSurface":true,"captureBeyondViewport":false}"#),
                &completed,
            )
        };
    }).map_err(|error| error.to_string())?;
    let result = tokio::time::timeout(std::time::Duration::from_secs(12), rx).await
        .map_err(|_| "Окно СТРИМа не вернуло снимок за 12 секунд.")?
        .map_err(|_| "Захват веб-интерфейса СТРИМа прерван.")??;
    let response: serde_json::Value = serde_json::from_str(&result).map_err(|error| error.to_string())?;
    B64.decode(response["data"].as_str().ok_or("WebView2 не вернул PNG.")?)
        .map_err(|error| error.to_string())
}

fn capture_id(value: &str) -> bool {
    value.len()==32 && value.bytes().all(|b| b.is_ascii_hexdigit())
}

pub(crate) fn cache_prefix(prefix: &str, run: Option<&str>) -> Result<Option<String>,String> {
    match run {
        Some(run) if capture_id(run)=>Ok(Some(format!("{prefix}{run}"))),
        Some(_)=>Err("Некорректный идентификатор серии PNG.".into()),
        None=>Ok(None),
    }
}

fn managed_capture(name:&str) -> Option<&str> {
    let stem=name.strip_suffix(".png")?;
    let suffix=stem.strip_prefix("asis_ref_b295_").or_else(||stem.strip_prefix("asis_b295_"))?;
    let (run,id)=suffix.split_once('_')?;
    (capture_id(run) && capture_id(id)).then_some(run)
}

// Резерв только для служебных экспортов. Именованные материалы и доказательства в бэклоге остаются в проекте.
fn trim_working_pngs(dir:&std::path::Path, backlog:&str, used:&[String], before:std::time::SystemTime, migrate:bool) -> Result<(usize,u64),String> {
    let mut candidates=Vec::new();
    for entry in std::fs::read_dir(dir).map_err(|e|e.to_string())? {
        let entry=entry.map_err(|e|e.to_string())?;
        let name=entry.file_name().to_string_lossy().into_owned();
        let Some((prefix,id))=name.strip_suffix(".png").and_then(|s|s.rsplit_once('_')) else {continue};
        if !capture_id(id) || !(prefix=="asis_work" || prefix=="asis_ref" || (migrate && prefix=="StreamXR___connectors_dev_panel_hidden__")) {continue;}
        if used.contains(&name) || backlog.contains(&name) || !entry.file_type().map_err(|e|e.to_string())?.is_file(){continue;}
        let meta=entry.metadata().map_err(|e|e.to_string())?;
        let time=meta.modified().map_err(|e|e.to_string())?;
        if time>=before {continue;}
        candidates.push((time,entry.path(),meta.len()));
    }
    candidates.sort_unstable_by(|a,b|b.cmp(a));
    let mut total=(0,0);
    let allowance=4usize.saturating_sub(used.iter().filter(|s|managed_capture(s).is_none()).count());
    for (_,path,bytes) in candidates.into_iter().skip(allowance) {
        if path.canonicalize().ok().as_ref()!=Some(&path){continue;}
        std::fs::remove_file(path).map_err(|e|e.to_string())?;
        total.0+=1;total.1+=bytes;
    }
    Ok(total)
}

#[tauri::command]
pub fn asis_prune(app:tauri::AppHandle, project_root:String,cache_run:String,started:u64,complete:bool,keep:Vec<String>) -> Result<serde_json::Value,String> {
    use std::collections::HashSet;
    use std::time::{Duration, UNIX_EPOCH};
    use std::io::BufRead;
    let dir=crate::files::project_png_dir(&app,&project_root,true)?;
    let pinned:HashSet<_>=keep.iter().collect();
    let boundary=UNIX_EPOCH.checked_add(Duration::from_millis(started)).ok_or("Неверное время серии")?;
    if !capture_id(&cache_run) || boundary>std::time::SystemTime::now() || (complete && (pinned.len()!=4 || keep.iter().filter(|s|s.starts_with("asis_ref_")).count()!=2))
        || (!complete && !keep.is_empty()) || keep.iter().any(|s| managed_capture(s)!=Some(cache_run.as_str()) || !dir.join(s).is_file()) {
        return Err("Не подтверждён комплект PNG текущего прогона.".into());
    }
    // Старые имена до маркировки серий удаляем только по чекам B295 и только в каталоге этого проекта.
    let mut historical=HashSet::new();
    let mut finished=HashSet::new();
    if complete {
        if let Ok(file)=std::fs::File::open(crate::journal_path(&app)?) {
            for line in std::io::BufReader::new(file).lines().map_while(Result::ok) {
                if !(line.contains("toolbar_review") || line.contains("png_cleanup")) || !line.contains("B295") {continue;}
                let Ok(event)=serde_json::from_str::<serde_json::Value>(&line) else {continue};
                if event["workTask"]!="B295" {continue;}
                if event["type"]=="png_cleanup" {
                    if let Some(run)=event["run"].as_str(){finished.insert(run.to_owned());}
                }
                if event["tool"]!="toolbar_review" {continue;}
                let Some(raw)=event["result"].as_str() else {continue};
                if let Ok(report)=serde_json::from_str::<serde_json::Value>(raw) {
                    for field in ["reference","candidate"] {if let Some(name)=report[field].as_str() {historical.insert(name.to_owned());}}
                }
            }
        }
    }
    let backlog=crate::core_store::sx_project_read(app.clone(),project_root.clone(),"backlog.json".into())?;
    let mut removed=0usize;
    let mut bytes=0u64;
    for entry in std::fs::read_dir(&dir).map_err(|e|e.to_string())? {
        let entry=entry.map_err(|e|e.to_string())?;
        let name=entry.file_name().to_string_lossy().into_owned();
        if pinned.contains(&name) || backlog.contains(&name) || !entry.file_type().map_err(|e|e.to_string())?.is_file(){continue;}
        let run=managed_capture(&name);
        let legacy=name.strip_suffix(".png").and_then(|s|s.rsplit_once('_')).is_some_and(|(prefix,id)|
            capture_id(id) && (prefix=="asis_ref" || prefix=="StreamXR___connectors_dev_panel_hidden__"));
        let meta=entry.metadata().map_err(|e|e.to_string())?;
        let obsolete=complete && meta.modified().is_ok_and(|t|t<boundary)
            && (run.is_some_and(|r|finished.contains(r) || meta.modified().ok().and_then(|t|boundary.duration_since(t).ok()).is_some_and(|d|d.as_secs()>86400)) || (legacy && historical.contains(&name)));
        if run!=Some(cache_run.as_str()) && !obsolete {continue;}
        let path=entry.path();
        if path.canonicalize().ok().as_ref()!=Some(&path) {continue;}
        std::fs::remove_file(&path).map_err(|e|e.to_string())?;
        removed+=1;bytes+=meta.len();
    }
    if complete {
        let (count,size)=trim_working_pngs(&dir,&backlog,&keep,boundary,true)?;
        removed+=count;bytes+=size;
    }
    Ok(serde_json::json!({"run":cache_run,"retained":keep.len(),"removed":removed,"bytesFreed":bytes}))
}

#[tauri::command]
pub async fn asis_reference(app: tauri::AppHandle, project_root: String, cache_run: Option<String>) -> Result<serde_json::Value, String> {
    #[cfg(not(windows))]
    return Err("Снимок веб-интерфейса доступен в Windows.".into());
    #[cfg(windows)]
    {
        let bytes = webview_png(&app).await?;
        let img = image::load_from_memory_with_format(&bytes, image::ImageFormat::Png).map_err(|e| e.to_string())?;
        let dir = crate::files::reference_png_dir(&app, &project_root, true)?;
        std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
        let prefix=cache_prefix("asis_ref_b295_",cache_run.as_deref())?.unwrap_or_else(||"asis_ref".into());
        let file = format!("{}_{}.png", prefix, uuid::Uuid::new_v4().simple());
        let path = dir.join(&file);
        std::fs::OpenOptions::new().write(true).create_new(true).open(&path)
            .and_then(|mut f| f.write_all(&bytes)).map_err(|e| e.to_string())?;
        Ok(serde_json::json!({ "file":file, "path": path, "width":img.width(), "height":img.height() }))
    }
}

fn read_asis_png(dir: &std::path::Path, name: &str) -> Result<image::RgbaImage, String> {
    if !name.ends_with(".png") || name.chars().count() > 180
        || !name.chars().all(|c| c.is_alphanumeric() || "._-".contains(c)) {
        return Err("Передайте имя PNG из папки экспорта СТРИМа.".into());
    }
    let path = dir.join(name).canonicalize().map_err(|e| e.to_string())?;
    let meta = path.metadata().map_err(|e| e.to_string())?;
    if path.parent() != Some(dir) || !meta.is_file() || meta.len() > 32 * 1024 * 1024 {
        return Err("PNG недоступен в папке экспорта СТРИМа.".into());
    }
    let mut reader = image::io::Reader::with_format(
        std::io::BufReader::new(std::fs::File::open(path).map_err(|e| e.to_string())?), image::ImageFormat::Png,
    );
    let mut limits = image::io::Limits::default();
    limits.max_image_width = Some(8192);
    limits.max_image_height = Some(8192);
    limits.max_alloc = Some(128 * 1024 * 1024);
    reader.limits(limits);
    reader.decode().map(|img| img.to_rgba8()).map_err(|e| e.to_string())
}

// Две точки редактируемого градиента получаем из свободного фона в строках верхней панели.
fn toolbar_background(image: &image::RgbaImage, area: [u32;4], regions: &[(String,[u32;4])]) -> Option<[String;2]> {
    let [x,y,w,h] = area;
    let right = x.checked_add(w)?.min(image.width());
    let bottom = y.checked_add(h)?.min(image.height());
    if right <= x.saturating_add(4) || bottom <= y.saturating_add(4) { return None; }
    let controls: Vec<_> = regions.iter().filter(|(name,_)| name.starts_with("toolbar/")).collect();
    let mut samples = Vec::new();
    for row in ((y+1)..(bottom-2)).step_by((h/45).max(1) as usize) {
        let mut colors = [Vec::new(),Vec::new(),Vec::new()];
        for col in ((x+2)..(right-2)).step_by((w/160).max(1) as usize) {
            if controls.iter().any(|(_, [cx,cy,cw,ch])| col>=cx.saturating_sub(4) && col<cx.saturating_add(*cw).saturating_add(4)
                && row>=cy.saturating_sub(4) && row<cy.saturating_add(*ch).saturating_add(4)) {continue;}
            let pixel = image.get_pixel(col,row);
            for channel in 0..3 {colors[channel].push(pixel[channel]);}
        }
        if colors[0].len()<5 {continue;}
        let median = colors.map(|mut channel| {channel.sort_unstable(); f64::from(channel[channel.len()/2])});
        samples.push((f64::from(row-y)/f64::from(h),median));
    }
    if samples.len()<4 {return None;}
    let n=samples.len() as f64;
    let mean=samples.iter().map(|(t,_)| t).sum::<f64>()/n;
    let variance=samples.iter().map(|(t,_)| (t-mean).powi(2)).sum::<f64>();
    if variance/n < 0.025 {return None;}
    let mut endpoints=[String::from("#"),String::from("#")];
    for channel in 0..3 {
        let avg=samples.iter().map(|(_,rgb)| rgb[channel]).sum::<f64>()/n;
        let slope=samples.iter().map(|(t,rgb)| (t-mean)*(rgb[channel]-avg)).sum::<f64>()/variance;
        for (index, stop) in endpoints.iter_mut().enumerate() {
            let value=(avg+slope*(index as f64-mean)).round().clamp(0.0,255.0) as u8;
            stop.push_str(&format!("{value:02x}"));
        }
    }
    Some(endpoints)
}

#[tauri::command]
pub async fn asis_compare(app: tauri::AppHandle, reference: String, candidate: String, project_root: String, regions: Option<Vec<(String, [u32; 4])>>) -> Result<serde_json::Value, String> {
    if !reference.starts_with("asis_ref_") || candidate.starts_with("asis_ref_") {
        return Err("Для сравнения нужен эталон окна и отдельный PNG из Figma.".into());
    }
    let dir = crate::files::reference_png_dir(&app, &project_root, false)?;
    let ordinary=managed_capture(&reference).is_none() && candidate.starts_with("asis_work_");
    let backlog=if ordinary {crate::core_store::sx_project_read(app.clone(),project_root.clone(),"backlog.json".into()).ok()} else {None};
    tauri::async_runtime::spawn_blocking(move || {
        let left = read_asis_png(&dir, &reference)?;
        let right = read_asis_png(&dir, &candidate)?;
        let (width, height) = left.dimensions();
        if left.dimensions() != right.dimensions() {
            return Ok(serde_json::json!({"exact":false, "reason":"Разный размер изображений",
                "referenceSize":[width,height], "candidateSize":[right.width(),right.height()]}));
        }
        let mut changed = 0u64;
        let mut tiles = [[0u32; 4]; 4];
        for ((x, y, a), b) in left.enumerate_pixels().zip(right.pixels()) {
            if a != b {
                changed += 1;
                tiles[(y * 4 / height) as usize][(x * 4 / width) as usize] += 1;
            }
        }
        let mut by_region = Vec::new();
        let regions = regions.unwrap_or_default();
        let background = regions.iter().find(|(name,_)| name=="toolbar")
            .and_then(|(_,area)| toolbar_background(&left, *area, &regions));
        for (name, [x, y, w, h]) in regions.into_iter().take(192) {
            let end_x = x.saturating_add(w).min(width);
            let end_y = y.saturating_add(h).min(height);
            if x >= end_x || y >= end_y { continue; }
            let mut count = 0u64;
            for row in y..end_y {
                for col in x..end_x {
                    if left.get_pixel(col, row) != right.get_pixel(col, row) { count += 1; }
                }
            }
            let mut palette = None;
            if (name=="badge/fill" || name=="badge/border") && u64::from(end_x-x)*u64::from(end_y-y)<=16384 {
                let mut colors = std::collections::BTreeMap::new();
                for row in y..end_y { for col in x..end_x {
                    let a=left.get_pixel(col,row).0;
                    let b=right.get_pixel(col,row).0;
                    *colors.entry(([a[0],a[1],a[2]],[b[0],b[1],b[2]])).or_insert(0u32)+=1;
                }}
                if let Some(((reference,candidate),votes))=colors.into_iter().max_by_key(|entry|entry.1) {
                    palette=Some(serde_json::json!({"reference":reference,"candidate":candidate,"votes":votes}));
                }
            }
            let mut shift = None;
            if name.starts_with("toolbar/") && !name.ends_with("box") && (end_x-x)*(end_y-y) < 100000 {
                let ink = |p: &image::Rgba<u8>| p[0].min(p[1]).min(p[2]) > 125 && p[3] > 200;
                let mut points = Vec::new();
                for yy in y..end_y { for xx in x..end_x {
                    if ink(right.get_pixel(xx,yy)) { points.push((xx as i64, yy as i64)); }
                }}
                if (12..12000).contains(&points.len()) {
                    let score = |dx:i64, dy:i64| points.iter().filter(|&&(xx,yy)| {
                        let (cx,cy)=(xx+dx,yy+dy);
                        cx>=x as i64 && cx<end_x as i64 && cy>=y as i64 && cy<end_y as i64
                            && ink(left.get_pixel(cx as u32,cy as u32))
                    }).count();
                    let base=score(0,0);
                    let mut best=(base,0,0);
                    for dy in -5..=5 { for dx in -5..=5 {
                        let s=score(dx,dy);
                        if s>best.0 { best=(s,dx,dy); }
                    }}
                    if best.0 > base + 8 && best.0 * 100 > base * 115 { shift=Some([best.1,best.2]); }
                }
            }
            by_region.push(serde_json::json!({"region":name, "changed":count,"textShift":shift, "palette":palette, "pixels":u64::from(end_x-x)*u64::from(end_y-y)}));
        }
        if let Some(backlog)=backlog {
            // Соседнему активному экспорту даём завершить измерение.
            let cutoff=std::time::SystemTime::now()-std::time::Duration::from_secs(60);
            trim_working_pngs(&dir,&backlog,&[reference,candidate],cutoff,false)?;
        }
        let total = u64::from(width) * u64::from(height);
        Ok(serde_json::json!({"exact": changed == 0, "size":[width,height], "changedPixels":changed,
            "toolbarBackground":background, "totalPixels":total, "matchPercent":100.0 * (total-changed) as f64 / total as f64, "changedByTile":tiles, "byRegion":by_region}))
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
pub fn asis_atlas_previous(app:tauri::AppHandle,project_root:String)->Result<serde_json::Value,String>{
    let dir=crate::files::project_png_dir(&app,&project_root,true)?;
    let report=dir.parent().ok_or("Нет каталога отчёта")?.join("atlas-review.json");
    if !dir.join("StreamXR-ASIS-review.png").is_file() || !report.is_file(){return Ok(serde_json::Value::Null);}
    serde_json::from_slice(&std::fs::read(report).map_err(|e|e.to_string())?).map_err(|e|e.to_string())
}

#[tauri::command]
pub async fn asis_atlas_sheet(app:tauri::AppHandle,project_root:String,cache_run:String,pairs:Vec<[String;2]>,slots:Option<Vec<i32>>) -> Result<String,String> {
    let dir=crate::files::project_png_dir(&app,&project_root,true)?;
    let slots=slots.unwrap_or_else(||(0..pairs.len() as i32).collect());
    if slots.is_empty() || slots.len()>80 || slots.iter().any(|&n|n < -80 || n>=pairs.len() as i32) || !capture_id(&cache_run) || pairs.len()>80 || pairs.iter().flatten().any(|s|managed_capture(s)!=Some(cache_run.as_str())) {
        return Err("Не подтверждены пары снимков атласа.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let mut sheet=image::RgbaImage::from_pixel(3*460,((slots.len() as u32+2)/3)*160,image::Rgba([32,35,40,255]));
        let prior=if slots.iter().any(|&s|s<0){Some(image::open(dir.join("StreamXR-ASIS-review.png")).map_err(|e|e.to_string())?.to_rgba8())}else{None};
        for (i,&slot) in slots.iter().enumerate(){
            if slot<0{
                let img=prior.as_ref().ok_or("Нет прежнего атласа")?;
                let index=(-1-slot) as u32;
                if img.width()!=1380 || (index/3+1)*160>img.height(){return Err("Не совпали размеры прежнего атласа".into());}
                let tile=image::imageops::crop_imm(img,index%3*460,index/3*160,460,160).to_image();
                image::imageops::overlay(&mut sheet,&tile,(i%3*460) as i64,(i/3*160) as i64);continue;
            }
            let pair=&pairs[slot as usize];
            for (side,name) in pair.iter().enumerate(){
                let img=read_asis_png(&dir,name)?;
                let tile=image::DynamicImage::ImageRgba8(img).thumbnail(224,154).to_rgba8();
                image::imageops::overlay(&mut sheet,&tile,(i%3*460+side*227) as i64,(i/3*160) as i64);
            }
        }
        let name="StreamXR-ASIS-review.png";
        let stage=dir.join(format!(".atlas-{}.tmp",cache_run));
        sheet.save_with_format(&stage,image::ImageFormat::Png).map_err(|e|e.to_string())?;
        std::fs::rename(stage,dir.join(name)).map_err(|e|e.to_string())?;
        Ok::<_,String>(name.to_string())
    }).await.map_err(|e|e.to_string())?
}

#[tauri::command]
pub async fn asis_window(app: tauri::AppHandle, mode: Option<String>, restore: Option<serde_json::Value>) -> Result<serde_json::Value, String> {
    let window = app.get_webview_window("main").ok_or("Нет главного окна.")?;
    let err = |e: tauri::Error| e.to_string();
    if let Some(saved)=restore {
        window.set_fullscreen(false).map_err(err)?;
        window.unmaximize().map_err(err)?;
        window.set_zoom(1.0).map_err(err)?;
        window.set_decorations(saved["decorated"].as_bool().unwrap_or(true)).map_err(err)?;
        if let (Some(w),Some(h))=(saved["width"].as_u64(),saved["height"].as_u64()){
            window.set_size(tauri::PhysicalSize::new(w as u32,h as u32)).map_err(err)?;
        }
        if let (Some(x),Some(y))=(saved["x"].as_i64(),saved["y"].as_i64()){
            window.set_position(tauri::PhysicalPosition::new(x as i32,y as i32)).map_err(err)?;
        }
    }
    if let Some(mode) = mode.as_deref() {
        match mode {
            "fhd" | "qhd" => {
                window.set_fullscreen(false).map_err(err)?;
                window.unmaximize().map_err(err)?;
                window.set_decorations(false).map_err(err)?;
                let (w,h)=if mode=="fhd"{(1920,1080)}else{(2560,1440)};
                window.set_size(tauri::PhysicalSize::new(w as u32,h as u32)).map_err(err)?;
                window.set_zoom(1.0/window.scale_factor().map_err(err)?).map_err(err)?;
            }
            "normal" | "maximized" => {
                if window.is_fullscreen().map_err(err)? { window.set_fullscreen(false).map_err(err)?; }
                if mode == "maximized" { window.maximize().map_err(err)?; } else { window.unmaximize().map_err(err)?; }
            }
            "fullscreen" => window.set_fullscreen(true).map_err(err)?,
            _ => return Err("Неизвестный режим окна.".into()),
        }
    }
    let size = window.inner_size().map_err(err)?;
    let state = if window.is_fullscreen().map_err(err)? { "fullscreen" } else if window.is_maximized().map_err(err)? { "maximized" } else { "normal" };
    Ok(serde_json::json!({"mode":state,"decorated":window.is_decorated().map_err(err)?,"x":window.outer_position().map_err(err)?.x,"y":window.outer_position().map_err(err)?.y,"width":size.width,"height":size.height,"scale":window.scale_factor().map_err(err)?}))
}

// Одноразовый локальный вызов для внешнего помощника, без сервера и фонового захвата.
pub fn export(args: Vec<OsString>) -> Result<(), String> {
    if !(1..=2).contains(&args.len()) {
        return Err("Использование: streamxr.exe --screen-png НОВЫЙ_ФАЙЛ.png [ID дисплея]".into());
    }
    let id = args.get(1).map(|v| v.to_str().and_then(|s| s.parse::<u32>().ok())
        .ok_or("Некорректный ID дисплея")).transpose()?;
    let (_, bytes) = png(id)?;
    let mut file = std::fs::OpenOptions::new().write(true).create_new(true)
        .open(&args[0]).map_err(|e| e.to_string())?;
    file.write_all(&bytes).map_err(|e| e.to_string())
}
