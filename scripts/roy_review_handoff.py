"""Local-only review handoff to Roy. There is deliberately no Telegram upload command."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from streamxr.roy import control, review_exchange, service


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sha256")
    parser.add_argument("--queue", metavar="APPROVED_BASENAME")
    parser.add_argument("--group", help="Exact title of the already pinned group")
    parser.add_argument("--reply-to", type=int, help="Nolik's original review message in the group")
    args = parser.parse_args()
    file = (control.home() / "roy.sqlite3").resolve(strict=True)
    mode = "rw" if args.queue else "ro"
    with closing(sqlite3.connect(file.as_uri() + "?mode=" + mode, uri=True, timeout=4)) as db:
        db.row_factory = sqlite3.Row
        if args.queue:
            if not args.group or not args.reply_to or (service.snapshot() or {}).get("kind") != "linked":
                parser.error("Нужны работающий Рой, название группы и номер сообщения Нолика.")
            review_exchange.enqueue(db, args.queue, args.sha256, args.group, args.reply_to)
        deadline = time.monotonic() + (45 if args.queue else 0)
        while True:
            row = db.execute("""SELECT filename,digest,state,mid,answered,error
                FROM roy_review_delivery WHERE digest=?""", (args.sha256,)).fetchone()
            if row is None:
                raise SystemExit("Пакет не зарегистрирован.")
            if row["state"] not in ("queued","sending") or time.monotonic() >= deadline:
                print(json.dumps(dict(row)))
                return int(row["state"] != "sent")
            time.sleep(.5)


if __name__ == "__main__":
    sys.exit(main())
