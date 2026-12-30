"""Makes something once for the whole API."""

from collections.abc import Callable
from functools import wraps
from threading import Lock


def once[T](make: Callable[[], T]) -> Callable[[], T]:
    """Like `lru_cache`, which can make two when the first calls come at the same moment. Two
    readers of one source would each keep a pace of their own."""
    made: list[T] = []
    lock = Lock()

    @wraps(make)
    def get() -> T:
        with lock:
            if not made:
                made.append(make())
            return made[0]

    return get
