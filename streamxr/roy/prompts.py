"""Versioned instructions. Trace preparation, never user content or model output."""
import hashlib
import json
import os
from pathlib import Path
import threading
import time

_ROOT = Path(__file__).resolve().parents[2]
_SOURCE = Path(__file__).with_name("prompts.json")
_LOCK = threading.Lock()
MODULES = ("conversation","attention","executor","analyst","peer_conversation","vision","planning")


def _load():
    values = json.loads(_SOURCE.read_text(encoding="utf-8-sig"))
    if not isinstance(values,dict) or not set((*MODULES,"regulation","intent","reviewer")) <= values.keys() or not all(
            isinstance(s,str) and 0<len(s.strip())<=12000 for s in values.values()):
        raise ValueError("Invalid Roy prompts.json")
    return values


def get(key):
    return _load()[key]


def _skill(skill):
    if skill not in ("stream-evidence","stream-queue","version-truth","hygiene-gate"):
        raise ValueError("Unknown skill")
    path=_ROOT/"skills"/skill/"SKILL.md"
    content=path.read_text(encoding="utf-8-sig")
    excerpt=[line.strip() for line in content.splitlines() if line.startswith(("# ","Как правильно:", "Проверка:", "Нельзя:"))]
    if not excerpt:
        raise ValueError("Missing skill heading")
    return path,"\n".join(excerpt)[:920]


def guidance(skill="stream-evidence"):
    return get("regulation")+" Навык "+skill+" · "+_skill(skill)[1]


def use(key,skill="stream-evidence"):
    values=_load()
    path,excerpt=_skill(skill)
    result=values[key]+"\n"+values["regulation"]+" Навык "+skill+" · "+excerpt
    sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
    event=dict(stage="prepared",time_ns=time.time_ns(),prompt_id=key,
               prompt_sha256=sha(values[key]),skill_id=skill,skill_sha256=sha(excerpt),
               source_path=str(_SOURCE),skill_path=str(path),prepared_sha256=sha(result))
    if os.environ.get("LOCALAPPDATA"):
        log=Path(os.environ["LOCALAPPDATA"])/"StreamXR/Roy/prompt-use.jsonl"
        with _LOCK:
            log.parent.mkdir(parents=True,exist_ok=True)
            if log.exists() and log.stat().st_size>4_194_304:
                log.replace(log.with_suffix(".previous.jsonl"))
            with log.open("a",encoding="utf8") as f:
                f.write(json.dumps(event,ensure_ascii=False)+"\n")
    return result


def regulated(prompt):
    rule=get("regulation")
    return prompt if rule in prompt and "Навык stream-evidence" in prompt else prompt+"\n"+guidance()
