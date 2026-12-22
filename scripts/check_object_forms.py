"""Exercise StreamXR object forms and topology navigation in an isolated Windows profile."""
import argparse
import base64
import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from check_core_chat_package import WebView, wait


def button(ui, label, within="document"):
    return ui.js("(()=>{const b=[..." + within + ".querySelectorAll('button')].find(x=>x.textContent.trim()==="
                 + json.dumps(label) + " && !x.disabled);if(!b)return false;b.click();return true})()")


def core_view(ui, area, view):
    wait(area, lambda: button(ui, area, "document.querySelector('nav.sc-tabs')") if ui.js("!!document.querySelector('nav.sc-tabs')") else False)
    selector = 'select[aria-label="Представление раздела"]'
    wait(view, lambda: ui.js("(() => {const e=document.querySelector(" + json.dumps(selector) +
                            "); if(!e || !Array.from(e.options).some(o=>o.value===" + json.dumps(view) +
                            ")) return false; e.value=" + json.dumps(view) + ";e.dispatchEvent(new Event('change',{bubbles:true}));return true})()"))


def field(ui, name, value):
    js = """(([name,value])=>{
      const input=document.querySelector('dialog[open] [name="'+name+'"]');
      if(!input || input.disabled) return false;
      const isSelect=input.tagName==='SELECT';
      Object.getOwnPropertyDescriptor(Object.getPrototypeOf(input),'value').set.call(input,value);
      input.dispatchEvent(new Event(isSelect?'change':'input',{bubbles:true}));
      return true;
    })"""
    assert ui.js(js + "(" + json.dumps([name,value]) + ")")


def check(program, path, screenshots=None):
    ui = WebView(str(program), path)
    try:
        def click(label, within="document"):
            wait(label, lambda: button(ui,label,within))

        def dialog(object_name):
            wait(object_name, lambda: ui.js("document.querySelector('dialog[open]')?.dataset.object===" + json.dumps(object_name)))

        def closed():
            wait("closed dialog",lambda:ui.js("!document.querySelector('dialog[open]')"))

        click("Ядро и обучение")
        core_view(ui, "Исполнители", "agents")
        click("Новый агент")
        dialog("Agent")
        if screenshots:
            screenshots.mkdir(parents=True, exist_ok=True)
            for width in (1100, 480):
                ui.call("Emulation.setDeviceMetricsOverride", width=width, height=800, deviceScaleFactor=1, mobile=False)
                assert ui.js("document.querySelector('dialog').scrollWidth <= document.querySelector('dialog').clientWidth+1")
                size = ui.js("getComputedStyle(document.querySelector('dialog[open] h3')).fontSize")
                print("Dialog heading at",width,size,flush=True)
                assert size == ui.js("getComputedStyle(document.documentElement).getPropertyValue('--stream-ui-sectionHeadingPx').trim()")
                shot = ui.call("Page.captureScreenshot",format="png")
                (screenshots / f"agent-dark-{width}.png").write_bytes(base64.b64decode(shot["data"]))
            ui.call("Emulation.clearDeviceMetricsOverride")

        field(ui, "id", "ui-form-test")
        field(ui, "name", "Первая версия")
        click("Сохранить", "document.querySelector('dialog[open]')")
        closed()
        assert any(a["id"]=="ui-form-test" and a["name"]=="Первая версия" for a in ui.native("sx_agents"))
        click("Новый агент")
        field(ui, "id", "ui-form-test")
        field(ui, "name", "Дубликат")
        click("Сохранить", "document.querySelector('dialog[open]')")
        wait("duplicate error",lambda:ui.js("document.querySelector('dialog [role=alert]')?.innerText.includes('уже существует')"))
        assert ui.js("document.querySelector('dialog [name=name]').value")=="Дубликат"
        click("Отмена","document.querySelector('dialog[open]')")
        core_view(ui, "Исполнители", "models")
        click("Новый профиль модели")
        dialog("Model")
        field(ui, "id", "qa-profile")
        field(ui, "provider", "qwen")
        field(ui, "ctx", "4096")
        click("Сохранить", "document.querySelector('dialog[open]')")
        closed()
        model_card = "[...document.querySelectorAll('.sc-card')].find(x=>x.querySelector('b')?.textContent==='qa-profile')"
        wait("new model visible",lambda:ui.js("Boolean("+model_card+")"))
        click("Изменить профиль",model_card)
        assert ui.js("document.querySelector('dialog [name=id]').disabled && document.querySelector('dialog [name=provider]').disabled")
        field(ui, "note", "Проверено")
        click("Сохранить","document.querySelector('dialog[open]')")
        closed()
        ui.close()
        ui = None
        ui = WebView(str(program), path)
        wait("persisted model",lambda: ui.js("!!window.__TAURI_INTERNALS__?.invoke") and any(
            m["id"]=="qa-profile" and m["note"]=="Проверено" and not m["available"] for m in ui.native("sx_models",ollama=[])))
        assert [a["name"] for a in ui.native("sx_agents") if a["id"]=="ui-form-test"]==["Первая версия"]
        opened = time.monotonic()
        click("Онтология ядра")
        wait("map",lambda:ui.js("!!document.querySelector('.sx-topology')"))
        print("Map visible in", round(time.monotonic() - opened, 2), "seconds", flush=True)
        wait("live ontology", lambda: ui.js("Number(document.querySelector('.sx-om-stat b')?.innerText) > 0"))
        print("Ontology loaded in", round(time.monotonic() - opened, 2), "seconds", flush=True)
        ui.js("document.querySelector('.sx-topology').open=true")
        ui.js("[...document.querySelectorAll('.sx-topology details')].find(d=>d.querySelector('summary').textContent==='Подключения').open=true")
        click("Учётные записи","document.querySelector('.sx-topology')")
        click("Добавить учётную запись")
        dialog("Account")
        ui.call("Page.bringToFront")
        ui.call("Input.dispatchKeyEvent",type="keyDown",key="Escape",code="Escape",windowsVirtualKeyCode=27)
        ui.call("Input.dispatchKeyEvent",type="keyUp",key="Escape",code="Escape",windowsVirtualKeyCode=27)
        closed()
        ui.click("button.ds-search")
        wait("search field", lambda: ui.js("document.activeElement?.matches('.sx-pal input')"))
        ui.call("Input.insertText", text="Справочники")
        wait("directory alias", lambda: ui.js("document.querySelector('.sx-pal-item.sel span')?.textContent === 'Справочники'"))
        ui.call("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", windowsVirtualKeyCode=13)
        ui.call("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13)
        wait("knowledge destination", lambda: ui.js("document.querySelector('.sc-tab.on')?.textContent === 'Навыки и знания' && document.querySelector('.sc-bar select')?.value === 'knowledge' "))
        print("Agents, duplicate rejection, model creation and edit, cold restart, map, account dialog, Escape and directory search passed.")
    finally:
        if ui is not None:
            ui.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program",type=Path)
    parser.add_argument("--screenshots",type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="streamxr-forms-",ignore_cleanup_errors=True) as profile:
        check(args.program.resolve(strict=True),Path(profile),args.screenshots)
