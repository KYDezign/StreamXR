"""Exercise skill editing, cold restart and snapshot transfer between disposable profiles."""
import argparse
import gzip
import json
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from check_object_forms import WebView, button, core_view, field, wait


@contextmanager
def launched(program, path):
    path.mkdir(exist_ok=True)
    ui = WebView(str(program), path)
    try:
        wait("application sidebar", lambda: ui.js("!!document.querySelector('.ds-nav')"))
        yield ui
    finally:
        ui.close()


def click(ui, label, within="document"):
    wait(label, lambda: button(ui, label, within))


def skill_tab(ui):
    click(ui, "Ядро и обучение")
    core_view(ui, "Навыки и знания", "skills")


def edit_button(ui, name):
    card = "[...document.querySelectorAll('.sc-card')].find(c=>c.querySelector('b')?.textContent===" + json.dumps(name) + ")"
    wait(name, lambda: ui.js("Boolean(" + card + ")"))
    click(ui, "Править", card)


def opened(ui):
    wait("skill form", lambda: ui.js("document.querySelector('dialog[open]')?.dataset.object==='Skill'"))


def closed(ui):
    wait("dialog closed", lambda: ui.js("!document.querySelector('dialog[open]')"))


def check(program, temp):
    source, target = temp / "source", temp / "target"
    texts = {"Сверка размеров": "  Измерить три стороны.\n\nЗаписать результат.\n",
             "Повторное открытие": "Открыть сохранённый файл.\nПроверить имя.\n"}
    with launched(program, source) as ui:
        print("Version", ui.native("app_version"), flush=True)
        skill_tab(ui)
        for name, body in texts.items():
            click(ui, "Новый навык")
            opened(ui)
            field(ui, "name", name)
            field(ui, "triggerText", "проверить, измерить")
            field(ui, "body", body)
            click(ui, "Сохранить", "document.querySelector('dialog[open]')")
            closed(ui)
        rows = ui.native("sx_skills")
        ids = {s["name"]: s["id"] for s in rows if s["name"] in texts}
        assert len(set(ids.values())) == len(texts)
        pair = ui.js("""Promise.all(['Parallel-A','Parallel-B'].map(name=>window.__TAURI_INTERNALS__.invoke(
          'sx_skill_save',{skill:{id:'',name,triggers:[],source:'manual',enabled:true,updated:0},body:name,
          createOnly:true}).then(list=>list.find(s=>s.name===name))))""")
        assert pair[0]["id"] != pair[1]["id"]
        print("Concurrent save", [(s["id"], s["updated"]) for s in pair], flush=True)
        name = next(iter(texts))
        edit_button(ui, name)
        opened(ui)
        texts[name] += "Сверить допуск.\n"
        field(ui, "body", texts[name])
        click(ui, "Сохранить", "document.querySelector('dialog[open]')")
        closed(ui)
        stored = next(s for s in ui.native("sx_skills") if s["id"] == ids[name])
        try:
            ui.native("sx_skill_save", skill=stored, body="Устаревший черновик",
                      createOnly=False, expectedBody="Предыдущая редакция")
        except RuntimeError as error:
            assert "изменился" in str(error)
        else:
            raise AssertionError("Stale edit replaced the current body")
        assert ui.native("sx_skill_get", id=ids[name]) == texts[name]
        info = ui.native("sx_knowledge_info")
        path = Path(info["root"]) / "skills" / (ids[name] + ".md")
        original = path.read_bytes()
        assert original == texts[name].encode()
        path.write_bytes(b"\xff")
        try:
            edit_button(ui, name)
            wait("read error", lambda: ui.js("document.querySelector('.sc-toast[role=alert]')?.innerText.includes('Не удалось прочитать')"))
            assert not ui.js("!!document.querySelector('dialog[open]')")
            assert path.read_bytes() == b"\xff"
        finally:
            path.write_bytes(original)
        live_id = "measurement-method"
        live_body = "Измерить образец, повторно открыть сохранённый файл и сверить значения по трём осям."
        ui.native("sx_equip", kind="skills", id=live_id, body=live_body)
        material = "transfer-fixture.md"
        (Path(info["knowledgePath"]) / material).write_text("Проверка переноса материала.", encoding="utf8")

    marker = Path(info["root"]) / "knowledge_manifest.json"
    manifest = json.loads(marker.read_bytes())
    manifest["version"] = "0.0.0"
    marker.write_text(json.dumps(manifest), encoding="utf8")

    with launched(program, source) as ui:
        skill_tab(ui)
        for name, body in texts.items():
            edit_button(ui, name)
            opened(ui)
            assert ui.js("document.querySelector('dialog [name=body]').value") == body
            click(ui, "Отмена", "document.querySelector('dialog[open]')")
            closed(ui)
        core_view(ui, "Навыки и знания", "knowledge")
        click(ui, "Сохранить копию профиля")
        export_dir = Path(info["exportsPath"])
        snapshot = wait("export file", lambda: next(export_dir.glob("stream-knowledge-*.json"), None))
        data = json.loads(snapshot.read_text(encoding="utf8"))
        assert data["live"]["skills/" + live_id] == live_body
        assert all(data["skillBodies"][ids[n]] == body for n, body in texts.items())
        compressed, = export_dir.glob("before-update-*.json.gz")
        with gzip.open(compressed, "rt", encoding="utf8") as f:
            before_update = json.load(f)
        assert before_update["skillBodies"] == data["skillBodies"]
        assert before_update["live"] == data["live"]
        verified = ui.native("sx_verify_restore")
        assert verified["allMatched"], [s["section"] for s in verified["sections"] if not s["matches"]]
        assert any(s["section"] == "live" and s["count"] == 1 for s in verified["sections"])
        print("Cold restart preserved both UI texts. Snapshot restore verified in every section.", flush=True)

    with launched(program, target) as ui:
        skill_tab(ui)
        assert all(item["id"] != live_id for item in ui.native("sx_live_arsenal")["live"])
        assert not set(ids.values()).intersection(s["id"] for s in ui.native("sx_skills"))
        core_view(ui, "Навыки и знания", "knowledge")
        selector = "input[type=file][aria-label='Копия профиля']"
        wait("import control", lambda: ui.js("!!document.querySelector(" + json.dumps(selector) + ")"))
        root = ui.call("DOM.getDocument")["root"]["nodeId"]
        node = ui.call("DOM.querySelector", nodeId=root, selector=selector)["nodeId"]
        broken = temp / "damaged.json.gz"
        broken.write_bytes(compressed.read_bytes()[:-8])
        ui.call("DOM.setFileInputFiles", files=[str(broken)], nodeId=node)
        wait("damaged gzip reported", lambda: ui.js("document.body.innerText.includes('Проверьте целостность файла')"))
        assert not any(s["id"] in ids.values() for s in ui.native("sx_skills"))
        ui.call("DOM.setFileInputFiles", files=[str(compressed)], nodeId=node)
        wait("successful import", lambda: ui.js("document.body.innerText.includes('Снимок объединён')"), 90)
        target_info = ui.native("sx_knowledge_info")
        assert len(list(Path(target_info["exportsPath"]).glob("before-import-*.json"))) == 1

    with launched(program, target) as ui:
        rows = ui.native("sx_skills")
        for name, body in texts.items():
            assert [s["id"] for s in rows if s["name"] == name] == [ids[name]]
            assert ui.native("sx_skill_get", id=ids[name]) == body
        for s in pair:
            assert ui.native("sx_skill_get", id=s["id"]) == s["name"]
        assert any(item["id"] == live_id and item["body"] == live_body for item in ui.native("sx_live_arsenal")["live"])
        assert "Проверка переноса материала." in ui.native("sx_knowledge_read", path=material)["content"]
        print("Second profile restarted. Both IDs and exact instructions, parallel saves, live skill and material verified.", flush=True)

        name = next(iter(texts))
        current = next(row for row in rows if row["id"] == ids[name])
        older = dict(current, updated=current["updated"] - 1)
        other_text = "Предыдущая инструкция из переносимого снимка."
        legacy = {"schemaVersion": 1, "agents": [], "models": [], "skills": [older], "journal": [],
                  "decisions": [], "documents": {}, "projects": {}, "skillBodies": {ids[name]: other_text}}
        restored = ui.native("sx_knowledge_import", snapshot=legacy)
        assert restored["restored"] and restored["conflicts"]
        conflicts = Path(target_info["root"]) / "conflicts" / "skill-bodies"
        assert any(json.loads(item.read_bytes()).get("body") == other_text for item in conflicts.glob("*.json"))
        assert ui.native("sx_skill_get", id=ids[name]) == texts[name]
        assert any(item["id"] == live_id for item in ui.native("sx_live_arsenal")["live"])
        print("Legacy snapshot without live imported. Newer local skill, older archived text and live skill verified.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="streamxr-skill-transfer-", ignore_cleanup_errors=True) as folder:
        check(args.program.resolve(strict=True), Path(folder))
