"""Модель сочиняет ответ в рамках темы. Политика и инструменты остаются в коде."""
import re
import unicodedata

from . import planning, brain, research


_PRESENCE = re.compile(
    r"(?:(?:ну|а|эй|алло|привет)[ ,]+)?(?:ты\s+)?(?:тут|здесь|на месте|на связи|онлайн|"
    r"меня (?:слышишь|видишь)|(?:слышишь|видишь) меня|слышно меня|в чате|не спишь|жив|работаешь)"
    r"|алло|как слышно", re.I)


def check_in(text):
    return bool(_PRESENCE.fullmatch(" ".join(text.split()).strip(" ?!.,…")))


def _last(context):
    for h in reversed(context):
        if not isinstance(h,dict):
            return h[1]
        if h["author"]=="roy":
            return h["text"]
    return ""


def _words(text):
    clean=unicodedata.normalize("NFKC", text).casefold().replace("ё","е")
    return re.findall(r"\w+",clean)


def echoed(question, answer):
    """Форматирование, имя и вводная фраза не превращают копию в ответ."""
    if not isinstance(answer,str) or not isinstance(question,str):
        return False
    source=_words(question)
    result=_words(answer)
    if not source or not result:
        return False
    if result[0] in ("рой","roy") and source[0]!=result[0]:
        result=result[1:]
    if result==source:
        return True
    if len(source)<4:
        return False
    # Ищем длинную цитату без содержательного ответа.
    for i in range(min(5,len(result))):
        if result[i:i+len(source)]==source and len(result)-len(source)<=max(2,len(source)//10):
            return True
    return False


# Групповая беседа не может получать данные из редактора или проекта.
_FETCH = re.compile(
    r"\b(?:соберу|загружу|скачаю|заберу|запрошу|выгружу|достану|открою|прочитаю)"
    r"\s+(?:\w+\s+){0,3}(?:логи|журналы?|файлы?|проект|репозиторий)\b"
    r"(?!\s+(?:из сообщения|из чата|которые вы))", re.I)

_SELF = re.compile(r"\b(?:стрим\w*|streamxr|самообнов\w*|обнов(?:иться|ишься|люсь|ляешься)|себя|роя|сво[юе] верси\w*)\b")
_INSTALL = re.compile(r"\b(?:самообнов\w*|обнов\w*|переустанов\w*|установ(?:и\w*|к[ауи]|щик\w*)|"
                      r"апдейт\w*|нов\w+ верси\w*|пересоб\w*)\b")
_PERMISSION = re.compile(r"\b(?:права|полномочи\w*|разрешени\w*|доступ(?:а|ом|у)?)\b")
_FOLLOW = re.compile(r"\b(?:соглас\w*|подтвер\w*|разреш\w*|даю добро|одобр\w*|дальше|продолж\w*|тогда|"
                     r"точно|да|сделаешь|выполнишь|сможешь|попрошу|скажу|поручу|установи\w*|обнови\w*)\b")
# Короткое уточнение без нового предмета. Наличие «да» в вопросе про
# другой объект не даёт оснований продолжать предыдущую тему.
_REFERENCE_WORD = re.compile(
    r"(?:а|и|но|ну|в|на|для|ли|то|я|мы|ты|мне|меня|тебе|сам|все|это|так|вот|уже|"
    r"его|ее|их|самостоятельно|сейчас|сразу|затем|после|этого|если|что|как|тогда|будет|"
    r"хорошо|ладно|да|нет|точно|допустим|предположим|просто|еще|дальше|добро|даю|дам|"
    r"надо|нужно|теперь|можно|можешь|сможешь|готов|соглас\w*|разреш\w*|подтвер\w*|"
    r"одобр\w*|продолж\w*|скаж\w*|напиш\w*|попрош\w*|поруч\w*|команд[ау]|разработ\w*|"
    r"сдела\w*|выполн\w*|собер\w*|установ\w*|обнов\w*|запуст\w*)")
_SIDE_EFFECT = re.compile(
    r"\b(?:начну (?:подготовку|работу|разработку|установку|обновление|сборку|исполнение|выполнять)|"
    r"приступлю|запущу|перезапущу|переустановлю|установлю|обновлюсь|"
    r"выдам (?:права|доступ)|назначу права|получу доступ|поменяю права|приступаю|запускаю|устанавливаю|"
    r"смогу (?:сам\w* )?(?:установить|запустить|обновиться)|"
    r"(?:уже )?(?:установил|запустил|обновился|выдал доступ|принял поручение))\b")
_BOUNDARY = re.compile(r"\b(?:не (?:могу|умею|буду|смогу|вправе|запуска\w*|обнов\w*|устанавл\w*|"
                       r"да[ею]т|выда\w*|меня\w*|подтвержда\w*|является|хватает)|нельзя|невозмож\w*|"
                       r"нет (?:прав|доступа|возможности)|недоступ\w*|недостаточно)\b")


def _action_subject(text):
    if _INSTALL.search(text) and _SELF.search(text):
        return "update"
    if _PERMISSION.search(text) and (_SELF.search(text) or re.search(r"\b(?:тебе|ты|тебя|выда\w*)\b",text)):
        return "access"
    return ""


def _linked_question(text):
    return (len(text)<=180 and _FOLLOW.search(text) and
            all(_REFERENCE_WORD.fullmatch(word) for word in text.split()))


def _action_topic(packet, group):
    """По цепочке уточнений передаётся только тема исходного вопроса, никогда полномочия."""
    question=" ".join(_words(packet["question"]))
    direct=_action_subject(question)
    if direct:
        return direct
    if not _linked_question(question):
        return ""
    if packet.get("reply_to"):
        return _action_subject(" ".join(_words(packet["reply_to"])))
    if group:
        return ""
    # История уже ограничена текущим собеседником и чатом. Текст ответа Роя
    # может содержать ошибочное обещание, проверяем только вопросы человека.
    for pair in reversed(packet.get("context",[])[-3:]):
        if not isinstance(pair,(list,tuple)) or len(pair)!=2 or not isinstance(pair[0],str):
            break
        prior=" ".join(_words(pair[0]))
        subject=_action_subject(prior)
        if subject:
            return subject
        if not _linked_question(prior):
            break
    return ""


def _unverified_action(answer, topic):
    words=" ".join(_words(answer))
    for action in _SIDE_EFFECT.finditer(words):
        if not words[:action.start()].endswith("не "):
            return True
    if topic:
        if re.search(r"\b(?:могу|смогу|готов) (?:просто |только )?(?:нужн\w*|требуется|достаточно) "
                     r"(?:\w+ ){0,2}(?:подтверждени\w*|согласи\w*|разрешени\w*)\b",words):
            return True
        if re.search(r"\b(?:могу|способен|готов|смогу) (?:\w+ ){0,3}(?:обновить(?:ся)?|установить|"
                     r"выдать|запустить|выполнить)\b",re.sub(r"\bне (?:могу|способен|готов|смогу)\b","",words)):
            return True
        if not _BOUNDARY.search(words):
            return True
        if topic=="update" and not _INSTALL.search(words):
            return True
    return False


def issue(packet, answer, *, group):
    if not isinstance(answer,str) or not answer.strip():return "пустой ответ"
    if echoed(packet["question"],answer):return "повтор вопроса"
    last=_last(packet["context"])
    if len(_words(last))>=7 and echoed(last,answer):return "повтор прошлого ответа"
    # Ветка беседы завершает запрос одним ответом. За ним нет скрытой второй отправки.
    if re.match(r"(?i)^(?:(?:хорошо|конечно|секунду|понял|да)[\s,!.—]+)?"
                r"(?:(?:сейчас|сразу|сперва|для начала|давай(?:те)?)\s+)?"
                r"(?:проверю|поищу|посмотрю|уточню|узнаю|найду|пришлю|отпишусь|вернусь|разберусь)\b",answer.strip()):
        return "вместо ответа обещано будущее действие, которого не будет"
    if group and _FETCH.search(answer):return "обещание доступа к закрытым файлам"
    if re.search(r"(?im)^\W*(?:суть|следующий шаг)\s*:",answer):return "шаблон вместо беседы"
    return ""


from . import prompts
_PRODUCT=re.compile(r"(?i)\b(?:стрим\w*|streamxr|арсенал\w*|навык\w*|стандарт\w*|справочник\w*|isa|rami|онтологи\w*|умеешь|способности|возможности|функции|можешь\s+(?:ли\s+)?(?:ты\s+)?(?:искать|найти|читать|прочитать|распознать|работать|увидеть|слушать|открыть)|что\s+ты\s+можешь|доступн\w*|инструмент\w*)\b")


def generate(model, packet, row, subjects, still_allowed, *, learning=None):
    from . import self_knowledge
    group=row["chat"]<0
    topic=_action_topic(packet,group)
    prompt=prompts.use("conversation")
    if group and packet.get("author"):
        prompt += (prompts.get("conversation_prompt_1"))
    if check_in(row["body"]):
        # Для проверки связи численные итоги прошлой темы нерелевантны.
        # Не стираем историю, только сокращаем один запрос к модели.
        packet={"context":[],"question":packet["question"]}
        subjects=["general"]
        prompt=prompts.use("conversation_prompt_2")
    if topic or _PRODUCT.search(row["body"]) or re.search(
            r"(?i)\b(?:модел\w*|агент\w*|команд[ауые]|подключени\w*|редактор\w*|mcp|мсп|ollama)\b",row["body"]):
        prompt+=prompts.get("conversation_prompt_3")+self_knowledge.context()
        prompt+="\n"+self_knowledge.telegram(group,model,remote=brain.remote())
    if topic:
        prompt+=(prompts.get("conversation_prompt_4")+self_knowledge.action_facts(topic))
    if "reviewer" in subjects:
        prompt+=prompts.get("conversation_prompt_5")
    if packet.get("reply_to"):
        prompt+=(prompts.get("conversation_prompt_6"))
    # A date range can look like a phone number. Only this local check may use
    # the range. Pinned reference URLs never contain user text or history.
    dispute=re.sub(r'\b1\d{3}\s*[-–—]\s*1\d{3}\b','период',row['body'])
    if (group and not row["peer"] and not row["quote_kind"] and research.public(dispute)
            and not brain.remote() and not research._direct(row["body"])):
        corrected=research.chronology.recheck(model,packet,still_allowed)
        if corrected:
            return {"subject":"general","answer":corrected[0]},corrected[1]
    if research.scope(row):
        request=research.route(model,packet)
        if request:
            answer,link=research.enrich(model,packet,*request,still_allowed,learning=learning)
            return {"subject":"general","answer":answer},link
    if row["auto_token"] and not check_in(row["body"]):
        prompt+=prompts.get("conversation_prompt_7")
    # В контракте последней идёт текущая реплика, после истории.
    packet["question"]=packet.pop("question")
    shape=planning._object({"subject":planning._enum(subjects),"answer":planning._string(1400 if group else 2900,0)})
    for attempt in range(2):
        result=planning._dialog(model,prompt,packet,shape,600 if group or len(packet['question'])<500 else 1600)
        action=result.get("subject","general")
        if action not in subjects:raise ValueError("Недоступный инструмент")
        if action in ("standards","reviewer"):return result,""
        problem=issue(packet,result.get("answer"),group=group)
        reply=result.get("answer")
        kind=topic or (_action_subject(" ".join(_words(reply))) if isinstance(reply,str) and
                       re.search(r"(?i)\b(?:могу|смогу|готов|способен)\b",reply) else "")
        if isinstance(reply,str) and _unverified_action(reply,kind):
            if attempt or brain.remote():
                return {"subject":"general","answer":self_knowledge.action_facts(kind)},""
            problem="в беседе нельзя обещать действия или приписывать себе неподтверждённые возможности"
        if not problem:return result,""
        if brain.remote() or attempt:
            return {"subject":"general","answer":f"Ответ модели отклонён ({problem})."},""
        prompt+="\nПересмотри ответ. Причина отклонения — "+problem+". Дай конкретный ответ своими словами."
