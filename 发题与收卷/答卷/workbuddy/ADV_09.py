import types
import weakref


class WeakEventBus:
    def __init__(self):
        self._next_token = 1
        # token -> record dict
        self._records = {}
        # topic -> set of tokens
        self._topics = {}
        # (topic, dedup_key) -> token
        self._dedup = {}

    def _dedup_key(self, callback):
        # Bound method: logical identity of (__self__, __func__).
        if isinstance(callback, types.MethodType):
            return ("method", id(callback.__self__), id(callback.__func__))
        return ("obj", id(callback))

    def _make_ref(self, callback, weak):
        if not weak:
            return ("strong", callback)
        # Bound methods must use WeakMethod.
        if isinstance(callback, types.MethodType):
            return ("weakmethod", weakref.WeakMethod(callback))
        # Plain functions / lambda / callable objects: try weakref.ref, else strong.
        try:
            return ("weak", weakref.ref(callback))
        except TypeError:
            return ("strong", callback)

    def _deref(self, ref):
        kind, obj = ref
        if kind == "strong":
            return obj
        val = obj()  # weakref.ref / WeakMethod
        return val

    def _cleanup(self):
        dead = []
        for token, rec in self._records.items():
            if self._deref(rec["ref"]) is None:
                dead.append(token)
        for token in dead:
            self._remove_token(token)

    def _remove_token(self, token):
        rec = self._records.pop(token, None)
        if rec is None:
            return
        self._topics.get(rec["topic"], set()).discard(token)
        if not self._topics.get(rec["topic"]):
            self._topics.pop(rec["topic"], None)
        key = (rec["topic"], rec["dedup"])
        if self._dedup.get(key) == token:
            del self._dedup[key]

    def subscribe(self, topic: str, callback, weak: bool = True) -> int:
        if not isinstance(topic, str) or topic == "":
            raise ValueError("topic must be non-empty string")
        if not callable(callback):
            raise TypeError("callback must be callable")
        self._cleanup()
        key = (topic, self._dedup_key(callback))
        if key in self._dedup:
            return self._dedup[key]
        token = self._next_token
        self._next_token += 1
        self._records[token] = {
            "topic": topic,
            "ref": self._make_ref(callback, weak),
            "dedup": self._dedup_key(callback),
        }
        self._topics.setdefault(topic, set()).add(token)
        self._dedup[key] = token
        return token

    def unsubscribe(self, token: int) -> bool:
        self._cleanup()
        if token not in self._records:
            return False
        self._remove_token(token)
        return True

    def emit(self, topic: str, *args, **kwargs) -> dict:
        self._cleanup()
        tokens = sorted(self._topics.get(topic, set()))
        if not tokens:
            return {"delivered": 0, "failed": []}
        delivered = 0
        failed = []
        for token in tokens:
            # Skip if unsubscribed during this emit.
            rec = self._records.get(token)
            if rec is None:
                continue
            cb = self._deref(rec["ref"])
            if cb is None:
                continue
            try:
                cb(*args, **kwargs)
                delivered += 1
            except Exception:  # noqa: BLE001 - isolate callback failures
                failed.append(token)
        return {"delivered": delivered, "failed": failed}

    def subscriber_count(self, topic: str) -> int:
        self._cleanup()
        return len(self._topics.get(topic, set()))

    def live_topics(self) -> list[str]:
        self._cleanup()
        return sorted(self._topics.keys())


def create_weak_event_bus() -> "WeakEventBus":
    return WeakEventBus()
