"""Фильтр чувствительных данных: работает до записи в журнал опыта.

Лучше лишний раз скрыть, чем сохранить секрет: журнал станет обучающими данными.
Фильтр не меняет то, что уходит облачной модели, он чистит только копию для хранения.
"""
import re

_FLAGS = re.IGNORECASE


def _luhn_ok(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


def _card(m):
    digits = re.sub(r"\D", "", m.group(0))
    if 13 <= len(digits) <= 19 and _luhn_ok(digits):
        return "[карта скрыта]"
    return m.group(0)


def _long_token(m):
    s = m.group(0)
    has_digit = any(c.isdigit() for c in s)
    has_alpha = any(c.isalpha() for c in s)
    pure_hex = re.fullmatch(r"[0-9a-fA-F]+", s) is not None
    if has_digit and has_alpha and not pure_hex:
        return "[токен скрыт]"
    return s


# (шаблон, замена). Замена: строка или функция. Порядок важен: частные случаи раньше общих.
_RULES = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
     "[закрытый ключ скрыт]"),
    (re.compile(r"\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{12,}", _FLAGS), r"\1 [скрыто]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), "[токен скрыт]"),
    (re.compile(r"\b(?:sk|pk|ghp|gho|ghu|ghs|github_pat|xox[abp]|AKIA)[-_A-Za-z0-9]{16,}"),
     "[ключ скрыт]"),
    (re.compile(
        r"(\b[\w.-]*(?:api[_-]?key|secret|token|passw(?:or)?d|pwd|пароль|токен|секрет)\"?\s*[:=]\s*)"
        r"(?!\[)(\"[^\"\n]{3,}\"|'[^'\n]{3,}'|[^\s,;&\"'}]{3,})", _FLAGS),
     r"\1[скрыто]"),
    (re.compile(r"[A-Za-z0-9+/_-]{40,}={0,2}"), _long_token),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"(?<![\d-])\d(?:[ -]?\d){12,18}(?![\d-])"), _card),
    (re.compile(r"(?<![\w])(?:\+7|8)[\s(-]*\d{3}[\s)-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}(?!\d)"), "[телефон]"),
    (re.compile(r"(\b[A-Za-z]:\\Users\\)[^\\/\s\"'<>|]+", _FLAGS), r"\1<user>"),
]


def redact(text):
    """Возвращает (очищенный текст, число реально сделанных замен)."""
    if not text:
        return text or "", 0
    count = 0
    for pattern, repl in _RULES:
        def sub(m, repl=repl):
            nonlocal count
            out = repl(m) if callable(repl) else m.expand(repl)
            if out != m.group(0):
                count += 1
            return out
        text = pattern.sub(sub, text)
    return text, count


def clean(text) -> str:
    return redact(text)[0]
