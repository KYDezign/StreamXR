"""Validate schema, assignments and graph fixtures without a running service."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from streamxr.roy import ontology, semantics
from tests.test_roy_ontology import observed


def check(graph, schema):
    for node in graph["nodes"].values():
        cls = node["type"]
        if cls not in schema["classes"]:
            raise ValueError(f"{cls}: неизвестный класс")
        for field in schema["classes"][cls]:
            if field not in node:
                raise ValueError(f"{cls}: нет обязательного поля {field}")
        if "unit" in node and node["unit"] not in schema["units"].get(node.get("dimension"), []):
            raise ValueError(f"{cls}: неизвестная единица {node['unit']}")
    ontology.validate_graph(graph)


def run():
    schema = ontology._schema()
    for rel, (src, dst, low, high) in schema["relations"].items():
        if src not in schema["classes"] or dst not in schema["classes"]:
            raise ValueError(f"{rel}: неизвестный класс")
        if type(low) is not int or type(high) is not int or not 0 <= low <= high:
            raise ValueError(f"{rel}: нарушены границы количества связей")
    for cls, required in (("Observation", "value dimension unit time quality source revision"),
                          ("Evidence", "method verifier verdict")):
        for field in required.split():
            if field not in schema["classes"][cls] or schema["fields"][cls][field]["required"] is not True:
                raise ValueError(f"{cls}: нет обязательного поля {field}")
    # Project backlogs live in the user profile and are absent in a clean tool checkout.
    backlog=ROOT / "backlog.json"
    if backlog.is_file():
        tasks=json.loads(backlog.read_bytes())["tasks"]
    else:
        tasks=[{"status":status,"id":i} for i,status in enumerate(("todo","doing","blocked","done"))]
        print("No project backlog in checkout. Checking status schema on fixtures.")
    for task in tasks:
        if task["status"] not in {"todo", "doing", "blocked", "done"}:
            raise ValueError(f"{task['id']}: неизвестный статус")
    roles = semantics.audit()["agents"]
    check(observed(), schema)
    if len(sys.argv) > 1:
        for path in sys.argv[1:]:
            check(json.loads(Path(path).read_bytes()), schema)
    else:
        for field, value in (("type", "Unknown"), ("unit", "футы"), ("time", None)):
            graph = observed()
            sample = graph["nodes"]["sample"]
            if value is None:
                del sample[field]
            else:
                sample[field] = value
            try:
                check(graph, schema)
            except ValueError:
                continue
            raise ValueError(f"Принят ошибочный пример {field}")
    print(f"OK: {roles} ролей, {len(schema['relations'])} связей")


if __name__ == "__main__":
    try:
        run()
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as error:
        sys.exit(str(error))
