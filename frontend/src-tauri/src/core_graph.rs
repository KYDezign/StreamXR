//! Живой граф ядра: узлы и связи строятся из замеров, а не из описаний.
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet};

/// Границы доверия: слои защиты, акторы с их правами и фактические решения шлюза.
pub fn trust_graph(registry: &Value, audit: &[Value], pulse: &Value) -> Value {
    let mut nodes: Vec<Value> = Vec::new();
    let mut edges: Vec<Value> = Vec::new();

    let mcp = &pulse["mcp"];
    let relays = pulse["relays"].as_array().cloned().unwrap_or_default();
    let relay_ok = relays.iter().filter(|r| r["alive"].as_bool() == Some(true)).count();
    let actors = registry["actors"].as_array().cloned().unwrap_or_default();
    let forbidden = registry["forbiddenAlways"].as_array().cloned().unwrap_or_default();

    nodes.push(json!({"id":"core","kind":"layer","label":"Ядро · MCP",
        "ok": mcp["alive"].as_bool().unwrap_or(false),
        "measure": format!("порт {}", mcp["port"])}));
    nodes.push(json!({"id":"gate","kind":"layer","label":"Шлюз прав",
        "ok": registry["default"].as_str() == Some("deny"),
        "measure": format!("по умолчанию {}, запретов навсегда {}", registry["default"].as_str().unwrap_or("?"), forbidden.len())}));
    nodes.push(json!({"id":"relay","kind":"layer","label":"Реле редакторов",
        "ok": relay_ok > 0, "measure": format!("{} из {} отвечают", relay_ok, relays.len())}));
    edges.push(json!({"from":"core","to":"gate","kind":"pipe","label":"поручение"}));
    edges.push(json!({"from":"gate","to":"relay","kind":"pipe","label":"допуск"}));

    for actor in &actors {
        let id = actor["id"].as_str().unwrap_or("");
        if id.is_empty() { continue; }
        let grants = actor["grants"].as_array().cloned().unwrap_or_default();
        let star = grants.iter().any(|g| g.as_str() == Some("*"));
        let denied = actor["denied"].as_array().cloned().unwrap_or_default();
        nodes.push(json!({"id": format!("actor:{}", id), "kind":"actor", "label": id,
            "ok": !star || id == "operator",
            "wildcard": star,
            "measure": format!("{} прав, {} запретов", grants.len(), denied.len()),
            "grants": grants, "denied": denied}));
        edges.push(json!({"from":"gate","to": format!("actor:{}", id), "kind":"grants",
            "label": if star { "звезда" } else { "область" }}));
    }

    let mut seen: BTreeSet<String> = BTreeSet::new();
    let mut tally: BTreeMap<(String, String), (u32, u32)> = BTreeMap::new();
    for entry in audit {
        let actor = entry["actor"].as_str().unwrap_or("").to_string();
        let cap = entry["capability"].as_str().unwrap_or("").to_string();
        if actor.is_empty() || cap.is_empty() { continue; }
        let slot = tally.entry((actor, cap)).or_insert((0, 0));
        if entry["allowed"].as_bool() == Some(true) { slot.0 += 1; } else { slot.1 += 1; }
    }
    for ((actor, cap), (allowed, denied)) in &tally {
        if seen.insert(cap.clone()) {
            nodes.push(json!({"id": format!("cap:{}", cap), "kind":"capability", "label": cap,
                "ok": *denied == 0, "measure": format!("разрешено {}, отказано {}", allowed, denied)}));
        }
        edges.push(json!({"from": format!("actor:{}", actor), "to": format!("cap:{}", cap),
            "kind":"decision", "allowed": allowed, "denied": denied,
            "label": format!("{}/{}", allowed, denied)}));
    }

    json!({"kind":"trust", "nodes": nodes, "edges": edges,
           "auditSize": audit.len(),
           "rule": "Узел зелёный только когда замер это подтверждает. Отказ шлюза виден как красный узел возможности."})
}

#[tauri::command]
pub fn core_graph(app: tauri::AppHandle, kind: String) -> Result<Value, String> {
    let registry = crate::core_gate::default_registry();
    let audit = crate::core_gate::audit_entries(&app, 240);
    let pulse = crate::editor_bridge::core_pulse();
    match kind.as_str() {
        "trust" => Ok(trust_graph(&registry, &audit, &pulse)),
        other => Err(format!("Диаграмма {other} ещё не собрана")),
    }
}

#[cfg(test)]
mod graph_tests {
    use super::trust_graph;
    use serde_json::{json, Value};

    fn registry() -> Value {
        json!({"default":"deny","actors":[
            {"id":"operator","grants":["*"],"denied":[]},
            {"id":"app-agent","grants":["figma.read"],"denied":["figma.eval"]}
        ],"forbiddenAlways":["self-grant","security-policy-change"]})
    }

    fn pulse(alive: bool) -> Value {
        json!({"mcp":{"port":8766,"alive":alive},
               "relays":[{"editor":"blender","alive":true},{"editor":"unreal","alive":false}]})
    }

    #[test]
    fn layers_reflect_measurement_not_wish() {
        let g = trust_graph(&registry(), &[], &pulse(false));
        let core = g["nodes"].as_array().unwrap().iter().find(|n| n["id"] == "core").unwrap();
        assert_eq!(core["ok"], false, "погашенный MCP не рисуется зелёным");
        let g2 = trust_graph(&registry(), &[], &pulse(true));
        let core2 = g2["nodes"].as_array().unwrap().iter().find(|n| n["id"] == "core").unwrap();
        assert_eq!(core2["ok"], true);
        let relay = g2["nodes"].as_array().unwrap().iter().find(|n| n["id"] == "relay").unwrap();
        assert!(relay["measure"].as_str().unwrap().contains("1 из 2"));
    }

    #[test]
    fn wildcard_only_operator_is_clean() {
        let g = trust_graph(&registry(), &[], &pulse(true));
        let nodes = g["nodes"].as_array().unwrap();
        let op = nodes.iter().find(|n| n["id"] == "actor:operator").unwrap();
        assert_eq!(op["wildcard"], true);
        assert_eq!(op["ok"], true);
        let agent = nodes.iter().find(|n| n["id"] == "actor:app-agent").unwrap();
        assert_eq!(agent["wildcard"], false);
    }

    #[test]
    fn denial_in_audit_turns_capability_red() {
        let audit = vec![
            json!({"actor":"app-agent","capability":"figma.read","allowed":true}),
            json!({"actor":"app-agent","capability":"figma.read","allowed":true}),
            json!({"actor":"app-agent","capability":"figma.eval","allowed":false}),
        ];
        let g = trust_graph(&registry(), &audit, &pulse(true));
        let nodes = g["nodes"].as_array().unwrap();
        let read = nodes.iter().find(|n| n["id"] == "cap:figma.read").unwrap();
        assert_eq!(read["ok"], true);
        let eval = nodes.iter().find(|n| n["id"] == "cap:figma.eval").unwrap();
        assert_eq!(eval["ok"], false, "отказ виден красным");
        assert_eq!(g["auditSize"], 3);
        let edge = g["edges"].as_array().unwrap().iter()
            .find(|e| e["to"] == "cap:figma.read" && e["kind"] == "decision").unwrap();
        assert_eq!(edge["allowed"], 2);
        assert_eq!(edge["denied"], 0);
    }

    #[test]
    fn empty_audit_has_no_invented_capabilities() {
        let g = trust_graph(&registry(), &[], &pulse(true));
        let caps = g["nodes"].as_array().unwrap().iter().filter(|n| n["kind"] == "capability").count();
        assert_eq!(caps, 0, "без аудита возможности не выдумываются");
    }
}