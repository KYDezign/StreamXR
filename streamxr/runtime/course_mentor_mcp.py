"""Read-only stdio MCP for the single lesson selected by StreamXR for independent review."""
import json
import sys
from pathlib import Path


def serve(packet_path):
    for line in sys.stdin.buffer:
        request = json.loads(line)
        if "id" not in request:
            continue
        method = request.get("method")
        params = request.get("params", {})
        if method == "initialize":
            result = {"protocolVersion":params.get("protocolVersion","2025-06-18"),
                      "serverInfo":{"name":"streamxr-lesson","version":"1.0"}, "capabilities":{"tools":{}}}
        elif method == "tools/list":
            result = {"tools":[{"name":"lesson_evidence","description":"Read the assignment, learner explanation, acceptance criteria and independent Figma observations for this review.",
                    "annotations":{"readOnlyHint":True,"destructiveHint":False,"idempotentHint":True,"openWorldHint":False},
                    "inputSchema":{"type":"object","properties":{},"additionalProperties":False}}]}
        elif method == "tools/call" and params.get("name") == "lesson_evidence" and not params.get("arguments"):
            result = {"content":[{"type":"text","text":packet_path.read_text(encoding="utf8")}]}
        elif method in ("ping","resources/list","resources/templates/list","prompts/list"):
            key = {"resources/list":"resources","resources/templates/list":"resourceTemplates","prompts/list":"prompts"}.get(method)
            result = {key:[]} if key else {}
        else:
            print(json.dumps({"jsonrpc":"2.0","id":request["id"],"error":{"code":-32601,"message":"Unknown lesson operation"}}),flush=True)
            continue
        print(json.dumps({"jsonrpc":"2.0","id":request["id"],"result":result},ensure_ascii=True),flush=True)


if __name__ == "__main__":
    serve(Path(sys.argv[1]))
