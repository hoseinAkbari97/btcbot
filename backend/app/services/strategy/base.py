"""Code-based strategy development helpers.

A strategy author subclasses :class:`StrategyBase`, declares metadata,
parameters and capabilities, and implements :meth:`StrategyBase.decide`. The
trading engine never imports strategy code directly; strategies are discovered
from a configured directory and registered through the existing registry, so
adding a strategy never requires editing the engine.
"""

from __future__ import annotations

import hashlib
import inspect
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar, Mapping

from app.services.strategy.capabilities import StrategyCapabilities
from app.services.strategy.contract import (
    DecisionContext,
    DecisionKind,
    Initializable,
    Stateful,
    StrategyDecision,
)


@dataclass
class StrategyMetadata:
    name: str
    version: str = "1.0.0"
    description: str = ""
    author: str = ""
    tags: tuple[str, ...] = ()


class StrategyBase:
    """Base class for code-based strategies.

    Subclasses should override :attr:`metadata`, :attr:`capabilities` and
    :meth:`decide`. Parameters are plain instance attributes; the registry
    records them as configuration. ``config_schema`` in capabilities validates
    them before a run starts.
    """

    metadata: ClassVar[StrategyMetadata] = StrategyMetadata(name="unnamed_strategy")
    capabilities: ClassVar[StrategyCapabilities | None] = None

    def __init__(self, **parameters: Any) -> None:
        for key, value in parameters.items():
            setattr(self, key, value)
        self._state: dict[str, Any] = {}

    # ---- contract ---------------------------------------------------------

    def decide(self, context: DecisionContext) -> StrategyDecision | list[StrategyDecision]:
        raise NotImplementedError

    # ---- lifecycle --------------------------------------------------------

    def initialize(self, context: DecisionContext) -> None:  # noqa: B027
        return None

    def finalize(self, context: DecisionContext) -> None:  # noqa: B027
        return None

    def state(self) -> dict[str, Any]:
        return dict(getattr(self, "_state", {}))

    def restore_state(self, state: Mapping[str, Any]) -> None:
        current = getattr(self, "_state", {})
        current.update(dict(state))
        self._state = current

    # ---- helpers ----------------------------------------------------------

    @property
    def name(self) -> str:
        meta = getattr(type(self), "metadata", None)
        if isinstance(meta, StrategyMetadata):
            return meta.name
        return type(self).__name__

    @property
    def version(self) -> str:
        meta = getattr(type(self), "metadata", None)
        if isinstance(meta, StrategyMetadata):
            return meta.version
        return "1.0.0"

    def source_fingerprint(self) -> str:
        try:
            source = inspect.getsource(type(self))
        except (OSError, TypeError):
            source = repr(type(self))
        return hashlib.sha256(source.encode("utf-8")).hexdigest()


def make_capabilities(
    *,
    name: str,
    version: str = "1.0.0",
    input_data: set[str] | frozenset[str] = frozenset({"ohlcv"}),
    timeframes: set[str] | frozenset[str] = frozenset(),
    instruments: str = "single",
    warmup_bars: int = 0,
            outputs: set[DecisionKind] | frozenset[DecisionKind] | None = None,
        event_types: set[str] | frozenset[str] = frozenset(),
        config_schema: dict[str, Any] | None = None,
        stateful: bool = False,
    ) -> StrategyCapabilities:
        from app.services.strategy.capabilities import ConfigField, DEFAULT_OUTPUTS
        from app.services.strategy.contract import DecisionKind

        schema = {}
        if config_schema:
            for key, spec in config_schema.items():
                if isinstance(spec, dict):
                    schema[key] = ConfigField(**spec)
                else:
                    schema[key] = spec
        return StrategyCapabilities(
            name=name,
            version=version,
            input_data=frozenset(input_data),
            timeframes=frozenset(timeframes),
            instruments=instruments,
            stateful=stateful,
            warmup_bars=warmup_bars,
            outputs=frozenset(outputs) if outputs is not None else DEFAULT_OUTPUTS,
            event_types=frozenset(event_types),
            config_schema=schema,
        )


# Re-export for convenience.
__all__ = ["StrategyBase", "StrategyMetadata", "make_capabilities"]
