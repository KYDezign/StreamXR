"""Roy verifier: create a local-only snapshot of the owner's development tree and test a fresh clone."""
import hashlib, json, os, shutil, subprocess, tempfile, time
from pathlib import Path
from .plan_revision import ROOT,git,inputs
from .dev_evidence import measure

def repair_paths(folder):
    import re
    path=ROOT/"docs/audit-structure.json"
    old=path.read_bytes()
    prefix=json.dumps(str(ROOT))[1:-1]
    def relative(m):
        return m[1]+m[2].replace(chr(92)*2,"/")+'"'
    updated,n=re.subn(r'("root":\s*")'+re.escape(prefix+chr(92)*2)+r'([a-zA-Z0-9_\\-]+)"',relative,old.decode("utf-8-sig"))
    if n:
        json.loads(updated)
        (folder/"audit-before.json").write_bytes(old)
        if path.read_bytes()!=old:raise ValueError("concurrent update")
        path.write_bytes((old[:3] if old.startswith(bytes.fromhex("efbbbf")) else b"")+updated.encode())

def run(folder):
    repair_paths(folder)
    cache=Path(os.environ["LOCALAPPDATA"])/"StreamXR"/"ReviewBuild"
    cache.mkdir(parents=True,exist_ok=True)
    if cache.resolve()!=cache or cache.drive.lower()==ROOT.drive.lower():
        raise ValueError("Independent drive unavailable")
    tmp=Path(tempfile.mkdtemp(prefix="run-",dir=cache))
    src=tmp/"snapshot"
    clean=tmp/"clean"
    src.mkdir()
    env={k:v for k,v in os.environ.items() if not k.startswith(("STREAMXR_","GIT_")) and k not in ("PYTHONPATH","CARGO_TARGET_DIR")}
    env["PATH"]=os.pathsep.join(s for s in env["PATH"].split(os.pathsep) if Path(s).drive.lower()!=ROOT.drive.lower())
    env.update(PYTHONUTF8="1",CARGO_NET_OFFLINE="true",CARGO_TARGET_DIR=str(cache/"cargo-target"),NO_COLOR="1",CARGO_BUILD_JOBS="6",CARGO_PROFILE_TEST_DEBUG="0")
    log=folder/"portable.log"
    def cmd(cwd,*args,ok=(0,),timeout=180):
        with log.open("ab") as out:
            out.write(("\n$ "+" ".join(args)+"\n").encode())
            out.flush()
            p=subprocess.run(args,cwd=cwd,env=env,stdout=out,stderr=subprocess.STDOUT,timeout=timeout,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            out.write(f"\nexit={p.returncode}\n".encode())
        if p.returncode not in ok:raise RuntimeError(args[0]+" exit "+str(p.returncode))
        return p.returncode
    (folder/"location").write_text(str(tmp),encoding="utf8")
    files=git("ls-files","-co","--exclude-standard","-z").decode().split("\0")
    for name in files:
        if not name:continue
        p=ROOT/name
        if not p.is_file():continue
        if p.resolve()!=p or not p.is_relative_to(ROOT):raise ValueError("link")
        target=src/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,target)
    cmd(src,"git","init","-q")
    cmd(src,"git","-c","core.autocrlf=false","add","-f","--",".")
    cmd(src,"git","-c","user.name=Roy","-c","user.email=roy@localhost","-c","commit.gpgsign=false","commit","-qm","Verification snapshot")
    cmd(tmp,"git","-c","core.autocrlf=false","clone","--no-local","snapshot","clean")
    status=subprocess.check_output(["git","status","--porcelain"],cwd=clean,env=env)
    if status:raise ValueError("dirty checkout")
    head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=clean,env=env).decode().strip()
    # The archive is produced from the exact clean checkout used for testing, including LFS working files.
    import zipfile
    archive=folder/"tested.zip"
    members=sorted(set(x for x in files if x and (src/x).is_file()))
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as package:
        package.comment=head.encode()
        for name in members:
            if (src/name).read_bytes()!=(clean/name).read_bytes():
                raise ValueError("checkout drift "+name)
            package.write(clean/name,name)
    with zipfile.ZipFile(archive) as package:
        if package.testzip() or package.comment!=head.encode():
            raise ValueError("archive mismatch")
    with archive.open("rb") as f:
        archive_sha=hashlib.file_digest(f,"sha256").hexdigest()
    bash=str(Path(os.environ["ProgramFiles"])/"Git/bin/bash.exe")
    cmd(clean,bash,"-c","""grep -rnF '%s' --include='*.py' --include='*.rs' --include='*.js' --include='*.json' .""" % ("D:"+chr(92)),ok=(1,))
    cmd(clean,bash,"-c","ls knowledge_seed.factory.json",ok=(2,))
    if any(clean.rglob("knowledge_seed.factory.json")):raise ValueError("unexpected legacy seed")
    (folder/"W05.log").write_bytes(log.read_bytes())
    # Existing dependencies only. No package install scripts, network, junctions or D drive redirects.
    shutil.copytree(ROOT/"work/semantic-tools",tmp/"python-libs",ignore=shutil.ignore_patterns("__pycache__"))
    env["PYTHONPATH"]=str(tmp/"python-libs")
    cmd(clean/"frontend","npm.cmd","ci","--offline","--ignore-scripts","--no-audit","--no-fund")
    cmd(clean,bash,"scripts/dev.sh","test",timeout=2400)
    receipt=json.loads((clean/"work/dev-last.json").read_bytes())
    if receipt["results"]!=measure(clean/"work"/receipt["folder"]):raise ValueError("receipt mismatch")
    receipt.update(snapshot=head,archive_sha256=archive_sha,archive_files=len(members),base=git("rev-parse","HEAD").decode().strip(),status="clean before dependencies",
                   drive=tmp.drive,exit=0,portable_log=hashlib.sha256(log.read_bytes()).hexdigest())
    (folder/"proof.json").write_text(json.dumps(receipt,indent=2),encoding="utf8")
    return receipt
