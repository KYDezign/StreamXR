"""Keep a published exercise distinct from a locally designed practice and its grade."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sqlite3
import subprocess
from urllib.parse import quote


SCHEMA = """create table if not exists source_assignments (
 source text primary key,status text not null,title text not null,steps_json text not null,
 locator text not null,checked_at text not null,detail text not null)"""
HEADING = re.compile(r"^(?:exercise|challenge|your turn|try (?:it|this)(?: yourself| out)?|practice (?:exercise|activity|task)|hands[- ]on (?:exercise|challenge|activity)|упражнение|практическое задание|попробуйте сами)(?:$|[\s:!.—–-])",re.I)
ACTION = re.compile(r"^(?:\d+[.)]\s*)?(?:create|add|apply|build|select|click|open|place|set|resize|connect|change|make|duplicate|switch|draw|move|drag|insert|update|compare|measure|choose|соберите|создайте|добавьте|выберите|измените|проверьте)\b",re.I)
TOPICS = ("auto layout","padding","prototype","conditional","variable","component","variant","grid","constraints",
          "typography","interaction","transition","accessibility","boolean","alias","library","vector","mask","baseline")
VOID = {"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}
OMIT = {"nav","footer","header","aside","script","style","noscript","svg","button"}


class PublishedBlocks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack=[]
        self.blocks=[]
        self.open=[]
        self.article=False

    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="br":
            for b in self.open:b["parts"].append(" ")
        if tag in VOID:return
        self.stack.append(tag)
        if tag=="article":self.article=True
        if tag not in {"h1","h2","h3","h4","h5","h6","li","p"} or not any(t in self.stack for t in ("article","main")) or any(t in self.stack for t in OMIT):
            return
        # A paragraph inside a list item belongs to that step.
        if tag=="p" and "li" in self.stack:return
        self.open.append({"tag":tag,"depth":len(self.stack),"id":attrs.get("id") or "",
                          "parts":[],"plain":[],"article":"article" in self.stack,"ordered":"ol" in self.stack})

    def handle_endtag(self,tag):
        if tag not in self.stack:return
        level=len(self.stack)-self.stack[::-1].index(tag)
        for b in self.open[:]:
            if b["depth"]>=level:
                self.open.remove(b)
                text=" ".join("".join(b["parts"]).split())
                if text:self.blocks.append({**{k:b[k] for k in ("tag","id","article","ordered")},
                    "text":text,"plain":" ".join("".join(b["plain"]).split())})
        del self.stack[level-1:]

    def handle_data(self,data):
        if any(t in self.stack for t in OMIT):return
        for b in self.open:
            b["parts"].append(data)
            if "a" not in self.stack:b["plain"].append(data)


def link_to(source,block):
    if block.get("id"):return source+"#"+quote(block["id"],safe="-_:.")
    return source+"#:~:text="+quote(" ".join(block["text"].split()[:10]),safe="")


def assignment(source, evidence, parser):
    is_community="/community/file/" in source
    rows=[block for block in parser.blocks if block["article"] or not parser.article]
    status="file_not_inspected" if is_community else "not_listed"
    info={"status":status,"title":"","steps":[],"locator":source,
          "detail":"Проверена публичная карточка. Задания на страницах самого файла Figma не проверены." if is_community else
                   "В просмотренной статье не найден отдельный блок авторского задания по теме этой учебной записи."}
    evidence=" ".join((evidence or "").casefold().split())
    for idx,heading in enumerate(rows):
        if not heading["tag"].startswith("h") or not HEADING.search(heading["text"]):continue
        level=int(heading["tag"][1]); group=[]
        for block in rows[idx+1:]:
            if block["tag"].startswith("h") and int(block["tag"][1])<=level:break
            group.append(block)
        # Relevant numbered steps or directly addressed instructions within an explicit exercise.
        steps=[b for b in group if b["tag"] in {"li","p"} and len(b["plain"].split())>=3 and
               (ACTION.search(b["text"]) or b["tag"]=="li" and b["ordered"])]
        if not steps:continue
        body=" ".join([heading["text"],*(b["text"] for b in group)]).casefold()
        # Generic page-wide terminology is insufficient to attribute a particular exercise.
        topical_match=(len(evidence)>=24 and evidence in body) or any(
            re.search(r"\b"+re.escape(term)+r"s?\b",evidence,re.I) and term in heading["text"].casefold() for term in TOPICS)
        if not topical_match:continue
        cap=25; excerpts=[]
        for step in steps:
            words=step["text"].split()
            if not cap:break
            prefix=words[:cap];cap-=len(prefix)
            excerpts.append({"text":" ".join(prefix),"locator":link_to(source,step),"excerpted":len(prefix)<len(words)})
        return {"status":"found","title":heading["text"][:180],"steps":excerpts,"locator":link_to(source,heading),
                "detail":f"В исходном блоке найдено шагов: {len(steps)}. Приведены точные короткие выдержки; полный текст доступен по ссылке."}
    return info


def store(db, source, found):
    db.execute(SCHEMA)
    old=db.execute("select status from source_assignments where source=?",(source,)).fetchone()
    if old and old[0]=="found" and found["status"]=="unavailable":return
    checked=datetime.now(timezone.utc).isoformat(timespec="seconds")
    db.execute("""insert into source_assignments values(?,?,?,?,?,?,?) on conflict(source) do update set
        status=excluded.status,title=excluded.title,steps_json=excluded.steps_json,locator=excluded.locator,
        checked_at=excluded.checked_at,detail=excluded.detail""",(source,found["status"],found["title"],
        json.dumps(found["steps"],ensure_ascii=False),found["locator"],checked,found["detail"]))


def lookup(db,source):
    db.execute(SCHEMA)
    r=db.execute("select status,title,steps_json,locator,checked_at,detail from source_assignments where source=?",(source,)).fetchone()
    if r:return {"status":r[0],"title":r[1],"steps":json.loads(r[2]),"locator":r[3],"checkedAt":r[4],"detail":r[5]}
    return {"status":"unchecked","title":"","steps":[],"locator":source,"checkedAt":None,"detail":"Авторское задание ещё не проверялось."}


def backfill(db):
    from .figma_community_course import read_source
    db.execute(SCHEMA)
    missing=db.execute("""select n.source,n.evidence from notes n left join source_assignments a on a.source=n.source
                          where a.source is null or (a.status='unavailable' and julianday('now')-julianday(a.checked_at)>=1) order by n.rowid""").fetchall()
    if not missing:return
    def inspect(item):
        source,evidence=item
        try:
            page,_=read_source(source)
            return source,assignment(source,evidence,page.published)
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
            return source,{"status":"unavailable","title":"","steps":[],"locator":source,
                           "detail":"Публичный источник не удалось проверить: "+str(exc)[:190]}
    # SQLite stays on its own thread; two independent public reads do not hold write transactions.
    with ThreadPoolExecutor(max_workers=2) as pool:
        for source,found in pool.map(inspect,missing):
            with db:store(db,source,found)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--profile",required=True,type=Path)
    args=cli.parse_args()
    catalog=args.profile/"stream-core"/"learning"/"figma-community"/"catalog.sqlite3"
    if not catalog.is_file():raise SystemExit("Каталог не найден")
    with sqlite3.connect(catalog,timeout=12) as database:
        backfill(database)
        print(dict(database.execute("select status,count(*) from source_assignments group by status")))
