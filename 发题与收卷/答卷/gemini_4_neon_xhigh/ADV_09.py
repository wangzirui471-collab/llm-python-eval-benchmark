import inspect
import weakref


class WeakEventBus:
    def __init__(self) -> None:
        self._next_token = 1
        # topic -> {token: (ref_obj, is_weak, dedup_key)}
        self._topics: dict[str, dict[int, tuple]] = {}
        self._token_topic: dict[int, str] = {}

    def _cleanup_topic(self, topic: str) -> None:
        subs = self._topics.get(topic)
        if not subs:
            return
        dead = []
        for tok, (ref_obj, is_weak, _) in subs.items():
            if is_weak and ref_obj() is None:
                dead.append(tok)
        for tok in dead:
            subs.pop(tok, None)
            self._token_topic.pop(tok, None)
        if not subs:
            self._topics.pop(topic, None)

    def _dedup_key(self, callback):
        if inspect.ismethod(callback):
            return ("METHOD", id(callback.__self__), callback.__func__)
        return ("OBJ", id(callback))

    def subscribe(self, topic: str, callback, weak: bool = True) -> int:
        if not isinstance(topic, str) or not topic:
            raise ValueError("topic must be a non-empty string")
        if not callable(callback):
            raise TypeError("callback must be callable")

        self._cleanup_topic(topic)
        dkey = self._dedup_key(callback)
        subs = self._topics.get(topic)
        if subs:
            for tok, (ref_obj, is_weak, existing_key) in subs.items():
                if existing_key == dkey:
                    cb = ref_obj() if is_weak else ref_obj
                    if cb is not None:
                        return tok

        if weak:
            if inspect.ismethod(callback):
                ref_obj = weakref.WeakMethod(callback)
                is_weak = True
            else:
                try:
                    ref_obj = weakref.ref(callback)
                    is_weak = True
                except TypeError:
                    ref_obj = callback
                    is_weak = False
        else:
            ref_obj = callback
            is_weak = False

        tok = self._next_token
        self._next_token += 1
        self._topics.setdefault(topic, {})[tok] = (ref_obj, is_weak, dkey)
        self._token_topic[tok] = topic
        return tok

    def unsubscribe(self, token: int) -> bool:
        topic = self._token_topic.pop(token, None)
        if topic is None:
            return False
        subs = self._topics.get(topic)
        if subs:
            subs.pop(token, None)
            if not subs:
                self._topics.pop(topic, None)
        return True

    def emit(self, topic: str, *args, **kwargs) -> dict:
        self._cleanup_topic(topic)
        subs = self._topics.get(topic)
        if not subs:
            return {"delivered": 0, "failed": []}
        snapshot = sorted(subs.items(), key=lambda x: x[0])
        delivered = 0
        failed: list[int] = []
        for tok, (ref_obj, is_weak, _) in snapshot:
            if tok not in self._token_topic:
                continue
            cb = ref_obj() if is_weak else ref_obj
            if cb is None:
                self.unsubscribe(tok)
                continue
            try:
                cb(*args, **kwargs)
                delivered += 1
            except Exception:
                failed.append(tok)
        return {"delivered": delivered, "failed": failed}

    def subscriber_count(self, topic: str) -> int:
        self._cleanup_topic(topic)
        return len(self._topics.get(topic, ()))

    def live_topics(self) -> list[str]:
        for t in list(self._topics.keys()):
            self._cleanup_topic(t)
        return sorted(self._topics.keys())


def create_weak_event_bus() -> WeakEventBus:
    return WeakEventBus()
