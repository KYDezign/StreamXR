"""Compare planner selection, ontology validation and the packaged plan form in a disposable profile."""
import argparse
import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from check_core_chat_package import WebView, wait
from check_object_forms import button


def check(program, root):
    ui = WebView(str(program), root)
    try:
        wait("sidebar", lambda: ui.js("!!document.querySelector('.ds-nav')"))
        version = ui.native("app_version")
        prompts = {
            "Прочти чертёж и построй деталь в Blender": "drawing_to_blender",
            "Проверь виджеты Unreal": "ue-qa",
            "Измени размер шрифта в Figma": None,
            "Узнай размер файла отчёта": None,
        }
        chosen = {}
        for prompt, expected in prompts.items():
            method = ui.native("ontology_skill", text=prompt)
            assert (method.get("skill") or {}).get("id") == expected, (prompt, method)
            assert method["ready"] == bool(expected)
            if expected:
                skill = method["skill"]
                assert ui.native("ontology_check_plan", plan=skill)["conforms"]
                chosen[expected] = skill

        drawing_prompt = next(prompt for prompt, expected in prompts.items() if expected == "drawing_to_blender")
        interactive = chosen["drawing_to_blender"]
        assert interactive["executionMode"] == "interactive"
        background = ui.native("ontology_skill", text=drawing_prompt, executionMode="background")
        assert background["ready"] and background["skill"]["executionMode"] == "background"
        assert [s["id"] for s in background["skill"]["steps"]] == [
            s["id"] for s in interactive["steps"] if s["id"] != "editor_connect"]
        for prompt, mode in [(drawing_prompt, "unknown"), ("Проверь виджеты Unreal", "background")]:
            try:
                ui.native("ontology_skill", text=prompt, executionMode=mode)
            except RuntimeError as error:
                assert "режим исполнения не объявлен" in str(error)
            else:
                raise AssertionError("Unsupported execution mode accepted")

        for bad in [None, {}, {"steps": []}, {"steps": [None]}, {"steps": [{"tool": "absent"}]}]:
            assert not ui.native("ontology_check_plan", plan=bad)["conforms"]
        mixed = {"steps": [{"connector": "files", "tool": "fs_stat"},
                           {"connector": "files", "tool": "ue_session"}]}
        rejected = ui.native("ontology_check_plan", plan=mixed)["violations"]
        assert [item["subject"] for item in rejected] == ["шаг 2"]
        assert "editors" in rejected[0]["detail"]
        assert not ui.native("ontology_check_plan", plan={"steps":[{"editor":"blender","tool":"ue_session"}]})["conforms"]

        wait("ontology navigation", lambda: button(ui, "Онтология ядра"))
        wait("plan input", lambda: ui.js("!!document.querySelector('.sx-om-plan')"))
        def submit(plan, expected):
            ui.js("""(value=>{const e=document.querySelector('.sx-om-plan');
              Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(e,value);
              e.dispatchEvent(new Event('input',{bubbles:true}))})(""" + json.dumps(json.dumps(plan)) + ")")
            ui.click(".sx-om-plan + .sx-om-btn")
            report = "document.querySelector('.sx-om-plan + .sx-om-btn + .sx-om-empty')"
            wait(expected, lambda: ui.js(report + "?.checkVisibility() && " + report +
                                         ".textContent.includes(" + json.dumps(expected) + ")"))
        submit(chosen["drawing_to_blender"], "План соответствует онтологии")
        submit(mixed, "Инструмент ue_session принадлежит коннектору editors.")

        data = root / "data" / "stream-core" / "core" / "capabilities.json"
        data.parent.mkdir(parents=True, exist_ok=True)
        registry = json.loads((Path(__file__).resolve().parents[1] / "core/capabilities.json").read_bytes())
        def revision():
            receipt = ui.native("editor_plan_sessions", steps=[], includeRevision=True)
            assert receipt["sessions"] == {} and len(receipt["policyRevision"]) == 64
            assert ui.native("core_policy_revision") == receipt["policyRevision"]
            return receipt["policyRevision"]

        # All files belong to the disposable profile. Exercise both fallback paths.
        data.write_text(json.dumps(registry), encoding="utf8")
        canonical = revision()
        data.write_text(json.dumps(registry, indent=2), encoding="utf8")
        assert revision() == canonical
        data.unlink()
        fallback = revision()
        assert fallback != canonical
        data.write_text("{", encoding="utf8")
        assert revision() == fallback
        data.write_text(json.dumps(registry), encoding="utf8")
        assert revision() == canonical
        actor = next(row for row in registry["actors"] if row["id"] == "app-agent")
        cap = "blender.read"
        actor["grants"] = [*actor.get("grants", []), cap]
        actor["denied"] = [name for name in actor.get("denied", []) if name != cap]
        data.write_text(json.dumps(registry), encoding="utf8")
        def compare_access(editor="blender", tool="blender_session"):
            model = ui.native("core_ontology", editorAccess={"actor":"app-agent","editor":editor,"tool":tool})
            projected = model["editorCallAccess"]
            assert projected["policyRevision"] == model["policyRevision"] == revision()
            if projected["capability"] is not None:
                actual = ui.native("core_gate_check", actor="app-agent", capability=projected["capability"])
                assert (projected["allowed"], projected["reason"]) == (actual["allowed"], actual["reason"])
            return projected

        assert compare_access()["allowed"]
        previous_grants = actor["grants"]
        deadline = time.time_ns() // 1_000_000 + 4000
        actor["grants"] = [{"capability":cap, "expiresAtMs":deadline}]
        data.write_text(json.dumps(registry), encoding="utf8")
        timed_revision = revision()
        assert compare_access()["allowed"]
        time.sleep(max(0, deadline / 1000 - time.time()))
        expired = compare_access()
        assert not expired["allowed"] and "истёк" in expired["reason"]
        assert timed_revision == revision()
        try:
            ui.native("editor_call_planned",editor="blender",tool="blender_session",arguments={},
                      session="expired-test",policyRevision=timed_revision)
        except RuntimeError as error:
            assert "истёк" in str(error), error
        else:
            raise AssertionError("Expired authorization reached the editor")
        actor["grants"] = [{"capability":cap,"expiresAtMs":"invalid"}]
        data.write_text(json.dumps(registry), encoding="utf8")
        assert not compare_access()["allowed"]
        assert any(v["axiom"]=="A9" and v["subject"]=="app-agent" for v in ui.native("core_ontology")["violations"])
        actor["grants"] = previous_grants
        data.write_text(json.dumps(registry), encoding="utf8")
        mismatch = compare_access(editor="unreal")
        assert mismatch["capability"] is None and not mismatch["allowed"]
        assert ui.native("core_gate_check", actor="app-agent", capability=cap)["allowed"]
        for entries in ([actor, {"id":"app-agent","denied":[cap]}],
                        [{"id":"app-agent","denied":[cap]}, actor]):
            others = [entry for entry in registry["actors"] if entry["id"] != "app-agent"]
            data.write_text(json.dumps({**registry, "actors": others + entries}), encoding="utf8")
            assert not compare_access()["allowed"]
            violations = ui.native("core_ontology")["violations"]
            assert any(v["axiom"] == "A8" and v["subject"] == "app-agent" for v in violations)
        actor["denied"].append(cap)
        data.write_text(json.dumps(registry), encoding="utf8")
        assert not compare_access()["allowed"]
        assert not ui.native("core_gate_check", actor="app-agent", capability=cap)["allowed"]
        query = {"editor": "blender", "tool": "blender_session"}
        for command, args in [
            ("editor_plan_sessions", {"steps": [query]}),
            ("editor_call_planned", dict(query, arguments={}, session="test-session")),
        ]:
            try:
                ui.native(command, **args)
            except RuntimeError as error:
                assert "Ядро не разрешило" in str(error), str(error)
            else:
                raise AssertionError("Explicitly denied read accepted by " + command)
        data.write_text("{", encoding="utf8")
        compare_access()
        fallback = ui.native("core_ontology")
        for table in ("layers", "classes", "axioms"):
            identifiers = [item["id"] for item in fallback[table]]
            assert all(isinstance(key, str) and key.strip() for key in identifiers), table
            assert len(set(identifiers)) == len(identifiers), ("non-unique ID", table)
        layers = {item["id"] for item in fallback["layers"]}
        classes = {item["id"] for item in fallback["classes"]}
        assert all(item["layer"] in layers for item in fallback["classes"])
        assert {node["id"] for node in fallback["graph"]["nodes"]} == classes
        relations = fallback["relations"]
        assert all(edge["from"] in classes and edge["to"] in classes for edge in relations)
        triples = [(edge["from"], edge["predicate"], edge["to"]) for edge in relations]
        assert ("Tool", "принадлежит", "Connector") in triples
        assert ("Plugin", "объявляет", "Tool") in triples
        multiplicity = {(edge["from"], edge["to"]): edge["cardinality"] for edge in relations}
        assert multiplicity["Request", "Plan"] == "1:0..N"
        assert multiplicity["Request", "Project"] == "N:0..1"
        assert multiplicity["Request", "Delegation"] == "1:0..N"
        assert multiplicity["Delegation", "Request"] == "0..1:1"
        owners = fallback["toolConnectors"]
        assert owners["fs_read"] == "files" and owners["read_image"] == "vision"
        assert owners["editor_connect"] == owners["ue_session"] == "editors"
        assert len(set(triples)) == len(triples), "duplicate ontology relation"
        assert [(e["from"],e["label"],e["to"],e["cardinality"]) for e in fallback["graph"]["edges"]] == [
            (r["from"],r["predicate"],r["to"],r["cardinality"]) for r in relations]
        assert "повреждён" in fallback["registryWarning"]
        ui.call("Page.reload")
        wait("sidebar", lambda: ui.js("!!document.querySelector('.ds-nav')"))
        wait("ontology navigation", lambda: button(ui, "Онтология ядра"))
        wait("visible fallback", lambda: ui.js("document.body.innerText.includes('Шлюз использует заводские права')"))
        print(version, "both native and visible checks passed, invalid owner and corrupt registry reported", flush=True)
    finally:
        ui.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="streamxr-plan-", ignore_cleanup_errors=True) as directory:
        check(args.program.resolve(strict=True), Path(directory))
