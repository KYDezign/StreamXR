#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
case "${1:-test}" in
  test|verify) ;;
  *) echo "Usage: scripts/dev.sh [test|verify]" >&2; exit 2 ;;
esac
export PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1
mkdir -p work
run=$(mktemp -d work/dev-test.XXXXXXXX)
if ! python -c "import jsonschema, rdflib, pyshacl, z3" 2>/dev/null && [ -d work/semantic-tools ]; then
  export PYTHONPATH="$(python -c 'from pathlib import Path; print(Path("work/semantic-tools").resolve())')"
fi
export TEMP="$(python -c 'from pathlib import Path; import tempfile; print(Path(tempfile.gettempdir()).resolve())')"
export TMP="$TEMP" TMPDIR="$TEMP"
python -m streamxr.roy.dev_evidence start "$run"
echo '[1/3] npm test'
(cd frontend && npm test) 2>&1 | tee "$run/node.log"
echo '[2/3] Python unittest'
python -m unittest discover -s tests -p "test_*.py" 2>&1 | tee "$run/python.log"
echo '[3/3] Rust cargo test --lib'
(cd frontend/src-tauri && cargo test --lib --locked) 2>&1 | tee "$run/rust.log"
if [ "${1:-test}" = verify ]; then
  python scripts/version_sync.py --check
  python scripts/check_roy_ontology.py
fi
python -m streamxr.roy.dev_evidence finish "$run"
echo "StreamXR ${1:-test} OK"
