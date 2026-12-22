"""One-shot private MCP stdio server + client. No listener, shell, editor or file tools."""
import json
from pathlib import Path
import subprocess
import sys
import threading

_PROTOCOL = "2025-03-26"
_MAX = 131072
_MAX_IN = 7 * 1024 * 1024
_FIELDS = dict(provider={"type":"string","enum":["codex","qwen"]}, model={"type":"string"},
               effort={"type":"string"}, system={"type":"string"}, data={"type":"object"},
               schema={"type":"object"}, budget={"type":"integer","minimum":1,"maximum":8192})
_TOOL = {"name":"roy_infer","description":"Return a structured model response without any actions.",
         "inputSchema":{"type":"object","properties":{**_FIELDS,
           "images":{"type":"array","minItems":1,"maxItems":4,"items":{"type":"string","maxLength":1666668}}},
           "required":list(_FIELDS),"additionalProperties":False}}


_ISSUES=("validation","catalog","provider","receipt","timeout","schema","image_receipt","vision_unavailable","quota","rate","auth","length")
# Never include a field value, exception text or an arbitrary model-supplied key in IPC errors.
_HINTS=("object","array","count","integer","range","string","length","enum","boolean","fields",
        "program","note","sheet_codes","items","kind","material","yaw","dimension","rows","no_call","format","tool_output",
        "connection","availability","forbidden","bad_request","cli_error","empty_reply","no_output","cli_response",
        "dns","reset","refused","unreachable","connect_timeout","headers_timeout","body_timeout",
        "socket","tls_chain","tls_host","tls_date","tls_handshake","aborted","url","stream_started","post_tls","post_connect","pre_connect","pre_socket",
        "stream_complete","stream_interrupted","session_only","post_only","invalid_option","process_denied")


def _diagnosis(x, spec):
    """Return a closed vocabulary of validation errors, never the rejected answer."""
    t=spec.get("type")
    if t=="object" and isinstance(x,dict):
        props=spec.get("properties",{})
        if not set(spec.get("required",[])) <= x.keys() <= props.keys():
            return "fields"
        for k,v in x.items():
            try:_check(v,props[k])
            except ValueError:
                if k in ("x","y","z","w","d","h"):return "dimension"
                if k=="items" and type(v) is list:return _diagnosis(v,props[k])
                return k if k in _HINTS else _diagnosis(v,props[k])
    if t=="array" and type(x) is list:
        if not spec.get("minItems",0)<=len(x)<=spec.get("maxItems",1024):return "count"
        for v in x:
            try:_check(v,spec["items"])
            except ValueError:return _diagnosis(v,spec["items"])
    if "enum" in spec:return "enum"
    if t=="string" and type(x) is str:return "length"
    return t if t in _HINTS else ""


class CallError(ValueError):
    def __init__(self,phase,hint=""):
        self.phase=phase
        self.hint=hint if hint in _HINTS else ""
        super().__init__("Invalid MCP response")

def _require(ok):
    if not ok:
        raise ValueError("Invalid MCP response")


def _check(x, spec):
    t = spec.get("type")
    if t == "object":
        _require(type(x) is dict and set(spec.get("required", [])) <= x.keys() <= spec["properties"].keys())
        for k, v in x.items():
            _check(v, spec["properties"][k])
    elif t == "array":
        _require(type(x) is list and spec.get("minItems",0) <= len(x) <= spec.get("maxItems",1024))
        for v in x:
            _check(v,spec["items"])
    elif t == "string":
        _require(type(x) is str and "\0" not in x and spec.get("minLength",0) <= len(x) <= spec.get("maxLength",32768))
    elif t == "integer":
        _require(type(x) is int and spec.get("minimum",x) <= x <= spec.get("maximum",x))
    elif t == "boolean":
        _require(type(x) is bool)
    else:
        _require(False)
    _require("enum" not in spec or x in spec["enum"])


def _wire(x):
    return json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(",",":"))


def _validate(args):
    from .bot import SECRET
    _require(type(args) is dict and args.keys() in (_FIELDS.keys(), _FIELDS.keys() | {"images"}))
    if "images" in args:
        from .scene_pixels import MAX_SHEETS, MAX_JPEG
        images = args["images"]
        _require(args["provider"] == "qwen" and type(images) is list and 1 <= len(images) <= MAX_SHEETS)
        _require(all(type(b) is str and 0 < len(b) <= 4*((MAX_JPEG+2)//3) for b in images))
        _require(len(_wire(args).encode()) < _MAX_IN - 512)
        # Image bytes are validated as actual JPEGs independently before becoming files.
        args = {k:args[k] for k in _FIELDS}
    _require(args["provider"] in ("qwen","codex") and type(args["budget"]) is int and 1 <= args["budget"] <= 8192)
    _require(all(type(args[k]) is str and args[k].strip() for k in ("system","model","effort")))
    _require(type(args["data"]) is dict and type(args["schema"]) is dict and args["schema"].get("type") == "object")
    raw = _wire(args)
    _require(len(raw.encode()) < _MAX - 512 and not SECRET.search(raw))
    _require(not any(SECRET.search(x) for x in _strings(args)))


def _strings(x):
    if isinstance(x,str):
        yield x
    elif isinstance(x,(list,tuple,dict)):
        for v in x.values() if isinstance(x,dict) else x:
            yield from _strings(v)


def _complete(args):
    _validate(args)
    if args["provider"] == "codex":
        from .codex_mcp import complete
    else:
        from .qwen_mcp import complete
    reply = complete(**{k:v for k,v in args.items() if k != "provider"})
    try:_check(reply,args['schema'])
    except ValueError:raise CallError('schema',_diagnosis(reply,args['schema'])) from None
    return {"content":[{"type":"text","text":_wire(reply)}]}


def serve(src, dst):
    phase = 0
    while True:
        line = src.readline(_MAX_IN+1)
        if not line or len(line) > _MAX_IN:
            break
        ref = None
        try:
            packet = json.loads(line)
            method, ref = packet["method"], packet.get("id")
            params = packet.get("params", {})
            _require(packet.get("jsonrpc") == "2.0")
            if method == "initialize" and phase == 0:
                result = {"protocolVersion":_PROTOCOL,"capabilities":{"tools":{}},
                          "serverInfo":{"name":"streamxr-roy","version":"1.0"}}
                phase = 1
            elif method == "notifications/initialized" and phase == 1 and ref is None:
                phase = 2
                continue
            elif method == "tools/list" and phase == 2:
                result = {"tools":[_TOOL]}
            elif method == "tools/call" and phase == 2 and ref is not None and params["name"] == _TOOL["name"]:
                phase = 3
                result = _complete(params["arguments"])
            else:
                raise ValueError()
            response = {"result":result}
        except Exception as exc:
            response = {"error":{"code":-32602,"message":"Roy MCP request failed"}}
            issue=getattr(exc,"phase",None)
            if issue in _ISSUES:response["error"]["phase"]=issue
            if issue in ("schema","provider") and getattr(exc,"hint","") in _HINTS:
                response["error"]["hint"]=exc.hint
        dst.write((_wire({"jsonrpc":"2.0","id":ref,**response})+"\n").encode())
        dst.flush()
        if phase == 3 or "error" in response:
            return


def call(args):
    _validate(args)
    timeout = 117
    if args["provider"]=="qwen":
        from .qwen_mcp import request_seconds
        timeout = request_seconds(args["effort"],args["budget"])+12
    with subprocess.Popen([sys.executable,"-B","-X","utf8","-m","streamxr.roy.brain_mcp"],
                          cwd=Path(__file__).resolve().parents[2],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as p:
        timer = threading.Timer(timeout,p.kill)
        timer.daemon = True
        timer.start()
        try:
            def rpc(ref,method,params):
                packet = {"jsonrpc":"2.0","method":method,"params":params}
                if ref is not None:
                    packet["id"] = ref
                p.stdin.write((_wire(packet)+"\n").encode())
                p.stdin.flush()
                if ref is not None:
                    msg = json.loads(p.stdout.readline(_MAX+1))
                    _require(msg["jsonrpc"] == "2.0" and msg["id"] == ref)
                    if "error" in msg:
                        phase=msg["error"].get("phase") if isinstance(msg["error"],dict) else None
                        if phase in _ISSUES:raise CallError(phase,msg["error"].get("hint",""))
                        raise ValueError("Invalid MCP response")
                    return msg["result"]
            info = rpc(1,"initialize",{"protocolVersion":_PROTOCOL,"capabilities":{},
                                      "clientInfo":{"name":"roy","version":"1.0"}})
            _require(info["protocolVersion"] == _PROTOCOL and "tools" in info["capabilities"])
            rpc(None,"notifications/initialized",{})
            _require(rpc(2,"tools/list",{})["tools"] == [_TOOL])
            from . import activity
            with activity.track(args["provider"],args["model"],args["effort"]):
                result = rpc(3,"tools/call",{"name":_TOOL["name"],"arguments":args})
                _require(not result.get("isError") and len(result["content"]) == 1 and result["content"][0]["type"] == "text")
                answer = json.loads(result["content"][0]["text"])
                _check(answer,args["schema"])
                return answer
        finally:
            timer.cancel()
            if p.poll() is None:
                p.kill()


if __name__ == "__main__":
    serve(sys.stdin.buffer,sys.stdout.buffer)
