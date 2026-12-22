"""Checkpointed owner-only scene lane inside the Roy goal worker."""
import json
import os
import time
import uuid
from . import dispatch, goals, responsibility, scene_order as order, scene_plan as plan

TITLES={"research":"Исследую открытые источники","inventory":"Составляю перечень и отмечаю допущения",
        "model":"Проектирую участки","build":"Строю сцену и проверяю повторным открытием",
        "review":"Проверяю ракурсы и полноту","publish":"Проверяю комплект в папке проекта"}

TITLES["supplement"]="Перепроверяю пробелы по новым запросам"
TITLES.update(survey="Измеряю сохранённую сцену",compare="Сопоставляю изображения через MCP",report="Сверяю источники и измерения",archive="Проверяю опись")

TITLES.update(revisit="Перечитываю публикации",layout="Уточняю компоновку и общие связи")

from . import scene_atlas as atlas, scene_visual as visual
TITLES.update({s:v[0] for s,v in atlas.STAGES.items()})
# The registry is authoritative even for stages with a legacy "roy" label.
ROLES = {name: responsibility.stage(name)["profile"] for name in TITLES}

# Only an inference can be replayed after a connection loss. Neither a
# transport problem nor an unavailable server is feedback about the design.
_TRANSIENT = frozenset({
    "connection", "availability", "dns", "reset", "refused", "unreachable", "connect_timeout",
    "headers_timeout", "body_timeout", "socket", "aborted", "post_tls", "post_connect",
    "pre_connect", "pre_socket", "session_only", "post_only", "stream_interrupted",
})
_CONFIG_ERROR = frozenset({
    "forbidden", "bad_request", "tls_chain", "tls_host", "tls_date", "tls_handshake",
    "url", "invalid_option", "process_denied",
})


class Cancelled(Exception):pass

def entry(db,n):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='roy_scene_jobs'").fetchone():
        return None
    return db.execute("SELECT * FROM roy_scene_jobs WHERE goal=?",(n,)).fetchone()


def _late_feedback(db,n,binding,epoch,data):
    """Cheap in-transaction check. Never rescan artifacts or call a model here."""
    from . import scene_acceptance
    records={(r["id"],r.get("folder"),r["sha256"]):r for r in data["finished"]}
    for part,folder,digest,issue in db.execute("""SELECT part,folder,digest,issue FROM roy_scene_feedback
              WHERE goal=? AND binding=? AND epoch=?""",(n,binding,epoch)):
        rec=records.get((part,folder,digest))
        if (rec and (not data.get("team") or rec.get("method")==data["team"]["version"])
                and rec.get("visual_method")==visual.VERSION and issue in scene_acceptance.REASONS
                and issue not in rec.get("feedback",())):
            return True
    return False


def _discard_assembly(data):
    for key in ("assembly","assembly_plan","assembly_inputs","rescan"):
        data.pop(key,None)
    for version in data.get("versions",[]):
        version["superseded"]=True


def advance(worker,row,job):
    cfg=json.loads(job['config'])
    profile=cfg.get('model_profile')
    if profile and order.brain.snapshot(worker.db)!=profile:
        worker.defer(row['id'],"Изменился профиль модели. Поручение не передано другому провайдеру.",True)
        return
    try:model=plan.selection(cfg)
    except (ValueError,TypeError,KeyError):
        worker.defer(row['id'],"Не подтверждён выбор модели для сцены.",True)
        return
    return _advance(worker,row,job,model)

def _advance(worker,row,job,model):
    from . import scene_research
    from .executor import _agent
    db,n=worker.db,row['id']
    cfg=json.loads(job['config'])
    ident=order.binding(row,job['config'])
    stage=job['stage']
    workshop_mode=bool(cfg.get('workshop'))
    epoch=dispatch.epoch(db,n)
    token=uuid.uuid4().hex
    data=json.loads(job['state_json'])
    def permitted(claim=True):
        current=worker.current(n)
        rec=entry(db,n)
        return bool(current and rec and rec['stage']==stage and rec['binding']==ident
                    and (not cfg.get("model_profile") or order.brain.snapshot(db)==cfg['model_profile'])
                    and order.binding(current,rec['config'])==ident and dispatch.epoch(db,n)==epoch
                    and (not claim or (rec["token"]==token and rec['lease']>=worker.clock()))
                    and not worker.stop.is_set())
    def check():
        if not permitted():raise Cancelled()
    now=int(worker.clock())
    if ident!=job["binding"] or stage not in TITLES:
        worker.defer(n,"Поручение изменилось. Нужна сверка с владельцем.",True)
        return
    with dispatch.locked(db):
        if not permitted(False):return
        latest=entry(db,n)
        if latest["state_json"]!=job["state_json"]:
            return  # the owner returned a part after this worker read the job
        if latest['lease']>now:
            db.execute("UPDATE goals SET due=? WHERE id=?",(now+5,n))
            return
        note=TITLES[stage]
        if stage=='clip_lookup':
            note+=f" · видеозаписей в очереди сверки {len(data.get('clips',[]))}"
        elif stage in atlas.STAGES and data.get('cursor',0)<len(data.get("catalog",[])):
            note+=f" · {data['cursor']+1}/{len(data['catalog'])} · {atlas.current(data)['label']}"
        if stage=="fabricate" and workshop_mode:
            draft=data["workshop"]["draft"]
            note+=f" · {draft['next']} · {len(draft['jobs'])} модулей"
        elif stage=="fabricate":
            slot=data["part"]["studio"]["next"]
            note+=f" · {atlas.team.SLOTS[slot]}"
        if stage=='model':
            note+=f" · {len(data.get('items',{}))} из {len(data['zones'])}"
        db.execute("UPDATE roy_scene_jobs SET token=?,lease=? WHERE goal=?",(token,now+900,n))
        db.execute("UPDATE goals SET note=? WHERE id=?",(note,n))
        goals.log(db,n,'scene.'+stage+'.start',job=token,detail=ROLES[stage]+" "+json.dumps(model))
    context=plan._active.set((model,check))
    guidance=plan._stage_guide.set(responsibility.stage_guide(stage))
    attempt=data.get("attempt",0)
    following=stage
    prepared=None
    publish_index=None
    visual_atlas=visual.enabled(cfg)
    try:
        _agent(ROLES[stage])
        if visual_atlas and data.get("team"):
            from . import scene_rows
            data["team"]["codec"]=scene_rows.VERSION
        check()
        if workshop_mode:
            from . import workshop
            following=workshop.advance(stage,cfg,data,token,permitted,check,db,goal=n,binding=ident)
        elif stage in atlas.STAGES:
            following=None
            if stage=="gather" and visual_atlas and not data.get("team"):
                from . import scene_team_upgrade
                try:
                    upgraded=scene_team_upgrade.activate_if_requested(db,n,ident,epoch,cfg,data,check)
                except (ValueError,RuntimeError) as error:
                    raise PermissionError("team checkpoint") from error
                if upgraded:
                    following="gather"
                    publish_index=data
            if not following and stage in ("gather","reconcile","joint","refresh","assemble","rescan") and cfg.get("atlas"):
                from . import scene_acceptance
                candidates={r["id"] for r in data["finished"] if not r.get("rejected")}
                if scene_acceptance.apply(db,n,ident,epoch,cfg,data):
                    check()
                    atlas.team.skills.feedback(data)
                    returned=any(r.get("rejected") and r["id"] in candidates for r in data["finished"])
                    if returned or data.get("rework"):
                        _discard_assembly(data)
                    atlas.index(cfg,data)
                else:
                    returned=False
                if stage in ("joint","assemble","rescan") and (returned or data.get("rework")):
                    # A late return invalidates the previously proposed joint scene.
                    _discard_assembly(data)
                    following=atlas.redraw(data)
            if not following and stage=="rescan" and visual_atlas:
                from . import scene_assembly
                if any(not r.get("rejected") for r in data["finished"]):
                    prepared=scene_assembly.prepare_rescan(cfg,data,check,db)
                else:
                    following="end"
            elif not following:
                following=atlas.advance(stage,cfg,data,token,permitted,check,db)
                if stage=="gather" and following=="formulate" and data.get("team"):
                    from . import scene_rows
                    if scene_rows.resume(data,ident,epoch):
                        following="fabricate"
        elif stage=='revisit':
            refs=order.safe(order.Path(cfg['root'])/'Референсы')
            fresh_urls=[s['url'] for s in data['sources'] if s['kind']=='reference']
            terms=data['search']['terms']
            found=scene_research.collect(terms[0],permitted,refs,terms=terms,fresh_urls=fresh_urls)
            data['more']=found
            for src in data['sources']:
                hit=next((x for x in found if x['url']==src['url'] and x['kind']=='page'),None)
                if hit:src.update(hit,id=src['id'])
            if cfg.get('audit'):
                from . import scene_audit
                scene_audit.survey(cfg,data,token,check)
                following='report'
            else:following='layout'
        elif stage=='layout':
            from . import scene_layout
            data['layout']=scene_layout.arrange(cfg,data)
            following='build'
        elif stage=='review' and 'extra' not in data and not any(s['kind']=='page' for s in data["sources"]):
            following="supplement"
        elif stage=='supplement':
            proposal=plan.search_plan(cfg['topic'],cfg['query'],[s['title'] for s in data["sources"]])
            check()
            terms=plan.approved_terms(proposal['queries'],cfg['query'],cfg['topic'])
            fresh=scene_research.collect(terms[0],permitted,terms=terms)
            data["extra"]=dict(terms=terms,why=proposal["why"],fresh=fresh)
            following="review"
        elif stage=='research':
            refs=order.safe(order.output(cfg).parent/"Референсы")
            refs=refs if cfg.get('public_cache') and refs.is_dir() else None
            proposal=plan.search_plan(cfg['topic'],cfg['query'],data.get('gaps'))
            check()
            terms=plan.approved_terms(proposal['queries'],cfg['query'],cfg['topic'])
            data['search']={"terms":terms,"why":proposal["why"]}
            results=scene_research.collect(terms[0],permitted,refs,terms=terms)
            if not results:raise ValueError("sources")
            data['sources']=results
            following='overhead' if cfg.get('atlas') else 'survey' if cfg.get('audit') else 'inventory'
        elif stage in ('survey','compare','report','archive'):
            from . import scene_audit
            if stage=='survey':following=scene_audit.survey(cfg,data,token,check)
            elif stage=='compare':following=scene_audit.compare(cfg,data,check)
            elif stage=='report':following=scene_audit.report(cfg,data,check)
            else:following='done'
        elif stage=='inventory':
            answer=plan.inventory(cfg['topic'],data['sources'],cfg['required'],cfg['base_label'],
                                  'Проверь формат зон и полноту семейств.' if attempt else '')
            data['zones']=plan.parse_zones(answer,data['sources'],cfg['required'])
            data['analysis']=answer['analysis']
            data['items']={}
            following='model'
        elif stage=='model':
            batch=1 if attempt>=2 else 2 if attempt or data.get('correction') else plan.BATCH
            zones=[z for z in data['zones'] if z['id'] not in data['items']][:batch]
            correction=data.get("correction","")
            answer=plan.design(zones,correction)
            items=plan.expand(answer['lines'],zones)
            data["items"].update(items)
            data.pop("correction",None)
            if len(data['items'])==len(data['zones']):following='build'
        else:
            from . import scene_run
            if stage=='build':
                data["build"]=scene_run.build(cfg,data,token,check)
                following='review'
            elif stage=='review':
                following=scene_run.review(cfg,data,check)
            else:
                scene_run.verify(cfg,data)
                following='done'
        if stage=="teach" and not workshop_mode:publish_index=data
        data['attempt']=0
        with dispatch.locked(db):
            check()
            if workshop_mode and following=="workshop_done":
                total=len(data["workshop"]["accepted"])
                note=f"Учебная проверка завершена · {total} объектов. Точное совпадение не подтверждено."
                db.execute("UPDATE goals SET state='done',note=?,failures=0 WHERE id=?",(note,n))
                db.execute("UPDATE roy_scene_jobs SET state_json=?,stage='done',token=NULL,lease=0 WHERE goal=?",
                           (json.dumps(data,ensure_ascii=False),n))
                goals.log(db,n,'scene.store.ok',job=token,detail=following)
                return
            if workshop_mode and following in ("pilot_review","workshop_review"):
                msg=f"На проверке · {data['cursor']+1}/{len(data['catalog'])} · {atlas.current(data)['label']}. "
                msg+=data["workshop"]["reports"][-1]["problem"]
                db.execute("UPDATE goals SET state='paused',note=?,failures=0 WHERE id=?",(msg,n))
                db.execute("UPDATE roy_scene_jobs SET state_json=?,token=NULL,lease=0 WHERE goal=?",
                           (json.dumps(data,ensure_ascii=False),n))
                goals.log(db,n,'scene.'+stage+'.ok',job=token,detail=following)
                return
            if stage=="store" and data.get("team"):
                from . import scene_acceptance
                previous=json.loads(job["state_json"])
                if scene_acceptance.follow_up(db,n,ident,epoch,previous,data):
                    atlas.team.skills.feedback(data)
                    publish_index=data
                    _discard_assembly(data)
                    if following in ("joint","end","reconcile"):following=atlas.redraw(data)
            if visual_atlas and (prepared is not None or following=="end"):
                if _late_feedback(db,n,ident,epoch,data):
                    # Process new feedback at the next checkpoint, outside this lock.
                    # The temporary render remains private and cannot become a version.
                    _discard_assembly(data)
                    following="joint"
                    goals.log(db,n,"scene.feedback.pending",job=token)
                elif data.get("rework"):
                    _discard_assembly(data)
                    following=atlas.redraw(data)
                elif prepared is not None:
                    following=scene_assembly.commit_rescan(data,prepared)
                publish_index=data
            if following=="end" and cfg.get('atlas'):
                following="refresh"
                returned=sum(1 for r in data["finished"] if r.get("rejected"))
                included=len(data["finished"])-returned
                text=(f"Обход завершён. К обзору допущено {included} из {len(data['catalog'])} моделей. Возвращено {returned}. "
                      "Сходство с оригиналами не подтверждено. Пробелы перечислены в реестре.")
                # A completed pass is not an attestation of the site's completeness.
                db.execute("UPDATE goals SET state='blocked',note=? WHERE id=?",(text,n))
                worker.notify(n,text)
            elif following=="done":
                out=order.output(cfg)
                if stage=='archive':
                    scene_audit.archive(cfg,data)
                    text=f"Сверка сохранена · {out.name}. Источников {len(data['sources'])}, пар изображений {len(data.get('comparisons',[]))}."
                else:
                    scene_run.publish(cfg,data)
                    text=(f"Сцена сохранена · {out.name}. Участков {len(data['zones'])}. "
                          "Состав файла проверен. Компоновка условная, сходство с оригиналом не подтверждено.")
                db.execute("UPDATE goals SET state='done',note=? WHERE id=?",(text,n))
                worker.notify(n,text)
            else:
                db.execute("UPDATE goals SET due=0,failures=0,note=? WHERE id=?",(TITLES[following],n))
            # Only hold a short lease for the post-commit index. Ordinary
            # checkpoints must be resumable immediately after a process exit.
            index_owner=token if publish_index is not None else None
            db.execute("UPDATE roy_scene_jobs SET state_json=?,stage=?,token=?,lease=? WHERE goal=?",
                       (json.dumps(data,ensure_ascii=False),following,index_owner,
                        int(worker.clock())+30 if index_owner else 0,n))
            goals.log(db,n,'scene.'+stage+'.ok',job=token,detail=following)
    except Exception as exc:
        with dispatch.locked(db):
            if permitted():
                retry=(stage in visual.STAGES or stage in atlas.team.STAGES or stage in ('research','inventory','model','review','compare','report','layout','supplement','overhead','discover','reconcile','draft','assess','timeline','joint','rescan','names')) and attempt<2
                snapshot=json.loads(job['state_json'])
                snapshot["attempt"]=attempt+1
                reconnect=0
                import traceback
                last=traceback.extract_tb(exc.__traceback__)[-1]
                issue=type(exc).__name__+" "+last.name[:25]+" "+str(last.lineno)
                if isinstance(exc,plan.brain_mcp.CallError):
                    issue='MCP '+exc.phase
                    # Retrying a pure inference cannot repeat a write to the scene.
                    retry=exc.phase in ('provider','timeout','receipt','schema','image_receipt','rate','length') and attempt<3
                    if exc.phase=="provider" and exc.hint:
                        issue+=" · "+exc.hint.replace("_"," ")
                    if workshop_mode and exc.phase=="provider" and exc.hint in _CONFIG_ERROR:
                        retry=False
                    if workshop_mode and exc.phase=="provider" and exc.hint in _TRANSIENT:
                        # Recovery is for read-only inference only. Never replay a Blender write.
                        retry=attempt<2
                        reconnect=(120,600)[attempt] if retry else 0
                    if exc.phase=="rate":
                        issue="MCP rate · ограничение частоты, сохраню очередь"
                    if exc.phase=="quota":
                        issue="MCP quota · лимит выбранной подписки исчерпан"
                    if exc.phase=="auth":
                        issue="MCP auth · требуется вход в выбранную подписку"
                    if exc.phase=="length" or (not workshop_mode and exc.phase in ("timeout","provider","receipt","schema") and stage in ('draft','briefing','fabricate')):
                        snapshot["correction"]=(("Выбери главные детали по отдельности. " if stage=="fabricate" else
                                                 "Сократи описание и используй групповые повторы в пределах формата. ") +
                                                "Начни с основных объёмов и силуэта. Верни короткий корректный результат "
                                                "с сохранением ключевых деталей, кодов листов и ссылок на источники.")
                    if exc.phase=="schema" and exc.hint:
                        from .scene_rows import REPAIR
                        issue+=" · "+exc.hint
                        snapshot["correction"]=REPAIR.get(exc.hint,
                            "Исправь поле "+exc.hint+". Соблюдай формат и ограничение длины.")
                    if exc.phase=="image_receipt":
                        snapshot["correction"]="Заново прочти CODE каждого текущего листа слева вверху, только цифры через пробел."
                if str(exc) in ('sources','queries','coverage','zone'):issue+=' '+str(exc)
                if stage in ('model','draft','fabricate') and isinstance(exc,ValueError) and not isinstance(exc,plan.brain_mcp.CallError):
                    correction=str(exc)
                    if correction.startswith(('строка','формат строки','габариты','выход за','слишком мало')):
                        issue=correction[:120]
                    snapshot['correction']=issue+(" · проверь ограничения во всех строках, сохрани характерные детали."
                        if stage in ('draft','fabricate') else " · короче, 6 строк на зону, держи отступы от краёв.")
                if workshop_mode and type(exc) is ValueError and stage=="briefing":
                    snapshot['correction']=str(exc)[:180]
                goals.log(db,n,'scene.'+stage+'.error',job=token,detail=issue)
                db.execute("UPDATE roy_scene_jobs SET state_json=? WHERE goal=?",
                           (json.dumps(snapshot,ensure_ascii=False),n))
                if (not workshop_mode and cfg.get('atlas') and not retry and stage in ('gather','draft','briefing','fabricate','integrate','lesson','angles','assess','formulate','references','footage','match','expand_views')
                        and isinstance(exc,(ValueError,RuntimeError,TimeoutError))
                        and (not isinstance(exc,plan.brain_mcp.CallError)
                             or exc.phase in ('provider','timeout','schema','receipt','image_receipt','length'))):
                    failure=dict(id=atlas.current(snapshot)["id"],stage=stage,issue=issue)
                    if snapshot.get('revision'):snapshot.setdefault('unresolved',[]).append(failure)
                    else:snapshot["held"].append(failure)
                    if (stage=="fabricate" and snapshot.get("team") and snapshot.get("part",{}).get("studio")
                            and isinstance(exc,ValueError)):
                        from . import scene_rows
                        scene_rows.retain(snapshot,failure["id"],ident,epoch)
                    snapshot.pop("part",None)
                    snapshot.pop("correction",None)
                    snapshot["attempt"]=0
                    following=atlas.next_part(snapshot)
                    if following=="end" and visual_atlas and _late_feedback(db,n,ident,epoch,snapshot):
                        _discard_assembly(snapshot)
                        following="joint"
                    publish_index=snapshot
                    db.execute("UPDATE roy_scene_jobs SET stage=?,state_json=?,lease=? WHERE goal=?",
                               ("refresh" if following=="end" else following,json.dumps(snapshot,ensure_ascii=False),
                                int(worker.clock())+30,n))
                    if following!="end":
                        db.execute("UPDATE goals SET due=0,failures=0,note=? WHERE id=?",(TITLES[following],n))
                        return
                note=TITLES[stage]+" · "+issue
                if reconnect:
                    note=(f"Нет ответа от {model['model']}. Сохранил этап. "
                          f"Повтор через {reconnect//60} мин на той же модели.")
                elif retry:note+=". Повторю с учётом замечания."
                else:note+=". Шаг не подтверждён, требуется проверка."
                db.execute("UPDATE goals SET state=?,note=?,due=? WHERE id=?",
                           ('active' if retry else 'blocked',note,int(worker.clock())+
                             (reconnect if reconnect else min(600,60*3**attempt) if issue.startswith("MCP rate") else
                              min(180,10*3**attempt) if issue.startswith('MCP ') else 3),n))
                if not retry and not workshop_mode:worker.notify(n,note)
    finally:
        try:
            if publish_index is not None:
                saved=entry(db,n)
                if (saved and saved["token"]==token and saved["binding"]==ident
                        and dispatch.epoch(db,n)==epoch and not worker.stop.is_set()
                        and saved["state_json"]==json.dumps(publish_index,ensure_ascii=False)):
                    atlas.index(cfg,publish_index)
        finally:
            plan._stage_guide.reset(guidance)
            plan._active.reset(context)
            with dispatch.locked(db):
                db.execute("UPDATE roy_scene_jobs SET token=NULL,lease=0 WHERE goal=? AND token=?",(n,token))
