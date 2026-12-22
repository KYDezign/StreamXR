"""Hand a locked course role to the next packaged interpreter between operations."""
import os
from pathlib import Path
import tempfile


LEGACY_HANDOFF = b"streamxr:finish-current-step-for-update"


def marker(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def user_paused(folder):
    signal = marker(folder / "pause")
    return signal is not None and signal != LEGACY_HANDOFF


def at_boundary(folder):
    generation = os.environ.get("STREAMXR_COURSE_GENERATION")
    if user_paused(folder):
        return True
    if not generation:
        return marker(folder / "pause") == LEGACY_HANDOFF
    target = marker(folder / "runtime-generation")
    return target is not None and target != generation.encode("ascii")


def register(folder, role):
    """Called only by the owner after acquiring the matching exclusive role lock."""
    generation = os.environ.get("STREAMXR_COURSE_GENERATION")
    if not generation:
        return
    target = folder / (role + ".generation")
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as output:
        pending = Path(output.name)
        output.write(generation.encode("ascii"))
    try:
        os.replace(pending, target)
    finally:
        pending.unlink(missing_ok=True)
