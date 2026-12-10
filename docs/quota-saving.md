# Quota saving: the seven taxes every mission pays

Slimming the tool list is only the first tax cut. A mission routed through
an MCP gateway pays seven taxes on every round, and each one can be cut
without losing capability:

1. **Tool schemas** — every exposed tool charges rent in every round.
2. **Conversation history** — a long chat is re-sent whole each turn, so
   cost grows with the square of the turns.
3. **Whole-file reads** — reading an entire file to use one function.
4. **Long tool results** — verbose outputs the model must re-read.
5. **Round trips** — each extra call re-pays all the other taxes.
6. **Re-verification** — judging again what did not change.
7. **Wake-ups and retries** — waking an expensive agent to discover a
   missing file, or re-sending the same prompt unchanged.

**Status:** P0 is implemented (v0.4.0, with incremental verification in
v0.5.0) and P1 is implemented (v0.5.0). The only part of this document
that is still future work is **P2**. Sections below are labelled
accordingly; do not read P0/P1 as a roadmap.

Pocket rule: **fewer tools per phase, disposable session, compiled
dossier, short receipts, verify only the delta, and wake only when there
is real work.**

## P0 — implemented in v0.4.0 (incremental verification in v0.5.0)

### Tools per phase

This companion has 41 tools (v0.5.0) and would charge for all 41 in
every round. The state machine instead exposes only the tools the
current phase allows — the implemented profiles are claim 6,
production 12, verification 10, delegate 4, admin 41 (all). This is a
"lite preset" taken to its conclusion: the exact set the phase permits,
nothing else. Every new tool must declare its per-round schema cost and
the phase profile it belongs to before it is accepted.

### Disposable session, durable state

If mission state lives in the queue and the workspace, the chat is
disposable. Each wake-up starts a fresh session with only the dossier
(below), instead of dragging an ever-growing history. The workspace and
the queue are the memory; the conversation is not.

### Compiled dossier in one call

On claim, the companion hands over one compiled folder: objective,
acceptance criteria, exact report path, blockers, the exact source
fragments needed, hashes, and what changed since the last round — with a
token budget and hash-based caching. One call to claim, one call to
deliver. Every extra round re-pays all seven taxes.

### Receipts with a budget

Tool results should be short cards: verdict, counts, first failures, a
hash, and a path to the full detail in the workspace. "All good" costs
~20 tokens, not 2,000. Detail lives in files; the model reads it only
when a receipt says it matters.

### Incremental, memoized verification

Keep a verification ledger keyed by source hash. If a source did not
change, reuse its verdict without waking a model. If one CSV row
changed, re-verify that row. Judge the delta, not the whole warehouse.

### Preflight before wake-up

A wake-up signal (for example a signed beacon a hook polls) should only
announce a mission after cheap deterministic checks pass: required files
exist, dependencies are done, criteria are declared. If something is
missing, record the blocker and wake nobody. Batch wake-ups and respect
quiet hours.

### A quota invoice per mission

Keep a ledger per phase with an alert at 80% of budget, and track
**cost per verified deliverable** as the headline metric. No saving is
accepted on promise: it is demonstrated on a comparable real mission,
before and after.

## P1 — implemented in v0.5.0

- **Prompt-cache engineering**: stable prefix first, volatile content
  last; measure cache hits instead of assuming them.
- **Delta reads**: ETag-style reads that return only changed lines, or
  "unchanged" in ~10 tokens.
- **Local retrieval index, paid once**: chunk and rerank sources locally
  so the model gets three cited paragraphs, not the whole chapter.
- **Routing by phase**: extraction to the cheapest worker, synthesis to
  a mid tier, judging to the expensive model, mechanical verification
  to deterministic tools.
- **Quota calendar**: spend quota that is about to expire first; keep a
  protected reserve for urgent work.
- **Schemas that learn**: full tool description the first time, terse
  afterwards, once the client has seen it.

## P2 — not implemented; only when the invoice says so

- Cheap speculative drafts, with the expensive model adjudicating only
  the diff.
- Output budgets by contract (a report section has a token ceiling).
- A failure budget with a circuit breaker: never retry the same prompt
  without changing something.
- Human decisions batched into one review instead of many interruptions.

## What not to do

- Do not add a tool without declaring its per-round schema cost.
- Do not put an LLM judge inside the companion; deterministic validators
  are cheaper and auditable.
- Do not compress prose with abbreviations that mutilate conditions —
  a dose, a date, or a negation must survive verbatim.
- Do not promise percentage savings without an invoice: measure a real
  mission before and after.

## Recommended order (historical — P0/P1 are done)

This was the adoption order for P0/P1 and is kept as rationale, not as
a to-do list: (1) quota invoice for an honest baseline, (2) tools per
phase and short receipts, (3) compiled dossier plus disposable
sessions, (4) incremental verification and wake-up preflight, (5) P1
items in the order the invoice justifies. The only remaining step is
P2, adopted item by item only when a real invoice justifies it.

## Implemented in v0.4.0 (P0)

- `workflow_quota_invoice`: per-mission ledger (tool calls with a
  `mission_id` are auto-recorded as estimates; measured entries can be
  recorded explicitly), budget with 80% alert, cost per verified
  deliverable.
- `workflow_tool_profile` + `tools/list` with `phase`. Historical
  snapshot at v0.4.0 (35 tools then): claim 5, production 10,
  verification 8, delegate 3, admin all; estimated schema saving vs
  those 35 tools was claim ~90%, production ~75%, verification ~75%,
  delegate ~90% (chars/4 estimates; verify on invoice). Current
  profiles at v0.5.0 (41 tools) are claim 6, production 12,
  verification 10, delegate 4, admin 41 — see the end of this document.
- `workflow_receipt`: verdict, counts, first failures, hash, detail path.
- `workflow_mission_dossier`: one-call compiled dossier for a disposable
  session, with phase profile, preflight, invoice, hash and token budget.
- `workflow_mission_preflight`: deterministic checks before waking an
  agent; `ready_to_wake` only when all pass and status is ready.

## Implemented in v0.5.0 (incremental + disposable + P1)

- `workflow_verify_incremental`: persistent hash ledger per mission.
  Unchanged items reuse their verdict with `needs_model=false` (zero
  model cost); changed items report the exact changed line numbers and
  stay pending until called again with their verdicts.
- `workflow_session_disposable` (start/check/close): compiles the dossier
  into prompt-cache-ordered context — stable prefix (rules + phase tools,
  byte-identical across wake-ups, `cache_key` over it) first, volatile
  mission suffix last — for a fresh session that discards chat history.
- `workflow_delta_read`: ETag-style reads. Matching `known_etag` returns
  a tiny unchanged receipt; `known_line_hashes` returns only changed
  lines; malformed etags fail safe to full content.
- `workflow_retrieval_index`: local TF-IDF index over workspace
  paragraphs, paid once; queries return cited paragraphs (path, line,
  score), with a stale-source warning when files changed since build.
- `workflow_route_phase`: cheapest tier allowed per task kind, sensitive
  veto to expensive-or-human, escalation after two failures.
- `workflow_quota_calendar`: spend the pool that expires first; reserve
  percent per pool stays protected for urgent work.
- Schemas that learn: `tools/list` with `detail="terse"` returns
  first-sentence descriptions (≤90 chars) once the client has seen the
  full ones.

Companion is now 41 tools; phase profiles keep each round small
(claim 6, production 12, verification 10, delegate 4, admin 41).
