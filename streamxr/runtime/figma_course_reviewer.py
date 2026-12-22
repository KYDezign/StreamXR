"""Drain durable mentor requests separately from the local learner."""
import argparse
from . import figma_course_lifecycle as lifecycle
import ctypes
from ctypes import wintypes
import hashlib
import msvcrt
import os
from pathlib import Path
import sqlite3
import time

from .course_mentor import recover_unread_reviews
from .course_mentor_dispatch import dispatch_pending


def event_name(folder):
    identity = os.path.normcase(str(folder.resolve())).encode("utf-8")
    return "Local\\StreamXR.Lesson." + hashlib.sha256(identity).hexdigest()[:32]


def event_api():
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateEventW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
    api.CreateEventW.restype = wintypes.HANDLE
    api.OpenEventW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
    api.OpenEventW.restype = wintypes.HANDLE
    api.SetEvent.argtypes = (wintypes.HANDLE,)
    api.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    api.WaitForSingleObject.restype = wintypes.DWORD
    api.CloseHandle.argtypes = (wintypes.HANDLE,)
    return api


def notify_reviewer(folder):
    api = event_api()
    event = api.OpenEventW(2, False, event_name(folder))  # EVENT_MODIFY_STATE
    if event:
        try:
            api.SetEvent(event)
        finally:
            api.CloseHandle(event)


def retry_interrupted(db, attempt_id, revision):
    # Requeue only the current interrupted revision. A double click cannot make two requests.
    with db:
        changed = db.execute("""UPDATE course_mentor_reviews SET status='queued',feedback='',claimed_at=NULL
            WHERE attempt_id=? AND revision=? AND status='needs_attention'
            AND EXISTS(SELECT 1 FROM practice_attempts a WHERE a.id=attempt_id AND a.revision=course_mentor_reviews.revision)""",
            (attempt_id, revision)).rowcount
        if not changed:
            row = db.execute("SELECT status FROM course_mentor_reviews WHERE attempt_id=? AND revision=?", (attempt_id,revision)).fetchone()
            if not row or row[0] not in {"queued","reviewing","passed","revise"}:
                raise ValueError("Эта попытка уже не ожидает повторной отправки")


def dispatch_next(db):
    with db:
        # An interrupted call may already have consumed a review. Keep it available for investigation.
        db.execute("""UPDATE course_mentor_reviews SET status='needs_attention',feedback=?
            WHERE status='reviewing' AND claimed_at < ?""",
            ("Проверка прервалась. Нужен повторный сигнал наставнику.", time.time()-900))
    row = db.execute("""SELECT attempt_id,revision FROM course_mentor_reviews WHERE status='queued'
                        ORDER BY requested_at,attempt_id,revision LIMIT 1""").fetchone()
    if not row:
        return False
    dispatch_pending(db, *row)
    return True


def run(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder/"mentor.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return
        lifecycle.register(folder,"mentor")
        api = event_api()
        event = api.CreateEventW(None, False, False, event_name(folder))
        if not event:
            raise ctypes.WinError(ctypes.get_last_error())
        db = None
        try:
            while not lifecycle.at_boundary(folder):
                try:
                    if db is None and (folder/"catalog.sqlite3").is_file():
                        db = sqlite3.connect(folder/"catalog.sqlite3", timeout=12)
                        recover_unread_reviews(db)
                    if db is not None and dispatch_next(db):
                        continue
                except sqlite3.OperationalError as error:
                    if "locked" not in str(error) and "busy" not in str(error):
                        raise
                # Wake immediately on a committed lesson. Recheck pause/recover missed signals locally.
                api.WaitForSingleObject(event, 5000)
        finally:
            if db is not None:
                db.close()
            api.CloseHandle(event)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--retry", nargs=2, metavar=("ATTEMPT","REVISION"))
    args = parser.parse_args()
    if args.retry:
        with sqlite3.connect((args.folder/"catalog.sqlite3").resolve().as_uri()+"?mode=rw", uri=True, timeout=5) as connection:
            retry_interrupted(connection, args.retry[0], int(args.retry[1]))
        notify_reviewer(args.folder)
    else:
        run(args.folder)
