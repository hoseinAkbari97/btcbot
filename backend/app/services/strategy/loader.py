"""Discover and register strategies from Python modules on disk.

A strategy author drops a module into the configured strategy directory. The
loader imports it (in an isolated namespace), collects every subclass of
:class:`StrategyBase` and every object exposing a ``capabilities`` attribute,
and registers them. Import errors are captured and reported rather than
crashing the process.
"""

from __future__ import annotations

import hashlib
import importlib.util
import inspect
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.services.backtest.registry import StrategyRegistry
from app.services.strategy.base import StrategyBase
from app.services.strategy.capabilities import StrategyCapabilities

#: Code-based trading strategies live in their own registry so loading them
#: never changes the research pipeline's baseline registry.
trading_registry = StrategyRegistry()

DEFAULT_STRATEGY_DIRS = (
    Path("strategies"),
    Path("backend/strategies"),
    Path("app/strategies"),
    Path("backend/app/strategies"),
)


@dataclass
class LoadReport:
    loaded: list[str]
    errors: list[str]


def _fingerprint_path(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return ""


def discover_strategies(
    directory: str | Path | None = None,
    *,
    registry: StrategyRegistry | None = None,
    recursive: bool = True,
) -> LoadReport:
    reg = registry or trading_registry
    dirs: list[Path] = []
    if directory is not None:
        dirs.append(Path(directory))
    else:
        for candidate in DEFAULT_STRATEGY_DIRS:
            if candidate.exists():
                dirs.append(candidate)
    if not dirs:
        # No strategy directory exists yet; return an empty report rather than
        # creating directories as a side effect of discovery.
        return LoadReport(loaded=[], errors=[])

    loaded: list[str] = []
    errors: list[str] = []
    for base in dirs:
        if not base.exists():
            continue
        pattern = "**/*.py" if recursive else "*.py"
        for path in sorted(base.glob(pattern)):
            if path.name.startswith("_") or path.name == "__init__.py":
                continue
            module_name = f"_user_strategy_{path.stem}_{hash(str(path)) & 0xffff:x}"
            try:
                spec = importlib.util.spec_from_file_location(module_name, path)
                if spec is None or spec.loader is None:
                    raise ImportError(f"cannot load spec for {path}")
                module = importlib.util.module_from_spec(spec)
                sys.modules[module_name] = module
                spec.loader.exec_module(module)
            except Exception as exc:  # pragma: no cover - reported
                errors.append(f"{path}: {exc}")
                continue

            # Collect StrategyBase subclasses.
            for attr_name in dir(module):
                obj = getattr(module, attr_name)
                if isinstance(obj, type) and issubclass(obj, StrategyBase) and obj is not StrategyBase:
                    try:
                        instance = obj()
                    except Exception as exc:
                        errors.append(f"{path}:{attr_name}: {exc}")
                        continue
                    caps = getattr(obj, "capabilities", None)
                    if isinstance(caps, StrategyCapabilities):
                        caps = caps
                    elif caps is None:
                        caps = getattr(instance, "capabilities", None)
                    name = getattr(obj, "metadata", None)
                    strategy_name = getattr(name, "name", None) or getattr(instance, "name", attr_name)
                    version = getattr(name, "version", None) or getattr(instance, "version", "1.0.0")
                    if caps is not None and isinstance(caps, StrategyCapabilities):
                        caps = StrategyCapabilities(
                            name=caps.name or strategy_name,
                            version=caps.version or version,
                            input_data=caps.input_data,
                            timeframes=caps.timeframes,
                            instruments=caps.instruments,
                            stateful=caps.stateful,
                            warmup_bars=caps.warmup_bars,
                            outputs=caps.outputs,
                            event_types=caps.event_types,
                            config_schema=caps.config_schema,
                        )
                    try:
                        reg.register(
                            strategy_name,
                            obj,
                            description=getattr(name, "description", "") if name else "",
                            replace=True,
                            capabilities=caps,
                        )
                        loaded.append(strategy_name)
                    except Exception as exc:
                        errors.append(f"{path}:{attr_name}: {exc}")

            # Collect module-level register() hooks.
            registrar = getattr(module, "register", None)
            if callable(registrar):
                try:
                    registrar(registry=reg)
                except Exception as exc:
                    errors.append(f"{path}:register: {exc}")

    return LoadReport(loaded=loaded, errors=errors)


def fingerprint_file(path: str | Path) -> str:
    return _fingerprint_path(Path(path))
