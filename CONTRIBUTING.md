# Contributing to `relaypad`

1. Keep `relaypad` focused on structured state (cards, handoffs, milestones, docs) — do not merge chat room logic from `Sysruna/syncdok`.
2. Preserve optimistic locking (`409`) and `RFC 9457` error contracts.
3. Sign off every commit with `git commit -s` (DCO 1.1).

```bash
python3 -m py_compile relaypad/*.py tests/*.py
python3 -m unittest discover -s tests -v
```
