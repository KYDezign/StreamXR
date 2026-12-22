"""Route catalog material by what the publisher actually teaches, before allocating model time."""
import re
from urllib.parse import quote

from . import figma_course_grid as grid
from . import figma_course_reflow as reflow
from . import figma_course_variables as variables
from . import figma_course_sources as author
from .figma_course_memory import known_practice

CAPACITY = 32
PADDING = "figma.auto-layout.padding"
FIRST = "https://help.figma.com/hc/en-us/articles/360040451373"
SEEDS = {FIRST: PADDING, grid.SOURCE: grid.TECHNIQUE, variables.SOURCE: variables.TECHNIQUE}

# A single source passage must connect the operation, its operands and the outcome.
# A graph about layout grids or a list mentioning variables cannot qualify.
MATCHES = {
    PADDING: (r"\bauto[- ]layout\b", r"\bpadding\b", r"\b(edges?|sides?|boundar(?:y|ies)|border|insets?)\b",
              r"\b(child(?:ren)?|contents?|objects?|layers?|items?)\b"),
    grid.TECHNIQUE: (r"\bgrid(?:[- ]auto[- ]layout|[- ]flow)\b|\bauto[- ]layout grid\b",
                     r"\bcolumns?\b", r"\b(spans?|spanning|fractional|flexible|resize[ds]?|resizing)\b"),
    variables.TECHNIQUE: (r"\b(color|colour|fill)s?\b", r"\bvariables?\b",
                          r"\b(bind|apply|assign|link|bound|assigning|applying|linked|applied|using)\b",
                          r"\b(layers?|objects?|elements?|fills?|components?|shapes?)\b",
                          r"\b(change[sd]?|updat(?:e[sd]?|ing)|reflect(?:s|ed)?)\b"),
}
REJECT = re.compile(r"\b(not|never|cannot|without|unsupported|except|don't|doesn't|can't)\b", re.I)
ACTION = re.compile(r"\b(use[sd]?|set(?:s|ting)?|control[s]?|measure[sd]?|define[sd]?|adjust[s]?|add[s]?|creates?|appl(?:y|ied)|bind|span[s]?|resize[sd]?|distribute[s]?|allow[s]?|update[s]?)\b", re.I)
LESSONS = {
    reflow.TECHNIQUE: (reflow.TITLE, reflow.EXERCISE),
    PADDING: ("Отступы Auto Layout", "Собрать контейнер и проверить расстояния от границ и между слоями."),
    grid.TECHNIQUE: ("Адаптивная сетка Auto Layout", "Проверить ширину колонок и размещение плитки на двух размерах контейнера."),
    variables.TECHNIQUE: ("Общая цветовая переменная", "Привязать одну переменную к двум слоям, изменить цвет и проверить обе привязки."),
}


def schema(db):
    db.execute("""create table if not exists practice_target_sources(
        source text primary key, title text not null, excerpt text not null, locator text not null,
        technique text not null, equivalent_source text)""")
    db.execute("""create index if not exists practice_source_excerpt on practice_target_sources(technique,excerpt)""")


def next_source(db, backlog, community, design):
    # At capacity, keep traversing the public catalog once. Deferred sources are revisited only
    # when room for a new model note opens. Already acquired data and source IDs stay intact.
    return db.execute("""select url,kind from sources where state='queued' or (state='deferred' and ?<?)
        order by case when url=? then 0 when url=? then 1 when url=? then 2 when kind='index' then 3
        when state='deferred' then 4 when kind='community' then 5 else 6 end,rowid limit 1""",
        (backlog,CAPACITY,FIRST,community,design)).fetchone()


def match_passage(db, body, published, title):
    if published is None:
        blocks=[{"text":body,"plain":body}]
    else:
        blocks=[b for b in published.blocks if b["tag"] in {"p","li"} and (b["article"] or not published.article)]
        if not blocks and getattr(published,"description",None)==body:
            blocks=[{"text":body,"plain":body}]
    priors={source:row[0] for source in SEEDS
            if (row:=db.execute("select evidence from notes where source=?",(source,)).fetchone())}
    for block in blocks:
        # Link text such as "See the example" supplies no independent source evidence.
        for sentence in re.split(r"(?<=[.!?])\s+",block["plain"]):
            excerpt=" ".join(sentence.split())
            if not 24<=len(excerpt)<=360 or REJECT.search(excerpt) or excerpt not in body:
                continue
            for source,technique in SEEDS.items():
                prior=priors.get(source)
                if not prior:
                    continue
                affirmative=ACTION.search(excerpt) and all(re.search(pattern,excerpt,re.I) for pattern in MATCHES[technique])
                # Old local stores know one previously verified literal. Require its operation terms as well.
                exact=(technique==PADDING and prior==excerpt and "padding" in excerpt.casefold()
                       and "auto layout" in excerpt.casefold() and known_practice(db,technique))
                # Some instructions refer to native Grid by its full name in the page title.
                # The passage itself must instruct spanning cells and explicitly link it to parent resizing.
                native_span=(technique==grid.TECHNIQUE and re.search(r"grid auto[- ]layout",title,re.I)
                    and all(re.search(word,excerpt,re.I) for word in
                            (r"\bspan\b",r"\bcells?\b",r"\bgrid\b",r"\bparent\b",r"\bresiz(?:e|ed|ing)\b")))
                if affirmative or exact or native_span:
                    return source,technique,excerpt
    return None


def route_source(db, url, body, published=None, title=""):
    if url in SEEDS:
        return None
    quote_text=reflow.passage(published)
    # Body joins inline HTML runs with a space; source blocks retain the author's punctuation.
    if quote_text and re.sub(r"\s+([:;,.!?])",r"\1",quote_text) in re.sub(r"\s+([:;,.!?])",r"\1",body):
        matched=(url,reflow.TECHNIQUE,quote_text)
    else:
        matched=match_passage(db,body,published,title)
    if not matched:
        return None
    reference,technique,excerpt=matched
    schema(db)
    locator=url+"#:~:text="+quote(" ".join(excerpt.split()[:10]),safe="")
    prior=db.execute("select evidence from notes where source=?",(url,)).fetchone()
    # The same long article may already have a separate learner note on a different operation.
    # A fragment resolves to this exact passage without granting credit to the unrelated note.
    existing=db.execute("select technique from practice_targets where source=?",(url,)).fetchone()
    target=locator if (prior and prior[0]!=excerpt or existing and existing[0]!=technique) else url
    if published is not None:
        author.store(db,target,author.assignment(url,excerpt,published))
    equivalent=db.execute("""select source from practice_target_sources where technique=? and excerpt=?
        and equivalent_source is null and source<>? order by rowid limit 1""",(technique,excerpt,target)).fetchone()
    equivalent_url=equivalent[0] if equivalent else None
    db.execute("""insert or ignore into practice_target_sources values(?,?,?,?,?,?)""",
               (target,title[:240],excerpt,locator,technique,equivalent_url))
    if not equivalent_url:
        db.execute("""insert or ignore into practice_targets(source,reference_source,technique) values(?,?,?)""",
                   (target,reference,technique))
    return technique


def source_note(db, note, url, technique):
    schema(db)
    proof=db.execute("select title,excerpt,locator from practice_target_sources where source=?",(url,)).fetchone()
    result={**dict(note),"source":url}
    if proof:
        result.update(title=proof[0],evidence=proof[1],locator=proof[2],skill=LESSONS[technique][0],exercise=LESSONS[technique][1])
    if technique==reflow.TECHNIQUE:
        result.update(skill=reflow.TITLE,exercise=reflow.EXERCISE,criterion=reflow.CRITERION)
    if technique==variables.TECHNIQUE:
        original=note["exercise"]; criterion=note["criterion"]
        result.update(originalExercise=original,originalCriterion=criterion,
            exercise=LESSONS[technique][1],
            criterion="Одна переменная типа COLOR привязана к заливкам двух или более исходных слоёв. При изменении цвета ID связей сохраняются, и оба чтения подтверждают значения.",
            assessmentScope="shared_color_to_fill",
            scopeCorrection="Практическая проверка относится к COLOR → Fill. Другие типы переменных и свойства требуют отдельной проверки.")
    return result
