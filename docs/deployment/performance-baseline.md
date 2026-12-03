# Baseline 20 users / 300 s

Run 45891638653: zero request errors, p95 ms: login 321.5, profile 206.4, topics 333.6, cards 1436.6, exam start 1933.7, answer 243.0, statistics 1610.9. Failed cards/statistics. Keep thresholds unchanged. Initial optimizations: IDs-only statistics query, reuse current topic catalog, bounded stable card UUID cache, avoid generating unused date questions. No shared cache of mutable content or personal data. Validate regression and repeat same 20-user workload. Further SQL EXPLAIN/CPU profiling if still failing. Runner metrics are not PROD capacity measurements.


Second baseline 45894216369: 20 users/300s, zero errors, 1107 completed exams. Cards 889.6 ms remains above 500; stats 414.2, exam start 931.2. Next changes: avoid unused daily history query except today, project only progress columns consumed by queue, omit manual question payload from learning catalog, directly encode primitive card response. No mutable catalog cache. Compare same workload again; confirm learning behavior with regression tests. SMTP workflow gets independent concurrency group; host lock still protects against deployment overlap.
