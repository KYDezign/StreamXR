"""Сверка явной классификации с зарегистрированными командами Tauri и путями шлюза."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend/src-tauri/src"
INVENTORY = ROOT / "core/gate_inventory.json"
ROUTES = {"gate", "owner", "mixed", "projection", "local"}
RISKS = {"compute", "read", "write", "external", "admin"}
# Контрольные точки вызовов в соответствующем модуле. Проверка не моделирует выполнение Rust.
CALLS = {
    "shell_run": ("core_gate::authorize",),
    "fs_call": ("core_gate::authorize",),
    "figma_call": ("figma_call_as",),
    "figma_call_as": ("core_gate::resolve_external_actor", "core_gate::authorize"),
    "knowledge_read": ("with_knowledge",),
    "knowledge_write": ("with_knowledge",),
    "knowledge_list": ("with_knowledge",),
    "knowledge_export": ("with_knowledge",),
    "with_knowledge": ("core_gate::authorize",),
    "drawing_build": ("core_gate::authorize",),
    "editor_plan_sessions": ("core_gate::authorize_snapshot",),
    "editor_call": ("dispatch_editor_call",),
    "editor_call_planned": ("dispatch_editor_call",),
    "dispatch_editor_call": ("core_gate::authorize_snapshot", "authorize_editor_tool"),
    "authorize_editor_tool": ("core_gate::authorize",),
    "editor_tool": ("authorize_editor_tool", "editor_call"),
    "core_gate_check": ("decide_in", "audit"),
    "core_gate_grant_editor_access": ("grant_editor_access", "confirm_owner"),
    "grant_editor_access": ("decide_in", "confirm", "audit_at", "apply_editor_access"),
    "core_ontology": ("editor_call_access", "core_gate::audit"),
    "editor_call_access": ("core_gate::decide_in",),
}
# Независимые ожидания для критичных маршрутов. Локальная категория не заменяет проверку инструмента.
PROTECTED = {
    **{name: "gate" for name in (
        "shell_run", "fs_call", "figma_call", "knowledge_read", "knowledge_write",
        "knowledge_list", "knowledge_export", "drawing_build", "editor_plan_sessions",
        "editor_call", "editor_call_planned", "core_gate_check",
    )},
    "core_gate_grant_editor_access": "owner",
    "editor_tool": "mixed",
    "core_ontology": "projection",
}
ADMIN = {
    "core_gate_grant_editor_access", "shell_run", "run_installer", "fs_root_add",
    "fs_root_remove", "fs_root_set_write", "sx_workspace_set_editors", "sx_mcp_profiles",
    "save_credentials", "clear_credentials", "cloud_save", "cloud_remove",
}
# Убираем строки и комментарии до поиска макроса и скобок в текущем формате исходников.
SKIP = re.compile(r'//[^\n]*|/\*.*?\*/|(?:b|c)?r(#*)".*?"\1|"(?:\\.|[^"\\])*"|'
                  r"'(?:\\.|[^'\\\n])'", re.S)


def clean(source):
    return SKIP.sub(" ", source)


def registered_commands(source):
    code = clean(source)
    handlers = re.findall(r"\btauri::generate_handler!\s*\[([^\]]*)\]", code)
    if len(handlers) != 1 or len(re.findall(r"\bgenerate_handler\s*!", code)) != 1:
        raise ValueError("Ожидался один явный tauri::generate_handler![…]")
    result = {}
    for item in handlers[0].strip().removesuffix(",").split(","):
        target = item.strip()
        if not re.fullmatch(r"(?:[a-z_]\w*::)?[a-z_]\w*", target):
            raise ValueError(f"Неизвестный формат регистрации {target!r}")
        module, _, name = target.rpartition("::")
        if name in result:
            raise ValueError(f"Повтор регистрации {name}")
        result[name] = module or "lib"
    return result


def classify(data, commands):
    if not isinstance(data, dict) or data.get("schema") != 1 or not isinstance(data.get("groups"), list):
        raise ValueError("Ожидался реестр версии 1")
    ids = set()
    rows = {}
    for group in data["groups"]:
        if not isinstance(group, dict) or set(group) != {"id", "route", "risk", "commands"}:
            raise ValueError("Неверные поля группы")
        key, route, risk = group["id"], group["route"], group["risk"]
        if not isinstance(key, str) or not key or key in ids:
            raise ValueError(f"Неверный или повторный идентификатор группы {key!r}")
        ids.add(key)
        if route not in ROUTES or risk not in RISKS:
            raise ValueError(f"Неизвестный маршрут или риск в {key}")
        if not isinstance(group["commands"], list) or not group["commands"]:
            raise ValueError(f"Нет списка команд в {key}")
        for name in group["commands"]:
            if not isinstance(name, str) or name in rows:
                raise ValueError(f"Повторная или неверная команда {name!r}")
            if route != PROTECTED.get(name, "local"):
                raise ValueError(f"Не подтверждён маршрут {route} для {name}")
            if name in ADMIN and risk != "admin":
                raise ValueError(f"Занижен уровень доступа {name}")
            rows[name] = {"command": name, "group": key, "route": route, "risk": risk}
    missing, stale = sorted(commands.keys() - rows.keys()), sorted(rows.keys() - commands.keys())
    if missing or stale:
        raise ValueError(f"Без классификации {missing}. Нет в обработчике {stale}")
    return [dict(rows[name], module=module) for name, module in commands.items()]


def function_body(code, name):
    start = re.search(rf"\bfn\s+{name}\s*\(", code)
    if not start:
        raise ValueError(f"Не найдена функция {name}")
    left = code.index("{", start.end())
    depth = 1
    for brace in re.finditer(r"[{}]", code[left + 1:]):
        depth += 1 if brace.group() == "{" else -1
        if not depth:
            return code[left + 1:left + 1 + brace.start()]
    raise ValueError(f"Не найден конец функции {name}")


def verify_calls(code, name):
    body = function_body(code, name)
    for callee in CALLS[name]:
        if not re.search(rf"\b{callee}\s*\(", body):
            raise ValueError(f"Нужно проверить путь {name} → {callee}")
        if callee in CALLS:
            verify_calls(code, callee)


def verify_dispatch(source, guard):
    code = clean(source)
    entry = r"\.invoke_handler\s*\(\s*dispatch_guard::guard\s*\(\s*tauri::generate_handler!"
    if len(re.findall(r"\.invoke_handler\s*\(", code)) != 1 or not re.search(entry, code):
        raise ValueError("Регистрация команд должна проходить через dispatch_guard::guard")
    body = clean(guard)
    checkpoints = [body.find(call) for call in ("permit(label, name)", "core_gate::audit(", "handler(invoke)")]
    if -1 in checkpoints or sorted(checkpoints) != checkpoints:
        raise ValueError("Проверьте порядок разрешения, записи в аудит и вызова обработчика")


def inventory():
    source = (SRC / "lib.rs").read_text(encoding="utf-8")
    commands = registered_commands(source)
    verify_dispatch(source, (SRC / "dispatch_guard.rs").read_text(encoding="utf-8"))
    rows = classify(json.loads(INVENTORY.read_text(encoding="utf-8")), commands)
    modules = {module: clean((SRC / f"{module}.rs").read_text(encoding="utf-8"))
               for module in set(commands.values())}
    for name, module in commands.items():
        code = modules[module]
        if not re.search(rf"#\[tauri::command\]\s*(?:pub(?:\(crate\))?\s+)?(?:async\s+)?fn\s+{name}\s*\(", code):
            raise ValueError(f"Не подтверждено объявление {module}::{name}")
        if name in PROTECTED:
            verify_calls(code, name)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Вывести подробную классификацию")
    args = parser.parse_args()
    try:
        rows = inventory()
    except (OSError, ValueError, TypeError) as error:
        print(error, file=sys.stderr)
        return 1
    summary = {"commands": len(rows), "routes": Counter(r["route"] for r in rows),
               "risks": Counter(r["risk"] for r in rows)}
    if args.json:
        summary["inventory"] = rows
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
