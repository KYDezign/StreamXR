"""Local StreamXR desktop endpoint. Private credential for this run, no Telegram operations."""
from contextlib import closing, contextmanager
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import secrets
import sqlite3
import threading
from . import brain

_LIMIT = 131072
_BUSY = threading.BoundedSemaphore(2)


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError()
    return obj


def request(db, req):
    from .bot import SECRET
    if not isinstance(req, dict):
        raise ValueError()
    action = req.get("action")
    if "desktopRoute" in req:
        from . import project_stream
        route=req["desktopRoute"]
        if type(route) is not dict or action not in ("status","infer") or "operation" in req or "projectScope" in req:
            raise ValueError()
        with brain.scoped(route):
            result=request(db,{k:v for k,v in req.items() if k!="desktopRoute"})
            if action=="status":
                result["context"]=project_stream.desktop_context(db,route)
            return result
    if "projectScope" in req:
        from . import project_stream
        n = req["projectScope"]
        if type(n) is not int or action not in ("status", "infer") or "operation" in req:
            raise ValueError()
        project_stream.require_scope(db, n)
        with brain.scoped(n):
            return request(db, {k:v for k,v in req.items() if k != "projectScope"})
    if "operation" in req and action != "status":
        raise ValueError()
    if action == "status":
        if set(req) == {"action", "operation"}:
            from . import goal_route
            return goal_route.status(db, req["operation"])
        if set(req) != {"action"}:
            raise ValueError()
        return {"state":brain.snapshot(db),"catalog":brain.catalog()}
    if not brain.owner(db):
        raise ValueError()
    if action == "project_stream":
        from . import project_stream
        return project_stream.stream(db,req)
    if action in ("semantic","semantic_review"):
        from . import semantic_service
        return semantic_service.request(db,req)
    if action == "project_lessons":
        from . import project_advice
        return project_advice.checked(db,req)
    if action == "project_advice":
        if "resume" in req:
            from . import peer_checks
            return peer_checks.resume(db,req)
        from . import direct_review
        return direct_review.request(db,req)
    if action == "workshop_lesson":
        from . import lesson_audit
        return lesson_audit.request(db,req)
    if action == "workshop_review":
        from . import workshop_review
        return workshop_review.request(db,req)
    if action == "preview":
        from . import preview
        return preview.read(db,req)
    if action == "pulse" and set(req)=={"action"}:
        from . import activity
        return activity.snapshot(db)
    if action == "progress":
        if set(req) != {"action", "project"}:
            raise ValueError()
        from . import project_progress
        return project_progress.snapshot(db, req["project"])
    if action == "select" and req.get("confirm") is True:
        with db:
            db.execute("BEGIN IMMEDIATE")
            state = brain.select(db, req["provider"], req["model"], req["effort"], req["revision"])
        return {"state":state,"catalog":brain.catalog()}
    if action != "infer" or type(req.get("revision")) is not int:
        raise ValueError()
    chosen = brain.snapshot(db)
    if req["revision"] != chosen["revision"] or chosen["provider"] == "local":
        raise brain.Unavailable("Модель изменилась. Повторите запрос.")
    messages = req["messages"]
    if not isinstance(messages, list) or not 1 <= len(messages) <= 40:
        raise ValueError()
    for msg in messages:
        if (type(msg) is not dict or set(msg) != {"role","content"}
                or msg["role"] not in ("system","assistant","user")
                or type(msg["content"]) is not str or SECRET.search(msg["content"])
                or (msg["role"] == "user" and brain.local_only(msg["content"]))):
            raise brain.Unavailable("Этот запрос нельзя передать в облако. Выберите локальную модель.")
    if messages[0]["role"] != "system" or len(messages) < 2:
        raise ValueError()
    if not _BUSY.acquire(False):
        raise brain.Unavailable("Идут два расчёта. Дождитесь ответа.")
    try:
        with brain.turn(db,brain.owner(db),state=chosen):
            result = brain.infer(messages[0]["content"],{"messages":messages[1:]},req["format"],req["budget"])
        text = json.dumps(result,ensure_ascii=False)
        if SECRET.search(text):
            raise ValueError()
        return {"text":text,"model":chosen["model"],"revision":chosen["revision"]}
    finally:
        _BUSY.release()


class _Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(4)

    def send_json(self, status, payload):
        raw = json.dumps(payload,ensure_ascii=False).encode()
        if len(raw) > _LIMIT:
            status,raw = 400,b"{}"
        self.send_response(status)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(raw)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        try:
            if (self.path != "/roy" or self.headers.get("Origin") or self.headers.get("Transfer-Encoding")
                    or self.headers.get("Host") != "127.0.0.1:"+str(self.server.server_port)
                    or not hmac.compare_digest(self.headers.get("Authorization",""), "Bearer "+self.server.token)):
                return self.send_json(403,{})
            n = int(self.headers.get("Content-Length","0"))
            if not 0 < n <= _LIMIT:
                raise ValueError()
            data = json.loads(self.rfile.read(n), object_pairs_hook=_unique)
            with closing(sqlite3.connect(self.server.db,timeout=2)) as db:
                payload = request(db,data)
        except brain.Unavailable as exc:
            return self.send_json(409,{"error":str(exc)})
        except sqlite3.Error:
            return self.send_json(503,{"error":"Хранилище Роя пока недоступно."})
        except (TypeError,KeyError,ValueError,RecursionError):
            return self.send_json(400,{"error":"Проверьте выбор модели и обновите список."})
        return self.send_json(200,payload)


@contextmanager
def running(home):
    path = home / "brain-endpoint.json"
    dbfile = home / "roy.sqlite3"
    stop = threading.Event()
    def periodic():
        while not stop.is_set():
            brain.refresh()
            stop.wait(300)
    with ThreadingHTTPServer(("127.0.0.1",0),_Handler) as server:
        server.db = dbfile
        server.token = secrets.token_hex(32)
        with closing(sqlite3.connect(dbfile)) as db:
            brain.install(db)
        threading.Thread(target=periodic,name="StreamRoyModels",daemon=True).start()
        thread = threading.Thread(target=server.serve_forever,args=(.15,),name="StreamRoyDesktop",daemon=True)
        thread.start()
        try:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(port=server.server_port,token=server.token)),encoding="utf-8")
            os.replace(tmp,path)
            yield
        finally:
            stop.set()
            path.unlink(missing_ok=True)
            server.shutdown()
            thread.join(2)
