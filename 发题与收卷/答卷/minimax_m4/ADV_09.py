import inspect
import weakref


class WeakEventBus:
    def __init__(self):
        self._subs = {}
        self._by_topic = {}
        self._counter = 0

    @staticmethod
    def _check_topic(topic):
        if not isinstance(topic, str) or topic == "":
            raise ValueError("topic 必须是非空字符串")

    def _drop(self, token):
        e = self._subs.pop(token, None)
        if e is None:
            return
        d = self._by_topic.get(e["topic"])
        if d is not None:
            if d.get(e["key"]) == token:
                del d[e["key"]]
            if not d:
                self._by_topic.pop(e["topic"], None)

    def _purge(self):
        dead = [tok for tok, e in self._subs.items()
                if e["ref"] is not None and e["ref"]() is None]
        for tok in dead:
            self._drop(tok)

    def subscribe(self, topic: str, callback, weak: bool = True) -> int:
        self._check_topic(topic)
        if not callable(callback):
            raise TypeError("callback 必须可调用")

        self._purge()

        is_method = inspect.ismethod(callback) and hasattr(callback, "__self__") \
            and hasattr(callback, "__func__")
        if is_method:
            key = ("m", id(callback.__self__), id(callback.__func__))
        else:
            key = ("o", id(callback))

        d = self._by_topic.setdefault(topic, {})
        if key in d:
            return d[key]

        self._counter += 1
        token = self._counter

        ref = None
        strong = None
        if weak:
            try:
                if is_method:
                    ref = weakref.WeakMethod(callback)
                else:
                    ref = weakref.ref(callback)
            except TypeError:
                strong = callback
        else:
            strong = callback

        self._subs[token] = {"token": token, "topic": topic,
                             "ref": ref, "strong": strong, "key": key}
        d[key] = token
        return token

    def unsubscribe(self, token: int) -> bool:
        if token in self._subs:
            self._drop(token)
            return True
        return False

    def emit(self, topic: str, *args, **kwargs) -> dict:
        self._check_topic(topic)
        self._purge()

        entries = [e for e in self._subs.values() if e["topic"] == topic]
        entries.sort(key=lambda e: e["token"])

        delivered = 0
        failed = []

        for e in entries:
            token = e["token"]
            if token not in self._subs:
                continue
            if e["ref"] is not None:
                cb = e["ref"]()
                if cb is None:
                    continue
            else:
                cb = e["strong"]
            try:
                cb(*args, **kwargs)
                delivered += 1
            except Exception:
                failed.append(token)

        return {"delivered": delivered, "failed": failed}

    def subscriber_count(self, topic: str) -> int:
        self._check_topic(topic)
        self._purge()
        return sum(1 for e in self._subs.values() if e["topic"] == topic)

    def live_topics(self) -> list[str]:
        self._purge()
        return sorted({e["topic"] for e in self._subs.values()})


def create_weak_event_bus() -> "WeakEventBus":
    return WeakEventBus()
