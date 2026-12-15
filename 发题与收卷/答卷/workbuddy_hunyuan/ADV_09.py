import weakref
from types import MethodType


class WeakEventBus:
    def __init__(self):
        self._next = 1
        self._subs: dict[str, dict[int, dict]] = {}

    @staticmethod
    def _check_topic(topic):
        if not isinstance(topic, str) or not topic:
            raise ValueError("topic must be a non-empty string")

    def _deref(self, sub):
        if sub["strong"]:
            return sub["ref"]
        r = sub["ref"]()
        return r

    def _cleanup(self):
        for topic in list(self._subs):
            bucket = self._subs[topic]
            for token in list(bucket):
                if self._deref(bucket[token]) is None:
                    del bucket[token]
            if not bucket:
                del self._subs[topic]

    def _key(self, callback):
        if isinstance(callback, MethodType):
            return (id(callback.__self__), id(callback.__func__))
        return id(callback)

    def subscribe(self, topic: str, callback, weak: bool = True) -> int:
        self._check_topic(topic)
        if not callable(callback):
            raise TypeError("callback must be callable")
        self._cleanup()
        key = self._key(callback)
        bucket = self._subs.setdefault(topic, {})
        for token, sub in bucket.items():
            if sub["key"] == key:
                return token
        token = self._next
        self._next += 1
        strong = False
        ref = callback
        if weak:
            if isinstance(callback, MethodType):
                ref = weakref.WeakMethod(callback)
            else:
                try:
                    ref = weakref.ref(callback)
                except TypeError:
                    ref = callback
                    strong = True
        else:
            strong = True
        bucket[token] = {"ref": ref, "strong": strong, "key": key}
        return token

    def unsubscribe(self, token: int) -> bool:
        for topic, bucket in self._subs.items():
            if token in bucket:
                del bucket[token]
                if not bucket:
                    del self._subs[topic]
                return True
        return False

    def emit(self, topic: str, *args, **kwargs) -> dict:
        self._check_topic(topic)
        self._cleanup()
        bucket = self._subs.get(topic, {})
        snapshot = []
        for token in sorted(bucket):
            cb = self._deref(bucket[token])
            if cb is not None:
                snapshot.append((token, cb))
        delivered = 0
        failed = []
        for token, cb in snapshot:
            if token not in self._subs.get(topic, {}):
                continue
            delivered += 1
            try:
                cb(*args, **kwargs)
            except Exception:
                failed.append(token)
        return {"delivered": delivered, "failed": failed}

    def subscriber_count(self, topic: str) -> int:
        self._cleanup()
        return len(self._subs.get(topic, {}))

    def live_topics(self) -> list[str]:
        self._cleanup()
        return sorted(self._subs)


def create_weak_event_bus() -> "WeakEventBus":
    return WeakEventBus()
