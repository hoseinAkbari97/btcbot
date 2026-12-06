#!/usr/bin/env python
"""Import one documented dataset window into its dedicated ingestion source.

Usage::

    python scripts/import_dataset.py \\
        --dataset data/datasets/BTCUSDT-1h-20210101-20260901.json \\
        --expected-sha256 52e9ce9b... \\
        --start 2021-01-01 --end 2024-07-01

The window defaults to the full authorized development interval. The import
refuses anything outside the Stage 3U policy, refuses a file whose SHA-256 does
not match ``--expected-sha256``, and only reports success after the stored rows
reproduce the source fingerprint.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.schemas.market_data import Timeframe
from app.services.market_data.dataset_import import (
    DEFAULT_IMPORT_BATCH_SIZE,
    DatasetImportError,
    import_dataset_file,
)


def utc_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise argparse.ArgumentTypeError("timestamp must include a timezone, preferably Z")
    return parsed.astimezone(UTC)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description="Import a documented candle dataset")
    root.add_argument("--dataset", required=True, type=Path)
    root.add_argument("--symbol", default="BTCUSDT")
    root.add_argument("--timeframe", default="1h", choices=[tf.value for tf in Timeframe])
    root.add_argument("--start", type=utc_datetime, default=datetime(2021, 1, 1, tzinfo=UTC))
    root.add_argument("--end", type=utc_datetime, default=datetime(2024, 7, 1, tzinfo=UTC))
    root.add_argument("--batch-size", type=int, default=DEFAULT_IMPORT_BATCH_SIZE)
    root.add_argument(
        "--expected-sha256",
        default=None,
        help="documented whole-file SHA-256; the import refuses a mismatch",
    )
    return root


async def run(args: argparse.Namespace) -> int:
    engine = create_async_engine(get_settings().database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            result = await import_dataset_file(
                session,
                path=args.dataset,
                symbol=args.symbol,
                timeframe=Timeframe(args.timeframe),
                start=args.start,
                end=args.end,
                batch_size=args.batch_size,
                expected_sha256=args.expected_sha256,
            )
    except DatasetImportError as error:
        print(json.dumps({"status": "failed", "error": str(error)}, indent=2))
        return 1
    finally:
        await engine.dispose()

    print(json.dumps({"status": "reconciled", "result": result.as_dict()}, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    return asyncio.run(run(parser().parse_args(argv)))


if __name__ == "__main__":
    raise SystemExit(main())
