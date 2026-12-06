# Stage 3Z — Warm-Up Verification

## Proposed warm-up: warmup_bars = 0

### Safety analysis (VERIFIED)

The Donchian breakout strategy is index-based:

- `__call__` returns `HOLD` until `len(history) >= lookback + 1` = 21 bars.
- Entry uses the highest high of the previous 20 bars (indices 0..19).
- Exit uses the lowest low of the previous 10 bars (indices 0..9).
- The engine iterates bars in order and force-liquidates at the final bar.

With `warmup_bars = 0`:

1. No warm-up prefix is loaded before the measured interval start.
2. The first 20 in-window bars are non-trading warm-up that remain inside the
   measured interval and are counted in `bars_processed`.
3. No development boundary is crossed (no prefix data before 2021-01-01).
4. `warmup_bars = 20` would require `warmup_start = 2020-12-31T04:00:00Z`,
   which the policy refuses; it is only legal with a later start (e.g.
   2021-01-02T00:00:00Z), a D2 interval change.
5. The 14 missing bars do not intersect any warm-up prefix because none is
   declared.

### Conclusion

`warmup_bars = 0` is safe. The strategy handles its own 20-bar warm-up
internally. No boundary is crossed. No warm-up prefix is required.

Status: RECOMMENDED — NOT APPROVED (pending owner decision C).
