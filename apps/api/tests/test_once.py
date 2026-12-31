"""One reader for each source, also when the first requests come together."""

import time
from concurrent.futures import ThreadPoolExecutor

from floor.companies import routes
from floor.core.once import once


def test_calls_at_the_same_moment_get_the_same_one() -> None:
    made: list[object] = []

    def make() -> object:
        time.sleep(0.05)
        made.append(object())
        return made[-1]

    get = once(make)
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda _: get(), range(8)))
    assert len(made) == 1
    assert all(one is made[0] for one in got)


def test_the_readers_are_made_once() -> None:
    for get in (routes.get_company_reports, routes.get_prices, routes.get_news):
        assert get() is get()
        assert not hasattr(get, "cache_info")  # lru_cache could make two
