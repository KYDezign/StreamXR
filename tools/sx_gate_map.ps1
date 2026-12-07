$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$log="$env:USERPROFILE\Desktop\sx_gate_map.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX GATE MAP " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8

Say "--- 1 ФУНКЦИЯ ПОСТАНОВКИ КОМАНДЫ ---"
$bp=Join-Path $repo 'frontend\src-tauri\src\figma_bridge.rs'
$l=Get-Content -LiteralPath $bp -Encoding UTF8
for($i=719;$i -le [Math]::Min(774,$l.Count-1);$i++){ "{0,4}: {1}" -f ($i+1), $l[$i] | ForEach-Object { Say $_ } }

Say ""
Say "--- 2 КТО ЕЁ ВЫЗЫВАЕТ ---"
$rs=@(Get-ChildItem (Join-Path $repo 'frontend\src-tauri\src') -File -Filter '*.rs' -EA SilentlyContinue)
foreach($x in $rs){
  $m=@(Select-String -LiteralPath $x.FullName -Pattern 'fn enqueue|enqueue\(|pub\(crate\) fn .*cmd|fn dispatch' -Encoding UTF8 -EA SilentlyContinue)
  foreach($h in $m){ Say ("  " + $x.Name + ":" + $h.LineNumber + "  " + $h.Line.Trim()) }
}

Say ""
Say "--- 3 ОТОБРАЖЕНИЕ ИНСТРУМЕНТ -> ВОЗМОЖНОСТЬ ---"
$gp=Join-Path $repo 'frontend\src-tauri\src\core_gate.rs'
$t=[System.IO.File]::ReadAllText($gp)
$bak=$t
$map = @"
pub fn capability_of(tool: &str, action: Option<&str>) -> String {
    if tool == "figma_eval" { return String::from("figma.eval"); }
    if matches!(tool, "figma_exam_apply" | "figma_exam_resize" | "figma_exam_update_variable") {
        return String::from("figma.exam.apply");
    }
    if matches!(tool, "figma_exam_observe" | "figma_exam_capabilities") {
        return String::from("figma.exam.observe");
    }
    if matches!(tool, "figma_page" | "figma_vars" | "figma_styles") {
        let read = matches!(action, None | Some("list") | Some("select") | Some("get") | Some("switch"));
        return String::from(if read { "figma.read" } else { "figma.write.scoped" });
    }
    if matches!(tool, "figma_create" | "figma_update" | "figma_delete" | "figma_prototype"
        | "figma_render_asis" | "figma_prune_asis" | "figma_ds_text" | "figma_local_gradients"
        | "figma_practice_target") {
        return String::from("figma.write.scoped");
    }
    if matches!(tool, "figma_tree" | "figma_info" | "figma_components" | "figma_design_context"
        | "figma_token_snapshot" | "figma_shot" | "figma_read_text" | "figma_session"
        | "figma_help" | "figma_study_notes" | "figma_select" | "figma_capabilities") {
        return String::from("figma.read");
    }
    String::from("figma.unknown")
}

"@
$tests = @"

#[cfg(test)]
mod capability_tests {
    use super::{capability_of, decide_in};
    use serde_json::Value;

    fn registry() -> Value {
        serde_json::from_str(r#"{
            "default":"deny",
            "actors":[
                {"id":"operator","grants":["*"],"denied":[]},
                {"id":"figma-bridge","grants":["figma.read","figma.exam.apply","figma.exam.observe","figma.write.scoped"],"denied":["figma.eval","shell.grant"]},
                {"id":"local-model","grants":["core.read","core.propose"],"denied":["core.write","shell.grant","figma.eval"]},
                {"id":"course-worker","grants":["core.read","core.write.learning"],"denied":["shell.grant","figma.eval","net.external"]}
            ],
            "forbiddenAlways":["self-grant","security-policy-change"]
        }"#).unwrap()
    }

    fn allowed(actor: &str, tool: &str, action: Option<&str>) -> bool {
        let cap = capability_of(tool, action);
        decide_in(&registry(), actor, &cap).0
    }

    #[test]
    fn eval_is_denied_for_every_programmatic_actor() {
        assert_eq!(capability_of("figma_eval", None), "figma.eval");
        assert!(!allowed("course-worker", "figma_eval", None));
        assert!(!allowed("local-model", "figma_eval", None));
        assert!(!allowed("figma-bridge", "figma_eval", None));
    }

    #[test]
    fn unknown_tool_is_denied() {
        assert_eq!(capability_of("figma_make_coffee", None), "figma.unknown");
        assert!(!allowed("figma-bridge", "figma_make_coffee", None));
    }

    #[test]
    fn reading_is_allowed_for_bridge() {
        assert!(allowed("figma-bridge", "figma_tree", None));
        assert!(allowed("figma-bridge", "figma_design_context", None));
        assert!(allowed("figma-bridge", "figma_page", Some("list")));
    }

    #[test]
    fn writing_action_is_scoped_write() {
        assert_eq!(capability_of("figma_vars", Some("create")), "figma.write.scoped");
        assert!(allowed("figma-bridge", "figma_vars", Some("create")));
        assert!(!allowed("local-model", "figma_vars", Some("create")));
    }

    #[test]
    fn exam_apply_and_observe_are_separate() {
        assert_eq!(capability_of("figma_exam_apply", None), "figma.exam.apply");
        assert_eq!(capability_of("figma_exam_observe", None), "figma.exam.observe");
        assert!(allowed("figma-bridge", "figma_exam_apply", None));
        assert!(!allowed("course-worker", "figma_exam_apply", None));
    }

    #[test]
    fn operator_may_eval_but_not_self_grant() {
        assert!(allowed("operator", "figma_eval", None));
        assert!(!decide_in(&registry(), "operator", "self-grant").0);
    }
}
"@
if($t -match 'pub fn capability_of'){ Say "  уже добавлено" }
else {
  $i=$t.IndexOf('#[cfg(test)]')
  Say ("  якорь тестов: " + $i)
  if($i -ge 0){
    $t=$t.Substring(0,$i) + $map + $t.Substring($i) + $tests
    Wr $gp $t
    Say "  capability_of + 6 тестов добавлены"
  } else { Say "STOP: якорь не найден" }
}

Say ""
Say "--- 4 ПРОВЕРКА ---"
Push-Location frontend\src-tauri
$res = & cargo test --offline --lib core_gate 2>&1
$tc=$LASTEXITCODE
Pop-Location
$res | Select-Object -Last 22 | ForEach-Object { Say ("  " + $_) }
Say ("  cargo test exit: " + $tc)
if($tc -ne 0){ Wr $gp $bak; Say "  ОТКАТ core_gate.rs" }
Say ("Лог: " + $log)
Say "=== END ==="
