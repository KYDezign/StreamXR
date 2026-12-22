"""Measure a real text layer under the same Auto Layout parent at two widths."""
import math
import re

TECHNIQUE = "figma.text.reflow"
SOURCE = "https://help.figma.com/hc/en-us/articles/30938465113751"
TRANSFER = "https://help.figma.com/hc/en-us/articles/30987538800023"
TITLE = "Перенос длинной подписи в карточке"
EXERCISE = "Собрать карточку Auto Layout с длинной подписью. Проверить в Figma один и тот же текст при ширине 320 и 1024 px."
CRITERION = "Подпись занимает доступную ширину, целиком помещается в карточке и становится ниже после расширения. Полный текст и идентификаторы слоёв сохраняются."
FINDING = {"operation":"reflow-text-in-card","condition":"fill-width-and-auto-height","outcome":"same-label-wraps-without-clipping-at-two-widths"}
CRITERIA = [
    {"id":"text_identity","description":"Оба чтения сделаны у одной карточки и её текстового слоя, содержимое совпадает с планом."},
    {"id":"text_bounds","description":"В обоих размерах измеренная подпись полностью помещается с заданными отступами. Обрезка текста выключена."},
    {"id":"text_reflow","description":"Figma вернула меньшую высоту той же подписи после расширения карточки как минимум на одну строку."},
    {"id":"explanation","description":"Ученик объясняет Fill по ширине и Auto height по высоте текстового слоя. Называет измеренные ширину и высоту подписи в обоих состояниях. Объяснение соответствует направлению изменений и сохранности текста."},
]
PROMPT = """Ты локальный ученик. Для проверки адаптивной карточки придумай собственную осмысленную длинную
подпись на русском языке для ситуации из материала. Если есть предыдущее упражнение, придумай другой
сценарий и другой текст. Напиши один абзац из 90–360 символов без переносов, не менее 12 слов и не более
28 символов в слове. Рамки 320 и 1024 px, один общий целочисленный отступ от 12 до 32 px на свой выбор.
Выдай JSON с полями kind=text_reflow, width=320, secondWidth=1024, padding, characters. /no_think"""
SCHEMA = {"type":"object","additionalProperties":False,"required":["kind","width","secondWidth","padding","characters"],"properties":{
    "kind":{"type":"string","enum":["text_reflow"]},"width":{"type":"integer","enum":[320]},
    "secondWidth":{"type":"integer","enum":[1024]},"padding":{"type":"integer","minimum":12,"maximum":32},
    "characters":{"type":"string","minLength":90,"maxLength":360}}}


def check_spec(spec):
    if not isinstance(spec,dict) or set(spec)!=set(SCHEMA["required"]) or spec["kind"]!="text_reflow":
        raise ValueError("Требуется спецификация текстовой карточки")
    words=spec["characters"].split() if isinstance(spec["characters"],str) else []
    if not (type(spec["width"]) is int and spec["width"]==320 and type(spec["secondWidth"]) is int and spec["secondWidth"]==1024
            and type(spec["padding"]) is int and 12<=spec["padding"]<=32):
        raise ValueError("Проверьте ширины 320 и 1024 и внутренний отступ 12–32 px")
    if not words or not 90<=len(spec["characters"])<=360 or len(words)<12 or max(map(len,words))>28 or (
            spec["characters"].strip()!=spec["characters"] or re.search(r"[\r\n\t]",spec["characters"])):
        raise ValueError("Подпись должна содержать один длинный абзац из 12 или более слов")
    return spec


def passage(published):
    if not published:
        return None
    for block in published.blocks:
        if block["tag"] not in {"p","li"} or published.article and not block["article"]:
            continue
        for sentence in re.split(r"(?<=[.!?])\s+",block["plain"]):
            text=" ".join(sentence.split())
            if not 24<=len(text)<=360 or re.search(r"\b(?:not|never|cannot|unsupported|avoid|don\x27t)\b",text,re.I):
                continue
            if (re.search(r"auto height.+height will grow and shrink",text,re.I)
                    or re.search(r"(?:change|set).+auto height.+bottom edge",text,re.I)
                    or re.search(r"select.+text layers?.+width resizing.+fill container",text,re.I)):
                return text
    return None


def positive(value):
    return type(value) in (int,float) and math.isfinite(value) and value>0


def metrics(spec, frame, stage):
    padding=spec["padding"]
    width=spec["width"] if stage=="initial" else spec["secondWidth"]
    expected={"kind":"text_reflow","stage":stage,"layoutMode":"VERTICAL","primaryAxisSizingMode":"AUTO",
              "width":width,"padding":[padding]*4,"children":1,"type":"TEXT","characters":spec["characters"],
              "textAutoResize":"HEIGHT","horizontalSizing":"FILL","textTruncation":"DISABLED",
              "visible":True,"missingFont":False,"lineHeight":24,"x":padding,"y":padding,"textWidth":width-2*padding,
              "fitsHeight":True,"measurableLines":True}
    measured={k:frame[k] for k in ("kind","stage","layoutMode","primaryAxisSizingMode","width","padding") if k in frame}
    children=frame.get("children")
    if not isinstance(children,list):
        return expected,measured
    measured["children"]=len(children)
    if len(children)!=1 or not isinstance(children[0],dict):
        return expected,measured
    child=children[0]
    measured.update({k:child[k] for k in ("type","characters","textAutoResize","horizontalSizing","textTruncation",
                                          "visible","missingFont","lineHeight","x","y") if k in child})
    if "width" in child:
        measured["textWidth"]=child["width"]
    if all(positive(v) for v in (child.get("height"),frame.get("height"),child.get("lineHeight"))):
        measured["fitsHeight"]=abs(frame["height"]-(2*padding+child["height"]))<=0.1
        measured["measurableLines"]=child["height"]>=child["lineHeight"]*(1.8 if stage=="initial" else .8)
    return expected,measured


def measured_state(frame, planned_text):
    """Summarize a verified editor read without mixing the parent and child bounds."""
    label, = frame["children"]
    return {
        "stage": frame["stage"],
        "card": {key: frame[key] for key in ("node_id", "width", "height", "padding")},
        "caption": {key: label[key] for key in ("id", "width", "height", "lineHeight", "horizontalSizing",
                                                "textAutoResize", "textTruncation")},
        "captionMatchesPlan": label["characters"] == planned_text,
    }


def compare_heights(narrow,wide):
    def height(frame):
        children=frame.get("children")
        if isinstance(children,list) and len(children)==1 and isinstance(children[0],dict):
            return children[0].get("height")
    before,after=height(narrow),height(wide)
    return positive(before) and positive(after) and before-after>=24-.1
