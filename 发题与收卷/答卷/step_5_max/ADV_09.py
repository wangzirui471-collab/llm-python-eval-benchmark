import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import heapq
import re
import socket
import struct
import threading
import weakref


def create_weak_event_bus():
    class Subscription:
        def __init__(self, token, topic, callback, weak):
            self.token = token
            self.topic = topic
            self.weak = weak
            self.strong = None
            if hasattr(callback, "__self__") and hasattr(callback, "__func__"):
                self.kind = "method"
                self.identity = (id(callback.__self__), id(callback.__func__))
                if weak:
                    try:
                        self.ref = weakref.WeakMethod(callback)
                    except TypeError:
                        self.ref = None
                        self.strong = callback
                else:
                    self.ref = None
                    self.strong = callback
            else:
                self.kind = "callable"
                self.identity = id(callback)
                if weak:
                    try:
                        self.ref = weakref.ref(callback)
                    except TypeError:
                        self.ref = None
                        self.strong = callback
                else:
                    self.ref = None
                    self.strong = callback

        def callback(self):
            return self.strong if self.ref is None else self.ref()

    class WeakEventBus:
        def __init__(self):
            self.subscriptions = {}
            self.next_token = 1

        def cleanup(self):
            dead = [token for token, subscription in self.subscriptions.items()
                    if subscription.ref is not None and subscription.callback() is None]
            for token in dead:
                del self.subscriptions[token]

        def subscribe(self, topic, callback, weak: bool = True) -> int:
            if not isinstance(topic, str) or not topic:
                raise ValueError("topic must be a nonempty string")
            if not callable(callback):
                raise TypeError("callback must be callable")
            self.cleanup()
            if hasattr(callback, "__self__") and hasattr(callback, "__func__"):
                identity = (id(callback.__self__), id(callback.__func__))
                is_method = True
            else:
                identity = id(callback)
                is_method = False
            for token, subscription in self.subscriptions.items():
                if subscription.topic == topic and subscription.kind == ("method" if is_method else "callable") and subscription.identity == identity:
                    return token
            token = self.next_token
            self.next_token += 1
            self.subscriptions[token] = Subscription(token, topic, callback, weak)
            return token

        def unsubscribe(self, token: int) -> bool:
            return self.subscriptions.pop(token, None) is not None

        def emit(self, topic, *args, **kwargs) -> dict:
            self.cleanup()
            tokens = sorted(token for token, subscription in self.subscriptions.items()
                            if subscription.topic == topic)
            delivered = 0
            failed = []
            for token in tokens:
                subscription = self.subscriptions.get(token)
                if subscription is None:
                    continue
                callback = subscription.callback()
                if callback is None:
                    del self.subscriptions[token]
                    continue
                try:
                    callback(*args, **kwargs)
                    delivered += 1
                except Exception:
                    failed.append(token)
            return {"delivered": delivered, "failed": failed}

        def subscriber_count(self, topic: str) -> int:
            self.cleanup()
            return sum(1 for subscription in self.subscriptions.values() if subscription.topic == topic)

        def live_topics(self) -> list[str]:
            self.cleanup()
            return sorted({subscription.topic for subscription in self.subscriptions.values()})

    return WeakEventBus()
