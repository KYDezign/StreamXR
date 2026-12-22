// source_link.rs — куда вести ссылку: плагин, Desktop или браузер.
use serde_json::{json, Value};

pub fn classify(url: &str) -> Value {
    let text = url.trim();
    let parsed = match tauri::Url::parse(text) {
        Ok(u) => u,
        Err(_) => return json!({"kind":"invalid","url":text,"reason":"Ссылка не разобрана"}),
    };
    if parsed.scheme() != "https" {
        return json!({"kind":"invalid","url":text,"reason":"Нужен https"});
    }
    let host = parsed.host_str().unwrap_or("").to_ascii_lowercase();
    let segments: Vec<String> = parsed.path_segments()
        .map(|s| s.map(|x| x.to_string()).collect()).unwrap_or_default();
    let node = parsed.query_pairs()
        .find(|(k, _)| k == "node-id")
        .map(|(_, v)| v.replace('-', ":"))
        .unwrap_or_default();
    if host != "figma.com" && host != "www.figma.com" {
        return json!({"kind":"web","url":text,"host":host,"reason":"Не файл Figma"});
    }
    if segments.len() >= 2 && (segments[0] == "design" || segments[0] == "file") {
        return json!({"kind":"file","url":text,"fileKey":segments[1],"nodeId":node});
    }
    if segments.len() >= 3 && segments[0] == "community" && segments[1] == "file" {
        return json!({"kind":"community","url":text,"communityId":segments[2],"nodeId":node});
    }
    json!({"kind":"web","url":text,"host":host,"reason":"Раздел Figma без файла"})
}

pub fn desktop_running() -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        match std::process::Command::new("tasklist")
            .args(["/FI", "IMAGENAME eq Figma.exe", "/FO", "CSV", "/NH"])
            .creation_flags(0x0800_0000)
            .output()
        {
            Ok(o) => String::from_utf8_lossy(&o.stdout).to_lowercase().contains("figma.exe"),
            Err(_) => false,
        }
    }
    #[cfg(not(windows))]
    { false }
}

#[cfg(test)]
mod link_tests {
    use super::classify;

    #[test]
    fn design_link_goes_to_file_with_node() {
        let r = classify("https://www.figma.com/design/z9bAMml3g1czzOJMVXsZNp/Obuchenie?node-id=15-32&t=abc");
        assert_eq!(r["kind"], "file");
        assert_eq!(r["fileKey"], "z9bAMml3g1czzOJMVXsZNp");
        assert_eq!(r["nodeId"], "15:32");
    }

    #[test]
    fn receipt_fragment_does_not_break_node() {
        let r = classify("https://www.figma.com/design/z9bAMml3g1czzOJMVXsZNp?node-id=14-30#receipt-09a8b161");
        assert_eq!(r["kind"], "file");
        assert_eq!(r["nodeId"], "14:30");
    }

    #[test]
    fn legacy_file_link_is_supported() {
        let r = classify("https://figma.com/file/AbC123xyz/Name");
        assert_eq!(r["kind"], "file");
        assert_eq!(r["fileKey"], "AbC123xyz");
        assert_eq!(r["nodeId"], "");
    }

    #[test]
    fn community_link_is_separate_kind() {
        let r = classify("https://www.figma.com/community/file/1100581138025393004");
        assert_eq!(r["kind"], "community");
        assert_eq!(r["communityId"], "1100581138025393004");
    }

    #[test]
    fn documentation_stays_web() {
        let r = classify("https://help.figma.com/hc/en-us/articles/27378154668951");
        assert_eq!(r["kind"], "web");
    }

    #[test]
    fn lookalike_host_is_not_figma() {
        let r = classify("https://figma.com.example.org/design/AbC123");
        assert_eq!(r["kind"], "web");
    }

    #[test]
    fn plain_http_is_rejected() {
        let r = classify("http://www.figma.com/design/AbC123");
        assert_eq!(r["kind"], "invalid");
    }
}