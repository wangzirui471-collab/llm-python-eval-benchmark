import inspect
import weakref


def create_weak_event_bus():
    class WeakEventBus:
        def __init__(self):
            self._next_token = 1
            self._records = {}
            self._by_topic = {}
            self._dedup = {}

        @staticmethod
        def _dedup_key(callback):
            if inspect.ismethod(callback) and getattr(callback, "__self__", None) is not None:
                return ("method", id(callback.__self__), id(callback.__func__))
            return ("object", id(callback))

        def _cleanup(self):
            expired = [
                token
                for token, record in self._records.items()
                if record["weak"] and record["ref"]() is None
            ]
            for token in expired:
                self._remove(token)

        def _remove(self, token):
            record = self._records.pop(token, None)
            if record is None:
                return
            topic = record["topic"]
            bucket = self._by_topic.get(topic)
            if bucket is not None:
                bucket.pop(token, None)
                if not bucket:
                    self._by_topic.pop(topic, None)
            dedup = self._dedup.get(topic)
            if dedup is not None and dedup.get(record["key"]) == token:
                dedup.pop(record["key"], None)
                if not dedup:
                    self._dedup.pop(topic, None)

        def subscribe(self, topic, callback, weak=True):
            if not isinstance(topic, str) or topic == "":
                raise ValueError("topic must be a non-empty string")
            if not callable(callback):
                raise TypeError("callback must be callable")
            self._cleanup()
            key = self._dedup_key(callback)
            dedup = self._dedup.setdefault(topic, {})
            existing = dedup.get(key)
            if existing is not None:
                return existing
            token = self._next_token
            self._next_token += 1
            record = {
                "token": token,
                "topic": topic,
                "key": key,
                "weak": bool(weak),
                "ref": None,
                "strong": None,
            }
            if weak:
                if inspect.ismethod(callback) and getattr(callback, "__self__", None) is not None:
                    record["ref"] = weakref.WeakMethod(callback)
                else:
                    try:
                        record["ref"] = weakref.ref(callback)
                    except TypeError:
                        record["weak"] = False
                        record["strong"] = callback
            else:
                record["strong"] = callback
            self._records[token] = record
            self._by_topic.setdefault(topic, {})[token] = record
            dedup[key] = token
            return token

        def unsubscribe(self, token):
            if token not in self._records:
                return False
            self._remove(token)
            return True

        def emit(self, topic, *args, **kwargs):
            self._cleanup()
            if not isinstance(topic, str):
                return {"delivered": 0, "failed": []}
            bucket = self._by_topic.get(topic)
            if not bucket:
                return {"delivered": 0, "failed": []}
            snapshot = sorted(bucket)
            delivered = 0
            failed = []
            for token in snapshot:
                record = self._records.get(token)
                if record is None:
                    continue
                callback = (
                    record["strong"]
                    if not record["weak"]
                    else record["ref"]()
                )
                if callback is None:
                    continue
                try:
                    callback(*args, **kwargs)
                    delivered += 1
                except Exception:
                    failed.append(token)
            return {"delivered": delivered, "failed": failed}

        def subscriber_count(self, topic):
            self._cleanup()
            bucket = self._by_topic.get(topic)
            return len(bucket) if bucket else 0

        def live_topics(self):
            self._cleanup()
            return sorted(
                topic for topic, bucket in self._by_topic.items() if bucket
            )

    return WeakEventBus()
