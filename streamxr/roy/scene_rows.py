"""Small, unambiguous work orders for module generation. Every dimension comes from MCP."""
from . import scene_plan as plan, scene_recipe as recipe

VERSION="rows-m-v2"
REPAIR={
    "note":"В note одно короткое обоснование до 160 знаков.",
    "sheet_codes":"В sheet_codes только числа из заголовков CODE, разделённые пробелом.",
    "rows":"В rows передай одну строку текста с переносами строк, без JSON внутри.",
    "kind":"Формы только из словаря kind.",
    "material":"Материалы только из словаря material.",
    "dimension":"Укажи десятичные размеры в метрах через точку.",
    "yaw":"Задай yaw целым числом из допустимых углов.",
    "no_call":"Верни ответ вызовом structured_output. Простой текст без вызова не принимается.",
    "fields":"Заполни все обязательные поля, каждое один раз. Не добавляй других полей.",
    "length":"Сократи каждое текстовое поле вдвое. Не сокращай коды листов.",
    "tool_output":"Используй structured_output, соблюдая тип и длину каждого поля.",
    "format":"Передай значения в structured_output без обёрток и Markdown.",
    "count":"Проверь минимальное и максимальное число элементов.",
}


def parse(rows, zone, cap):
    # Only spelling/layout variants. Never clamp sizes, fill missing values or drop invalid rows.
    text=rows.strip()
    if "\n" not in text:
        text=text.replace("\\n","\n").replace(";","\n")
    lines=[x.split() for x in text.splitlines() if x.strip()]
    if not 2<=len(lines)<=cap:
        raise ValueError(f"строка модуля: от 2 до {cap} позиций, все с новой строки")
    program=[]
    for i,parts in enumerate(lines,1):
        if parts[0]==zone["id"]:parts=parts[1:]
        if len(parts) not in (9,13):
            raise ValueError(f"строка {i}: ожидается 9 полей или ещё 4 для повторов")
        for field,value,options in zip(("kind","material"),parts,(plan.KINDS,plan.PALETTE)):
            if value not in options:
                raise ValueError(f"строка {i}: {field} только из словаря")
        program.append(" ".join([zone["id"],*parts]))
    program="\n".join(program)
    items=recipe.compile_module(program,zone)
    if len(items)>cap:raise ValueError(f"строка модуля: не более {cap} деталей с повторами")
    return program


def generate(context,images,cap,attempt):
    target=min(cap,(16,12,9,7)[min(3,attempt)])
    task=(
        "Разработай один модуль target. В rows одна текстовая строка с переводами строк между деталями. "
        "БЕЗ заголовков, маркеров и идентификатора. Для каждой позиции 9 полей через пробел: "
        "kind material x y z w d h yaw. Пример синтаксиса: box steel 0 2 0 3 2 0.4 0. "
        "kind только " + " ".join(plan.KINDS)+". material только "+" ".join(plan.PALETTE)+". "
        "Все величины в МЕТРАХ, десятичная точка. x y центр, z низ, w d h размеры от 0.1. "
        "yaw целый 0 90 180 270. Пиши каждую деталь отдельно. Без DEF USE и массивов. Не дублируй completed. "
        "Габариты с повторами и поворотами внутри X ±94, Y ±56, Z 0..140. "
        "Цилиндры w=d, трубы d=h, w вдоль оси до поворота. cooler — только круглая градирня w=d, "
        "прямоугольные аппараты собирай другими формами. Определи по референсам тип и количество. "
        "Проверь стыки, опору, силуэт и prior_review своей зоны. При изменении модуля сверяй "
        "все смежные детали в completed, не повторяй выявленные пересечения. "
        f"От 2 до {target} строк. В note одна краткая оговорка до 160 знаков. "
        "Изображения старой версии и site top не являются оригиналом.")
    # Keep visual receipts separate from the model's free-text findings.
    if attempt:
        task+=" При повторе только одиночные элементы, строго 9 полей, без nx ny dx dy."
    out=plan.request(task,{**context,"max_count":target},dict(rows=3600,note=540),6400,images=images)
    return dict(program=parse(out["rows"],context["object"],cap),note=out["note"])


def _key(data,binding,epoch):
    from .scene_team import digest
    z=data["catalog"][data["cursor"]]
    return digest([VERSION,binding,epoch,z,data["team"]["profile"],data.get("revision",{}).get("issue"),
                   [(r["id"],r["sha256"]) for r in data["finished"] if r["id"]==z["id"]]])


def retain(data,ident,binding,epoch):
    """Checkpoint private inputs, not an accepted model. Keep the queue bounded."""
    from .scene_team import digest
    pool=data["team"].setdefault("partial",{})
    part=data["part"]
    if part["studio"]["object"]!=ident:return
    if not part["studio"].get("modules") and not part["studio"].get("sheets"):return
    pool[ident]=dict(scope=_key(data,binding,epoch),part=part,sha=digest(part))
    while len(pool)>8:pool.pop(next(iter(pool)))


def resume(data,binding,epoch):
    from .scene_team import digest
    team=data["team"]
    ident=data["catalog"][data["cursor"]]["id"]
    saved=team.get("partial",{}).pop(ident,None)
    if not saved or _key(data,binding,epoch)!=saved["scope"]:return False
    part=saved["part"]
    if (digest(part)!=saved["sha"] or part["studio"]["object"]!=ident or
            part["studio"]["profile"]!=team["profile"]):raise ValueError("invalid module checkpoint")
    data["part"]=part
    return True
