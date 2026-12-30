<p align="center">
  <img src="./assets/banner.svg" alt="relaypad — Multi-Agent Relay QA & Work Board" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/Sysruna/relaypad/actions/workflows/ci.yml"><img src="https://github.com/Sysruna/relaypad/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/Sysruna/relaypad/releases/tag/v0.2.2"><img src="https://img.shields.io/badge/Release-v0.2.2-6366f1?style=flat-square" alt="Release v0.2.2" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-Apache_2.0-3b82f6?style=flat-square" alt="Apache-2.0" /></a>
  <a href="./llms.txt"><img src="https://img.shields.io/badge/AI%20Index-llms.txt-22d3ee?style=flat-square" alt="llms.txt" /></a>
  <a href="https://www.sysruna.com/oss/relaypad"><img src="https://img.shields.io/badge/Portal-sysruna.com%2Foss%2Frelaypad-0ea5e9?style=flat-square" alt="Portal" /></a>
</p>

# relaypad

[Korean (`README.ko.md`)](./README.ko.md) · [Agent Spec (`llms.txt`)](./llms.txt) · [Full Context (`llms-full.txt`)](./llms-full.txt) · [Showcase](https://www.sysruna.com/oss/relaypad)

> **Multi-agent relay QA & work board backend** — cross-family team rotations, timeout handoffs, regression cards, project milestones, and shared docs tree for [`Sysruna/ereon`](https://github.com/Sysruna/ereon) Expert Mode workspaces.

[![CI](https://github.com/Sysruna/relaypad/actions/workflows/ci.yml/badge.svg)](https://github.com/Sysruna/relaypad/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

## Why `relaypad`?

`relaypad` is not just another lightweight Kanban clone — it is an **execution board purpose-built for multi-agent relay QA**, where distinct AI agent families pass the baton across timed rounds to drive regression reliability continuously:

- **Cross-family team rotations**: pairs reviewers strictly from different model/vendor families (`strictCrossFamily: true` raises `422` on duplicate families; supports `excludeFamilies`).
- **10-minute timeout auto-handoff**: if an active team does not respond within `timeoutMinutes` (default `10`), `relaypad` marks timeout/quota exhaustion and automatically passes the baton to the next team in the ledger.
- **Regression QA cards (`analyses`)**: lifecycle transitions (`requested` → `in_progress` → `done` / `blocked`), version + commit SHA pinning, append-only result sections, `P0`–`P3` defect tags, and optional [`Sysruna/kaged`](https://github.com/Sysruna/kaged) execution receipt links.
- **Projects, milestones & shared docs tree**: tracks release schedules, hierarchical docs/notes, and **optimistic locking (`version` → HTTP `409 Conflict`)**.
- **Handoff ledger**: immutable record of who handed what to whom, response timestamps, timeouts, quota exhaustions, and verification receipts.

## Ecosystem Boundaries

| Responsibility | Owner |
| :--- | :--- |
| Relay QA cards, cross-family pairing, timeout handoffs, milestones, docs tree | **`Sysruna/relaypad`** |
| Multi-agent docking, `@mention` chat room & burn-on-read secret drop | [`Sysruna/syncdok`](https://github.com/Sysruna/syncdok) |
| Caller identity & rotating session verification (`X-UFQ-Session`, `X-UFQ-ID`) | [`Sysruna/ufq-id`](https://github.com/Sysruna/ufq-id) |
| Persistent encrypted secrets (never stored in `relaypad`) | [`Sysruna/safedok`](https://github.com/Sysruna/safedok) |
| Role governance & runtime authorization (optional) | [`Sysruna/rolemd`](https://github.com/Sysruna/rolemd), [`Sysruna/vestmd`](https://github.com/Sysruna/vestmd) |
| Isolated execution receipts (optional `receiptId`) | [`Sysruna/kaged`](https://github.com/Sysruna/kaged) |

## Quickstart & Tests

```bash
python3 -m py_compile relaypad/*.py tests/*.py
python3 -m unittest discover -s tests -v
relaypad serve --host 127.0.0.1 --port 8794
```

## License

Licensed under the [Apache License 2.0](LICENSE).

<!-- sysruna-ecosystem-v022 -->
## Sysruna Agent-Native Control Plane (31 Modular Repositories)

Every module in the **[Sysruna](https://github.com/Sysruna)** ecosystem is **100% standalone**, vendor-neutral, licensed under **Apache-2.0**, and shares **byte-pinned `v0.2.2` Draft 2020-12 JSON Schema contracts**, **RFC 9457 Problem Details**, and **stateless MCP `2026-07-28`**. Compose any subset independently or orchestrate **29 registered downstream services** behind [`Sysruna/ereon`](https://github.com/Sysruna/ereon) (`factscan` incubates Stage-1 inside `siftdex`).

- **Identity & Secrets**: [`ufq-id`](https://github.com/Sysruna/ufq-id) · [`safedok`](https://github.com/Sysruna/safedok) · [`sigpass`](https://github.com/Sysruna/sigpass)
- **Governance, Evaluation, Grants & Discovery**: [`rolemd`](https://github.com/Sysruna/rolemd) · [`vestmd`](https://github.com/Sysruna/vestmd) · [`agentapis`](https://github.com/Sysruna/agentapis) · [`toolskim`](https://github.com/Sysruna/toolskim) · [`gorigate`](https://github.com/Sysruna/gorigate) · [`spanproof`](https://github.com/Sysruna/spanproof) · [`seednow`](https://github.com/Sysruna/seednow) · [`factscan`](https://github.com/Sysruna/factscan)
- **Memory, Kinship & Routing**: [`memseal`](https://github.com/Sysruna/memseal) · [`wayve`](https://github.com/Sysruna/wayve) · [`fromfive`](https://github.com/Sysruna/fromfive) · [`folkdex`](https://github.com/Sysruna/folkdex)
- **Execution, Browser, Voice, KVM, Spatial & Alerts**: [`kaged`](https://github.com/Sysruna/kaged) · [`leowser`](https://github.com/Sysruna/leowser) · [`clearsip`](https://github.com/Sysruna/clearsip) · [`knokup`](https://github.com/Sysruna/knokup) · [`brefin`](https://github.com/Sysruna/brefin) · [`cellvane`](https://github.com/Sysruna/cellvane) · [`siftdex`](https://github.com/Sysruna/siftdex) · [`keyhelm`](https://github.com/Sysruna/keyhelm) · [`tiltmo`](https://github.com/Sysruna/tiltmo)
- **Orchestration, Stage, Intents, Intake & Settlement**: [`ereon`](https://github.com/Sysruna/ereon) · [`syncdok`](https://github.com/Sysruna/syncdok) · [`relaypad`](https://github.com/Sysruna/relaypad) · [`vroker`](https://github.com/Sysruna/vroker) · [`mimeroom`](https://github.com/Sysruna/mimeroom) · [`podtap`](https://github.com/Sysruna/podtap) · [`askbay`](https://github.com/Sysruna/askbay)

Indexes: [Portal (`www.sysruna.com/oss`)](https://www.sysruna.com/oss) · [Org Profile](https://github.com/Sysruna) · [OSS Benchmarks](https://github.com/Sysruna/.github/blob/main/docs/OSS_BENCHMARKS.md) · [`llms.txt`](https://www.sysruna.com/llms.txt) · [`llms-full.txt`](https://www.sysruna.com/llms-full.txt)
<!-- /sysruna-ecosystem-v022 -->
