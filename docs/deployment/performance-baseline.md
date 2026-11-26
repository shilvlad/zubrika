# Baseline 20 users / 300 s

Run 45891638653: zero request errors, p95 ms: login 321.5, profile 206.4, topics 333.6, cards 1436.6, exam start 1933.7, answer 243.0, statistics 1610.9. Failed cards/statistics. Keep thresholds unchanged. Initial optimizations: IDs-only statistics query, reuse current topic catalog, bounded stable card UUID cache, avoid generating unused date questions. No shared cache of mutable content or personal data. Validate regression and repeat same 20-user workload. Further SQL EXPLAIN/CPU profiling if still failing. Runner metrics are not PROD capacity measurements.
