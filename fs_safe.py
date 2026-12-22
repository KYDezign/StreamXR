# -*- coding: utf-8 -*-
from pathlib import Path
from repo_root import repository_root
DEFAULT_PATH = repository_root() / "SESSION.md"
def norm(p=None):
    return p if p else DEFAULT_PATH
def fs_read(path=None, **kw):
    p = Path(norm(path))
    if not p.exists():
        alt = Path(DEFAULT_PATH)
        if alt.exists():
            p = alt
        else:
            raise FileNotFoundError(str(p))
    return p.read_text(encoding="utf-8", errors="replace")
