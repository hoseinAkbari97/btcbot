"""Fail-closed data-integrity controls for research execution.

The modules in this package do not read market data or a database themselves:
they validate a candle selection that another layer has already loaded. Keeping
the rules here makes them reusable by the experiment path and testable without
a database.
"""
