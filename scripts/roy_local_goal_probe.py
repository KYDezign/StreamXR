"""Опциональная проверка локального Ollama без подключения к чатам и проектам."""
import json
import socket
import time
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from streamxr.roy import analyst, models, planning, executor, governance
from tests.test_roy_goals import GoalTests


def run():
    """Only loopback to Ollama. A fake core and fake Telegram cannot touch the live queue."""
    connect=socket.socket.connect
    lookup=socket.getaddrinfo
    def local_connect(channel,address):
        if address[:2]!=("127.0.0.1",11434):
            raise AssertionError("Unexpected network destination")
        return connect(channel,address)
    def local_dns(host,port,*args,**kwargs):
        if (host,port)!=("127.0.0.1",11434):
            raise AssertionError("Unexpected lookup")
        return lookup(host,port,*args,**kwargs)
    with patch.object(socket.socket,"connect",local_connect),patch.object(socket,"getaddrinfo",local_dns):
        _run()


def _run():
    calls=[]
    original_request=planning._request
    def instrument(path,payload,deadline):
        start=time.monotonic()
        result=original_request(path,payload,deadline)
        if path=="/api/chat":
            if result.get("model")!=models._BASE:
                raise AssertionError("Model changed")
            calls.append(dict(ms=round(1000*(time.monotonic()-start)),
                              tokens=result.get("eval_count"),load_ms=round(result.get("load_duration",0)/1e6)))
        return result
    initial=models._free()
    start=time.monotonic()
    case = GoalTests()
    case.setUp()
    models.enable()
    try:
        case.core.status.side_effect=lambda *a,**kw:{**case.status(*a,**kw),"model":models._BASE}
        case.core.submit.side_effect=AssertionError("Внешние действия запрещены проверкой.")
        case.runner.planner=planning
        case.runner.executor=executor.Executor(case.core)
        original=executor._path

        def receipt_path(*parts):
            if parts[:3]==("StreamXR","Roy","receipts"):
                return case.path.parent.joinpath(*parts[2:])
            return original(*parts)

        probe=case.runner.executor.submit
        def submit(*args,**kwargs):
            try:
                return probe(*args,**kwargs)
            except Exception as exc:
                import traceback
                print("submit",[(type(error).__name__,[(t.name,t.lineno) for t in traceback.extract_tb(error.__traceback__)[-3:]])
                                for error in (exc,exc.__context__) if error],flush=True)
                raise
        case.runner.executor.submit=submit
        with patch.object(executor,"_path",side_effect=receipt_path), patch.object(planning,"_request",instrument):
            case.command(arg="Вычисли 180 минус 174. Объясни, как проверить результат обратным действием.")
            status=case.drive(limit=20)
            case.core.submit.assert_not_called()
            case.api.send.assert_not_called()
            steps=governance.schedule(case.db,case.goal())
            if status!="done":
                print(json.dumps({"status":status,"calls":calls,"events":case.events(),"note":case.goal()["note"],
                                  "reasons":[[s['kind'],s.get('work_type'),s["reason"]] for s in steps]},ensure_ascii=False),flush=True)
            case.assertEqual(status,"done")
            case.assertTrue(all(s["state"]=="pass" and governance.verified(case.db,case.goal(),s) for s in steps))
            answer=" ".join(s["answer"] for s in steps)
            case.assertRegex(answer,r"\b6\b")
            case.assertRegex(answer,r"174\s*\+\s*6\s*=\s*180|6\s*\+\s*174\s*=\s*180")
            report={"model":models._BASE,"status":status,"events":case.events(),
                    "steps":[{k:s[k] for k in ("seq","role","work_type","reviewer","state")} for s in steps]}
            report.update(elapsed_ms=round(1000*(time.monotonic()-start)),calls=calls,
                          free_gpu_ram_mib_before=initial,free_gpu_ram_mib_after=models._free(),
                          allowed_network="127.0.0.1:11434")
            print(json.dumps(report,ensure_ascii=False))
    finally:
        models.disable()
        case.doCleanups()


if __name__=="__main__":
    run()
