// lesson_score.rs — детерминированная оценка урока. Внешний ИИ не требуется.
use serde_json::{json, Value};

pub struct Criterion { pub id: String, pub title: String, pub expected: String, pub actual: String, pub ok: bool }

fn num(v: Option<&Value>) -> Option<f64> { v.and_then(|x| x.as_f64()) }
fn text(v: Option<&Value>) -> String { v.and_then(|x| x.as_str()).unwrap_or("").to_string() }
fn show(v: Option<&Value>) -> String { match v { Some(x) => x.to_string(), None => String::from("—") } }
fn arr(v: Option<&Value>) -> Vec<Value> { v.and_then(|x| x.as_array()).cloned().unwrap_or_default() }

fn add(out: &mut Vec<Criterion>, id: &str, title: &str, expected: String, actual: String, ok: bool) {
    out.push(Criterion { id: id.to_string(), title: title.to_string(), expected, actual, ok });
}

fn padding_ok(expected: Option<f64>, observed: Option<&Value>) -> bool {
    let list = arr(observed);
    list.len() == 4 && expected.is_some() && list.iter().all(|x| x.as_f64() == expected)
}

fn score_padding(spec: &Value, obs: &Value, out: &mut Vec<Criterion>) {
    let want_dir = text(spec.get("direction"));
    let got_dir = text(obs.get("direction"));
    add(out, "direction", "Направление раскладки", want_dir.clone(), got_dir.clone(),
        !want_dir.is_empty() && want_dir == got_dir);
    let want_gap = num(spec.get("spacing"));
    let got_gap = num(obs.get("spacing"));
    add(out, "spacing", "Интервал между элементами", show(spec.get("spacing")), show(obs.get("spacing")),
        want_gap.is_some() && want_gap == got_gap);
    let want_pad = num(spec.get("padding"));
    add(out, "padding", "Отступы от границ", show(spec.get("padding")), show(obs.get("padding")),
        padding_ok(want_pad, obs.get("padding")));
    let want = arr(spec.get("children"));
    let have = arr(obs.get("children"));
    add(out, "count", "Число элементов", want.len().to_string(), have.len().to_string(),
        !want.is_empty() && want.len() == have.len());
    let mut matched = 0usize;
    for w in &want {
        let name = text(w.get("name"));
        if let Some(h) = have.iter().find(|x| text(x.get("name")) == name) {
            if num(w.get("width")) == num(h.get("width")) && num(w.get("height")) == num(h.get("height")) { matched += 1; }
        }
    }
    add(out, "children", "Имена и размеры элементов", want.len().to_string(), matched.to_string(),
        !want.is_empty() && matched == want.len());
}

fn score_grid(spec: &Value, obs: &Value, out: &mut Vec<Criterion>) {
    let mode = text(obs.get("layoutMode"));
    add(out, "mode", "Режим сетки", String::from("GRID"), mode.clone(), mode == "GRID");
    let w = num(obs.get("width"));
    let allowed = w.is_some() && (w == num(spec.get("width")) || w == num(spec.get("secondWidth")));
    add(out, "width", "Ширина контейнера", show(spec.get("width")) + " / " + &show(spec.get("secondWidth")), show(obs.get("width")), allowed);
    add(out, "columns", "Число колонок", show(spec.get("columns")), show(obs.get("gridColumnCount")),
        num(spec.get("columns")).is_some() && num(spec.get("columns")) == num(obs.get("gridColumnCount")));
    let gutter = num(spec.get("gutter"));
    let gaps = gutter.is_some() && num(obs.get("gridColumnGap")) == gutter && num(obs.get("gridRowGap")) == gutter;
    add(out, "gutter", "Промежутки сетки", show(spec.get("gutter")),
        show(obs.get("gridColumnGap")) + " / " + &show(obs.get("gridRowGap")), gaps);
    add(out, "margin", "Внешние отступы", show(spec.get("margin")), show(obs.get("padding")),
        padding_ok(num(spec.get("margin")), obs.get("padding")));
    let rows = arr(obs.get("gridRowSizes"));
    let height = num(spec.get("rowHeight"));
    let tracks = !rows.is_empty() && height.is_some() && rows.iter().all(|t| num(t.get("value")) == height);
    add(out, "rowHeight", "Высота строк", show(spec.get("rowHeight")), rows.len().to_string(), tracks);
    let tiles = arr(spec.get("tiles"));
    let have = arr(obs.get("children"));
    let mut placed = 0usize;
    for t in &tiles {
        let name = text(t.get("name"));
        if let Some(h) = have.iter().find(|x| text(x.get("name")) == name) {
            if num(t.get("row")) == num(h.get("row")) && num(t.get("col")) == num(h.get("col")) && num(t.get("span")) == num(h.get("span")) { placed += 1; }
        }
    }
    add(out, "tiles", "Размещение плиток", tiles.len().to_string(), placed.to_string(),
        !tiles.is_empty() && placed == tiles.len());
}

fn score_reflow(spec: &Value, obs: &Value, out: &mut Vec<Criterion>) {
    let mode = text(obs.get("layoutMode"));
    add(out, "mode", "Вертикальная раскладка", String::from("VERTICAL"), mode.clone(), mode == "VERTICAL");
    let w = num(obs.get("width"));
    let allowed = w.is_some() && (w == num(spec.get("width")) || w == num(spec.get("secondWidth")));
    add(out, "width", "Ширина карточки", show(spec.get("width")) + " / " + &show(spec.get("secondWidth")), show(obs.get("width")), allowed);
    add(out, "padding", "Отступы карточки", show(spec.get("padding")), show(obs.get("padding")),
        padding_ok(num(spec.get("padding")), obs.get("padding")));
    let want_text = text(spec.get("characters"));
    let children = arr(obs.get("children"));
    let node = children.iter().find(|x| text(x.get("type")) == "TEXT");
    let got_text = node.map(|x| text(x.get("characters"))).unwrap_or_default();
    add(out, "text", "Текст без потерь", format!("{} символов", want_text.chars().count()),
        format!("{} символов", got_text.chars().count()), !want_text.is_empty() && want_text == got_text);
    let resize = node.map(|x| text(x.get("textAutoResize"))).unwrap_or_default();
    add(out, "autoResize", "Высота по содержимому", String::from("HEIGHT"), resize.clone(), resize == "HEIGHT");
    let fill = node.map(|x| text(x.get("horizontalSizing"))).unwrap_or_default();
    add(out, "fill", "Ширина по контейнеру", String::from("FILL"), fill.clone(), fill == "FILL");
    let clean = node.map(|x| x.get("missingFont").and_then(|v| v.as_bool()) == Some(false)
        && x.get("visible").and_then(|v| v.as_bool()) == Some(true)).unwrap_or(false);
    add(out, "readable", "Шрифт доступен и слой видим", String::from("true"), clean.to_string(), clean);
}

fn score_variable(spec: &Value, obs: &Value, out: &mut Vec<Criterion>) {
    let want_name = text(spec.get("variableName"));
    let got_name = text(obs.get("variableName"));
    add(out, "name", "Имя переменной", want_name.clone(), got_name.clone(),
        !want_name.is_empty() && want_name == got_name);
    let value = text(obs.get("value")).to_uppercase();
    let first = text(spec.get("initialColor")).to_uppercase();
    let second = text(spec.get("secondColor")).to_uppercase();
    add(out, "value", "Значение из задания", first.clone() + " / " + &second, value.clone(),
        !value.is_empty() && (value == first || value == second));
    let items = arr(spec.get("items"));
    let children = arr(obs.get("children"));
    add(out, "count", "Число связанных слоёв", items.len().to_string(), children.len().to_string(),
        !items.is_empty() && items.len() == children.len());
    let ids: Vec<String> = children.iter().map(|x| text(x.get("aliasId"))).collect();
    let shared = !ids.is_empty() && !ids[0].is_empty() && ids.iter().all(|x| x == &ids[0]);
    add(out, "shared", "Одна переменная на все слои", String::from("один alias"),
        format!("{} разных", ids.iter().collect::<std::collections::BTreeSet<_>>().len()), shared);
    let bound = !children.is_empty() && children.iter().all(|x| text(x.get("resolvedColor")).to_uppercase() == value);
    add(out, "resolved", "Цвет разрешён во всех слоях", value.clone(),
        format!("{} слоёв", children.len()), bound);
}

fn measure_key(v: &Value) -> bool {
    match v.as_object() {
        Some(o) => ["layoutMode","padding","children","gridColumnCount","gridRowSizes","variableName","textAutoResize"]
            .iter().any(|k| o.contains_key(*k)),
        None => false,
    }
}

pub fn measurements(v: &Value) -> Value {
    fn walk(v: &Value, depth: u32) -> Option<Value> {
        if depth > 6 { return None; }
        if let Some(s) = v.as_str() {
            if let Ok(parsed) = serde_json::from_str::<Value>(s) { return walk(&parsed, depth + 1); }
            return None;
        }
        if measure_key(v) { return Some(v.clone()); }
        if let Some(o) = v.as_object() {
            for key in ["data","result","receipt","observe","observation","payload","value","measurements"] {
                if let Some(inner) = o.get(key) {
                    if let Some(found) = walk(inner, depth + 1) { return Some(found); }
                }
            }
            for (_, inner) in o {
                if let Some(found) = walk(inner, depth + 1) { return Some(found); }
            }
        }
        if let Some(a) = v.as_array() {
            for inner in a {
                if let Some(found) = walk(inner, depth + 1) { return Some(found); }
            }
        }
        None
    }
    walk(v, 0).unwrap_or_else(|| v.clone())
}
pub fn score(spec: &Value, obs: &Value) -> Value {
    let obs = measurements(obs);
    let obs = &obs;
    let mut out: Vec<Criterion> = Vec::new();
    let kind = text(spec.get("kind"));
    if kind == "grid_resize" { score_grid(spec, obs, &mut out); }
    else if kind == "text_reflow" { score_reflow(spec, obs, &mut out); }
    else if kind == "shared_variable" { score_variable(spec, obs, &mut out); }
    else { score_padding(spec, obs, &mut out); }
    let total = out.len();
    let passed = out.iter().filter(|c| c.ok).count();
    let percent = if total == 0 { 0 } else { passed * 100 / total };
    let criteria: Vec<Value> = out.iter().map(|c| json!({
        "id": c.id, "title": c.title, "expected": c.expected, "actual": c.actual, "ok": c.ok
    })).collect();
    let todo: Vec<Value> = out.iter().filter(|c| !c.ok).map(|c| json!({
        "title": c.title, "expected": c.expected, "actual": c.actual
    })).collect();
    json!({"criteria": criteria, "todo": todo, "total": total, "passed": passed,
           "percent": percent, "complete": total > 0 && passed == total})
}

#[cfg(test)]
mod score_tests {
    use super::score;
    use serde_json::json;

    #[test]
    fn padding_full_match_is_hundred() {
        let spec = json!({"direction":"HORIZONTAL","spacing":12,"padding":16,
            "children":[{"name":"A","width":80,"height":40},{"name":"B","width":80,"height":40}]});
        let obs = json!({"direction":"HORIZONTAL","spacing":12,"padding":[16,16,16,16],
            "children":[{"name":"A","width":80,"height":40},{"name":"B","width":80,"height":40}]});
        let r = score(&spec, &obs);
        assert_eq!(r["percent"], 100);
        assert_eq!(r["complete"], true);
    }

    #[test]
    fn wrong_padding_is_not_complete() {
        let spec = json!({"direction":"HORIZONTAL","spacing":12,"padding":16,
            "children":[{"name":"A","width":80,"height":40},{"name":"B","width":80,"height":40}]});
        let obs = json!({"direction":"HORIZONTAL","spacing":12,"padding":[16,8,16,8],
            "children":[{"name":"A","width":80,"height":40},{"name":"B","width":80,"height":40}]});
        let r = score(&spec, &obs);
        assert_eq!(r["complete"], false);
        assert!(r["percent"].as_u64().unwrap() < 100);
        assert!(!r["todo"].as_array().unwrap().is_empty());
    }

    #[test]
    fn reflow_requires_exact_text() {
        let spec = json!({"kind":"text_reflow","width":320,"secondWidth":1024,"padding":16,"characters":"полный текст урока"});
        let obs = json!({"kind":"text_reflow","layoutMode":"VERTICAL","width":1024,"padding":[16,16,16,16],
            "children":[{"type":"TEXT","characters":"обрезанный","textAutoResize":"HEIGHT","horizontalSizing":"FILL","missingFont":false,"visible":true}]});
        let r = score(&spec, &obs);
        assert_eq!(r["complete"], false);
    }

    #[test]
    fn variable_needs_one_alias_for_all() {
        let spec = json!({"kind":"shared_variable","variableName":"brand","initialColor":"#112233","secondColor":"#445566",
            "items":[{"name":"A"},{"name":"B"}]});
        let obs = json!({"kind":"shared_variable","variableName":"brand","value":"#445566",
            "children":[{"name":"A","aliasId":"v1","resolvedColor":"#445566"},{"name":"B","aliasId":"v2","resolvedColor":"#445566"}]});
        let r = score(&spec, &obs);
        assert_eq!(r["complete"], false);
    }

    #[test]
    fn empty_receipt_is_zero() {
        let r = score(&json!({}), &json!({}));
        assert_eq!(r["complete"], false);
        assert_eq!(r["percent"], 0);
    }
}
#[cfg(test)]
mod envelope_tests {
    use super::{measurements, score};
    use serde_json::json;

    fn spec() -> serde_json::Value {
        json!({"kind":"text_reflow","width":320,"secondWidth":1024,"padding":16,"characters":"текст урока"})
    }
    fn flat() -> serde_json::Value {
        json!({"layoutMode":"VERTICAL","width":1024,"padding":[16,16,16,16],
            "children":[{"type":"TEXT","characters":"текст урока","textAutoResize":"HEIGHT","horizontalSizing":"FILL","missingFont":false,"visible":true}]})
    }

    #[test]
    fn nested_data_envelope_is_unwrapped() {
        let wrapped = json!({"job":"abc","ok":true,"data":flat()});
        let r = score(&spec(), &wrapped);
        assert_eq!(r["percent"], 100, "criteria: {}", r["criteria"]);
    }

    #[test]
    fn double_encoded_string_is_unwrapped() {
        let inner = serde_json::to_string(&flat()).unwrap();
        let wrapped = json!({"receipt": inner});
        let r = score(&spec(), &wrapped);
        assert_eq!(r["percent"], 100);
    }

    #[test]
    fn array_of_receipts_is_unwrapped() {
        let wrapped = json!([{"status":"verified"}, {"observe": flat()}]);
        assert!(measurements(&wrapped).get("layoutMode").is_some());
        assert_eq!(score(&spec(), &wrapped)["percent"], 100);
    }

    #[test]
    fn empty_envelope_stays_zero() {
        let wrapped = json!({"status":"verified","evidenceRefs":["x"]});
        assert_eq!(score(&spec(), &wrapped)["complete"], false);
    }
}