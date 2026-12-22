from .gigachat import GigaChatProvider

_CLASSES = {GigaChatProvider.id: GigaChatProvider}
_CACHE = {}


def available():
    return [{"id": c.id, "title": c.title} for c in _CLASSES.values()]


def get(provider_id):
    if provider_id not in _CLASSES:
        raise KeyError(provider_id)
    if provider_id not in _CACHE:
        _CACHE[provider_id] = _CLASSES[provider_id]()
    return _CACHE[provider_id]
