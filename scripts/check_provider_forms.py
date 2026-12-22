"""Exercise compatible provider forms using dummy values in a unique Windows credential profile."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from check_skill_transfer import click, launched, wait


PROVIDERS = {"router": "RouterAPI", "chad": "ChadGPT", "yandex": "Yandex AI Studio"}


def open_form(ui, label):
    wait(label, lambda: ui.js("""(label=>{
      const link=[...document.querySelectorAll('.ds-nav-group button')].find(b=>b.textContent.includes(label));
      if(!link)return false;
      link.closest('details').open=true;
      link.click();return true;
    })(""" + json.dumps(label) + ")"))
    wait("provider form", lambda: ui.js("document.querySelector('.content h2')?.textContent.includes("
                                       + json.dumps(label) + ")"))


def fill(ui, selector, value):
    assert ui.js("""(([selector,value])=>{
      const e=document.querySelector(selector);if(!e)return false;
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,value);
      e.dispatchEvent(new Event('input',{bubbles:true}));return true;
    })(""" + json.dumps([selector, value]) + ")")


def check(program, profile):
    with launched(program, profile) as ui:
        print(ui.native("app_version"), flush=True)
        for provider, label in PROVIDERS.items():
            assert not ui.native(provider + "_status")
            open_form(ui, label)
            for revision in (1, 2):
                if provider == "yandex":
                    fill(ui, ".content .form input:not([type=password])", "a" * 19 + str(revision))
                fill(ui, ".content .form input[type=password]", "local-test-" + str(revision))
                click(ui, "Сохранить", "document.querySelector('.content .form')")
                wait("saved", lambda: ui.js("document.querySelector('.content input[type=password]')?.value==='' && document.querySelector('.content .form .note')?.textContent==='Сохранено.'"))
                assert ui.native(provider + "_status")
            if provider == "yandex":
                assert ui.native("yandex_folder") == "a" * 19 + "2"
        print("Created and replaced three local credential records.", flush=True)
    with launched(program, profile) as ui:
        for provider, label in PROVIDERS.items():
            assert ui.native(provider + "_status")
            open_form(ui, label)
            wait("persisted status", lambda: ui.js("document.querySelector('.content p b')?.textContent==='ключ задан'"))
            click(ui, "Удалить ключ", "document.querySelector('.content .form')")
            wait("cleared", lambda: not ui.native(provider + "_status"))
    with launched(program, profile) as ui:
        assert not any(ui.native(provider + "_status") for provider in PROVIDERS)
        print("After restart all three stored states matched. Deletions survived another restart.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="streamxr-provider-", ignore_cleanup_errors=True) as folder:
        profile = Path(folder)
        program = args.program.resolve(strict=True)
        try:
            check(program, profile)
        except BaseException:
            with launched(program, profile) as ui:
                for provider in PROVIDERS:
                    ui.native("clear_" + provider + "_key")
            raise
