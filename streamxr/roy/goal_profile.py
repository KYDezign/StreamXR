"""Pin an ordinary goal to its owner, request, channel and selected Roy profile."""
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from hashlib import sha256

from . import brain, dispatch


class ProfileChanged(brain.Unavailable):
    def __init__(self):
        super().__init__("Изменились условия цели или профиль Роя. Требуется подтверждение владельца.")


_active = ContextVar("roy_goal_profile", default=None)
_FIELDS = ("provider", "model", "effort", "revision")


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_goal_profiles(
        goal INTEGER PRIMARY KEY, owner INTEGER NOT NULL, project TEXT NOT NULL,
        private INTEGER NOT NULL, body_hash TEXT NOT NULL, provider TEXT NOT NULL,
        model TEXT NOT NULL, effort TEXT NOT NULL, revision INTEGER NOT NULL)""")


def _saved(db, n):
    record = db.execute("""SELECT owner, project, private, body_hash, provider, model, effort, revision
                           FROM roy_goal_profiles WHERE goal=?""", (n,)).fetchone()
    return tuple(record) if record is not None else None


def _snapshot(db, row):
    live = db.execute("""SELECT owner, project, body,
        NOT EXISTS (SELECT 1 FROM roy_group_goals WHERE goal=goals.id)
        FROM goals WHERE id=?""", (row["id"],)).fetchone()
    if live is None or tuple(live[:3]) != (row["owner"], row["project"], row["body"]):
        raise ProfileChanged()
    owner, project, body, private = live
    if owner <= 0 or owner != brain.owner(db):
        raise ProfileChanged()
    from . import project_stream
    state = project_stream.binding(db, row["id"]) or brain.snapshot(db)
    if state["provider"] == "unavailable":
        raise ProfileChanged()
    return (owner, project, private, sha256(body.encode()).hexdigest(),
            *(state[key] for key in _FIELDS))


def current(db, row):
    """Recheck inside the caller's claim/publication transaction. Legacy rows have no pin."""
    n = row["id"]
    active = _active.get()
    expected = active[2] if active and active[0] is db and active[1] == n else None
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='roy_goal_profiles'").fetchone():
        return expected is None
    saved = _saved(db, n)
    if saved is None:
        return expected is None
    try:
        return (expected is None or expected == saved) and saved == _snapshot(db, row)
    except ProfileChanged:
        return False


@contextmanager
def bound(db, row, *, private):
    """First phase pins once. Resume never replaces a pin or promotes private-only data."""
    n = row["id"]
    with ExitStack() as stack:
        with dispatch.locked(db):
            install(db)
            pin = _snapshot(db, row)
            if type(private) is not bool or bool(pin[2]) != private:
                raise ProfileChanged()
            saved = _saved(db, n)
            if saved is None:
                db.execute("INSERT INTO roy_goal_profiles VALUES(?,?,?,?,?,?,?,?,?)", (n, *pin))
            elif saved != pin:
                raise ProfileChanged()
            # brain.turn retains the stricter local override for groups and local-only requests.
            from . import project_stream
            if private and project_stream.binding(db, n):
                stack.enter_context(brain.scoped(n))
            effective = stack.enter_context(brain.turn(db, row["owner"], row["body"], private=private))
        token = _active.set((db, n, pin))
        try:
            yield effective
            if not current(db, row):
                raise ProfileChanged()
        finally:
            _active.reset(token)
