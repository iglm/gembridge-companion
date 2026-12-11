# Operational patterns: watchdog, quota readiness, receipts, self-update

Four small decision helpers in `src/gembridge_companion/ops_patterns.py`,
exposed as read-only MCP tools. They reimplement, cleanly and from
scratch, operational *patterns* seen in other agent tooling. No
third-party code was copied, so no third-party license obligations
attach to this module; it is original code under this repository's
MIT license.

Shared rules: decision only, never side effects; fail closed on
ambiguous input; every decision carries a SHA-256 receipt over its
canonical JSON so it can be logged and re-verified.

## `workflow_watchdog_decision`

Tunnel/service watchdog as a pure decision: given consecutive
health-check failures and restarts already spent, returns `watch`
(below threshold), `restart` (at/above threshold, with exponential
backoff capped), or `escalate` (restart budget spent — a human looks
instead of a restart loop). The caller owns the actual restart
mechanism (systemd, supervisor, tunnel client) and its credentials;
the companion only decides and receipts the decision.

## `workflow_quota_readiness`

Per-worker quota readiness: each worker reports `budget`, `used` and
`reserve`; the tool classifies `ready` / `degraded` (eating into the
reserve) / `exhausted` and lists who is still assignable. It never
suggests rotating accounts, keys or identities to evade a limit — an
exhausted worker simply stops receiving work. This complements the
existing quota invoice/calendar tools with a worker-level view.

## `workflow_delivery_receipt`

Delivery receipts that bind mission, producer, verifier, verdict and
evidence SHA-256 hashes under one receipt hash. Producer and
verifier must differ; verdicts use the fixed vocabulary `approved`,
`approved_with_observations`, `rejected`, `fix_before_apply`.
`action=verify` recomputes the hash and re-checks the structural
rules, so any later edit to a receipt is detectable.

## `workflow_self_update_check`

Safe self-update as proposal only: a candidate is proposed only when
it is strictly newer, its artifact hash matches the expected hash,
and a signature is present. Downgrades, hash mismatches and unsigned
artifacts are rejected. Even a valid proposal has `may_apply: false`
until a human approval flag is passed, and `auto_execute` is always
false — nothing here downloads or runs code.

## What deliberately does not apply here

Desktop UI optimizations and OS-specific file-search IPC
(Everything/Spotlight style) do not apply to this Linux server-side
companion; ripgrep already covers fast local search.

## Wired runtime: observation phase (sensor, clock, persistence)

`src/gembridge_companion/ops_runtime.py` wires the pure decisions to
live companion state, still without an actuator:

- **`workflow_ops_observe`** is the sensor. It reads the live mission
  queue and flags stalled missions: no update within
  `stale_after_seconds`, an expired claim lease, an unknown status, or
  an unparsable/future timestamp (absence of evidence is never
  health; `done` never stalls by age). The clock is the system clock
  by default and injectable via `now_iso` for replay, labelled
  `clock_source: injected`. Naive or unparsable clocks fail closed.
- **Watchdog dry-run.** Consecutive unhealthy observations are counted
  from the persisted chain and fed to the pure watchdog decision. The
  result reports `would_restart` as intent only: `mode: dry-run`,
  `executed: false`, `systemd_touched: false`. No service is
  restarted and no service manager is contacted in this phase;
  wiring a real actuator is a separate human-approved step.
- **Persistent hash-chained records.** With `persist: true`,
  observations append to `ops-observations.jsonl` and delivery
  receipts (`workflow_delivery_receipt` with `persist: true`) append
  to `delivery-receipts.jsonl`, both under the state directory. Each
  record carries `seq`, `prev_sha256` and `record_sha256` over
  canonical JSON, appended under lock with fsync. Reading re-verifies
  the whole chain; a corrupt or tampered chain raises and is never
  extended. `action=list` re-verifies every persisted receipt.
  Invalid receipts are refused before persisting.
- **Live quota readiness.** `workflow_quota_readiness` without
  `workers` sums usage per mission from the persisted
  `quota-ledger.json` against operator budgets (`budgets` map or one
  `budget_tokens`), reporting `source: quota-ledger`, entry count and
  data age. Missing ledger, corrupt JSON, usage without a budget,
  future timestamps, or data older than `max_data_age_seconds` all
  fail closed instead of classifying stale claims.
- Runtime state files (`queue.json`, `quota-ledger.json`,
  `ops-observations.jsonl`, `delivery-receipts.jsonl`, lock files)
  are git-ignored so live state is never committed by accident.

What remains deliberately unwired: any real restart actuator
(systemd or otherwise), notifications, credentials, and self-update
execution. Those need their own explicit human approval.
