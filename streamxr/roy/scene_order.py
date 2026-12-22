"""Owner-side project order. Never callable from a model, message text, or incoming document."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time
import uuid

from . import brain, dispatch, goals, scene_plan

NAME="scene-v1"
def install(db):
    from . import scene_acceptance
    scene_acceptance.install(db)
    db.execute("""CREATE TABLE IF NOT EXISTS roy_scene_jobs(
        goal INTEGER PRIMARY KEY, config TEXT NOT NULL, binding TEXT NOT NULL, token TEXT,
        lease INTEGER DEFAULT 0, stage TEXT NOT NULL, state_json TEXT NOT NULL DEFAULT '{}')""")

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()

def safe(path):
    if (not path.is_absolute() or path.resolve()!=path or
            any(p.is_symlink() or getattr(p,"is_junction",lambda:False)() for p in (path,*path.parents))):
        raise ValueError("untrusted path")
    return path

def output(config):
    root=safe(Path(config["root"]))
    if (root.name!=config["title"] or root.parent.name!="StreamXR_Projects" or
            not root.is_dir() or not re.fullmatch(r"[\w -]{1,60}",config['directory'])
            or config['directory'].strip()!=config['directory']):
        raise ValueError("project")
    dest=safe(root/config['directory'])
    return safe(dest/'Уточнение') if config.get('parent') else dest

def base(config):
    if not config.get('base'):return None
    output(config)
    root=safe(Path(config['root']))
    p=safe(Path(config["base"]))
    if (not p.is_relative_to(root) or p.suffix.lower()!=".blend" or p.stat().st_nlink!=1
            or p.stat().st_size>100_000_000 or sha(p)!=config["sha256"]):
        raise ValueError("unverified base")
    return p

def binding(row,raw):
    return hashlib.sha256(json.dumps([row[k] for k in ('id','owner','project','body','title')]+[raw],
                                      ensure_ascii=False).encode()).hexdigest()

def assign(db,core,config):
    from .bot import SECRET
    from . import service
    if "workshop" in config:raise PermissionError("use local workshop enrolment")
    project=config["project"]
    status=core.status(project)
    if (not status['ready'] or not status['actions'] or status['project']!=config['title']
            or (service.snapshot() or {}).get('kind')!='linked'):
        raise ValueError("open the selected project")
    if (not config['required'] or not set(config['required'])<=scene_plan.FAMILIES or
            any(not isinstance(s,str) or not re.fullmatch(r'[\w\s.,()«»+–—-]{3,1100}',s)
                or SECRET.search(s) or brain.local_only(s)
                for s in (config['topic'],config['query'],config.get("base_label") or 'none'))
            or len(config['query'])>175):
        raise ValueError("public brief required")
    root=output(config)
    base(config)
    who=brain.owner(db)
    if not who or not goals.allowed(db,dict(owner=who,project=project)):
        raise PermissionError("submit")
    if getattr(core,"supports_goal_plans",False) is True:
        core.ensure_workspace(project,config["title"],config["root"])
    with dispatch.locked(db):
        install(db)
        who=brain.owner(db)
        if not who or not goals.allowed(db,dict(owner=who,project=project)):
            raise PermissionError("submit")
        if config.get("selected_mcp"):
            if config.get('public_qwen_xhigh'):raise ValueError("ambiguous profile")
            config={**config,'model_profile':brain.snapshot(db)}
        scene_plan.selection(config)
        if config.get("atlas"):
            from . import scene_atlas
            if (config.get("audit") or config.get("base") or not config.get("public_cache")
                    or not config.get("overhead")):raise ValueError("atlas")
            scene_atlas.prior(db,config)
        for r in db.execute("SELECT goal,config FROM roy_scene_jobs"):
            old=json.loads(r[1])
            if output(old)==root:
                if all(config[k]==old.get(k,False if k in ('audit','selected_mcp') else [] if k=='pairs' else None) for k in config):
                    return r[0]
                raise ValueError("output reserved")
        if root.exists():raise FileExistsError(root.name)
        config={**config,'id':uuid.uuid4().hex}
        if config.get("atlas"):
            from . import scene_visual, scene_team
            if scene_visual.enabled(config):
                # New owner orders pin the method at creation. Reopening old orders never opts them in.
                parent=json.loads(db.execute("SELECT config FROM roy_scene_jobs WHERE goal=?",
                                            (config["atlas"],)).fetchone()[0])
                if not parent.get("base") or scene_atlas.label_ok(config.get("base_label","")):
                    config["team_version"]=scene_team.VERSION
        raw=json.dumps(config,ensure_ascii=False,sort_keys=True)
        n=db.execute("INSERT INTO goals(owner,project,title,body,created) VALUES(?,?,?,?,?)",
                     (who,project,config['title'],config['topic'],int(time.time()))).lastrowid
        row=db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        db.execute("INSERT INTO roy_scene_jobs(goal,config,binding,stage) VALUES(?,?,?,'research')",
                   (n,raw,binding(row,raw)))
        goals.log(db,n,'scene.assigned',detail=NAME)
        return n

def main():
    from . import control, core
    p=argparse.ArgumentParser(description="One local owner order. Only the public brief and public findings go to Qwen.")
    for name in ('root','project','directory','query','topic','required'):
        p.add_argument('--'+name,required=True)
    for name in ('base','sha256','base_label'):
        p.add_argument('--'+name,default='')
    p.add_argument('--public-view',action='append',default=[])
    p.add_argument('--audit',action='store_true')
    p.add_argument('--atlas',type=int,default=None)
    p.add_argument('--overhead',action='append',default=[])
    p.add_argument('--public-cache',action='store_true')
    routes=p.add_mutually_exclusive_group(required=True)
    routes.add_argument('--public-qwen-xhigh',action='store_true')
    routes.add_argument('--selected-mcp',action='store_true')
    kw=vars(p.parse_args())
    kw['required']=kw['required'].split(',')
    kw["title"]=Path(kw['root']).name
    from . import scene_audit
    kw['pairs']=scene_audit.images(output(kw).parent,kw.pop('public_view'))
    overhead=kw.pop('overhead')
    if overhead:
        kw['overhead']=scene_audit.images(output(kw).parent,overhead,overhead=True)
    path=control.home()/'roy.sqlite3'
    db=sqlite3.connect(path.as_uri()+'?mode=rw',uri=True,timeout=5)
    db.row_factory=sqlite3.Row
    try:print('goal',assign(db,core.Core(),kw))
    finally:db.close()

def recover(db,core,n,project):
    """Owner retry of a blocked job only. Never undo pause, revocation or /stop."""
    with dispatch.locked(db):
        row=db.execute("SELECT * FROM goals WHERE id=? AND project=?",(n,project)).fetchone()
        job=db.execute("SELECT * FROM roy_scene_jobs WHERE goal=?",(n,)).fetchone()
        if (not row or not job or row['owner']!=brain.owner(db) or not goals.allowed(db,row)
                or row['state']!='blocked' or job['token'] or job['binding']!=binding(row,job['config'])
                or not dispatch.reconcile(db,n,int(time.time()))):
            raise PermissionError("order not resumable")
        state=json.loads(job['state_json'])
        state.pop('attempt',None)
        db.execute("UPDATE roy_scene_jobs SET state_json=? WHERE goal=?",(json.dumps(state,ensure_ascii=False),n))
        db.execute("UPDATE goals SET state='active',note='',due=0,failures=0 WHERE id=?",(n,))
        goals.log(db,n,'scene.retry.owner')


def revise(db,core,parent,project):
    """Continue a completed owner job in a new version, with immutable inputs and new receipts."""
    live=core.status(project)
    with dispatch.locked(db):
        old=db.execute("SELECT * FROM goals WHERE id=? AND project=?",(parent,project)).fetchone()
        job=db.execute("SELECT * FROM roy_scene_jobs WHERE goal=?",(parent,)).fetchone()
        if (not old or not job or not live['ready'] or not live['actions'] or live['project']!=old["title"]
                or old['state']!='done' or old['owner']!=brain.owner(db) or not goals.allowed(db,old)
                or job['stage']!='done' or job['binding']!=binding(old,job['config'])):
            raise PermissionError("order not revisable")
        cfg=json.loads(job['config'])
        if cfg.get('parent') or cfg.get('atlas') or (cfg.get('model_profile') and brain.snapshot(db)!=cfg['model_profile']):
            raise ValueError("profile or revision")
        for r in db.execute("SELECT goal,config FROM roy_scene_jobs"):
            if json.loads(r[1]).get("parent")==parent:return r[0]
        if not output(cfg).is_dir():raise FileNotFoundError()
        cfg.update(id=uuid.uuid4().hex,parent=parent)
        if output(cfg).exists():raise FileExistsError()
        state=json.loads(job['state_json'])
        if cfg.get('audit'):
            state['previous_report']=state.pop('report')
        else:
            state['previous_render']=state.pop('build')['hashes']
        state['attempt']=0
        raw=json.dumps(cfg,ensure_ascii=False,sort_keys=True)
        n=db.execute("INSERT INTO goals(owner,project,title,body,created) VALUES(?,?,?,?,?)",
                (old['owner'],project,old['title'],old['body'],int(time.time()))).lastrowid
        row=db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        db.execute("INSERT INTO roy_scene_jobs(goal,config,binding,stage,state_json) VALUES(?,?,?,'revisit',?)",
                   (n,raw,binding(row,raw),json.dumps(state,ensure_ascii=False)))
        goals.log(db,n,'scene.followup',detail=str(parent))
        return n

if __name__=='__main__':main()
