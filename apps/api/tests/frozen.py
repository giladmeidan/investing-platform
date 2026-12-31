"""One clock for code that asks for the time itself."""

from __future__ import annotations

import datetime as real
from collections.abc import Callable
from types import ModuleType

import pytest


def freeze(
    patch: pytest.MonkeyPatch, now: Callable[[], real.datetime], *modules: ModuleType
) -> None:
    class Clock(real.datetime):
        @classmethod
        def now(cls, tz: real.tzinfo | None = None) -> Clock:
            return cls.fromtimestamp(now().timestamp(), tz)

    for module in modules:
        patch.setattr(module, "datetime", Clock)
