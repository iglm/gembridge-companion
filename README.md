<p align="center"><img src="assets/readme-hero.svg" alt="gembridge-companion — Lucas Mateo Tabares Franco" width="100%"></p>

<p align="center">[![License: MIT](https://img.shields.io/badge/license-MIT-16a34a?style=flat-square)](LICENSE) [![CI](https://github.com/iglm/gembridge-companion/actions/workflows/ci.yml/badge.svg)](https://github.com/iglm/gembridge-companion/actions/workflows/ci.yml) [![Python](https://img.shields.io/badge/Python-0f3d24?style=flat-square&logo=python&logoColor=white)](https://github.com/iglm/gembridge-companion) [![Last commit](https://img.shields.io/github/last-commit/iglm/gembridge-companion?style=flat-square&color=f59e0b)](https://github.com/iglm/gembridge-companion/commits) [![Author](https://img.shields.io/badge/author-Lucas%20Mateo%20Tabares%20Franco-7c4a12?style=flat-square)](https://lucasmateo.cloud)</p>

<p align="center"><strong>Español</strong> · <a href="https://lucasmateo.cloud">lucasmateo.cloud</a> · <a href="https://github.com/iglm">Perfil de Lucas Mateo Tabares Franco</a></p>

# gembridge-companion

Servidor MCP compañero, independiente y sin dependencias, que añade continuidad de trabajo junto a GemBridge: cola de misiones con transiciones obligatorias, bandeja de bloqueos, compuerta mecánica de entrega y herramientas de contexto que ahorran cuota.

## Arquitectura en una mirada

```mermaid
flowchart LR
  A["🤖 Cliente IA"] --> B["🌉 GemBridge · Local MCP Hub"]
  B --> C["🧩 gembridge-companion"]
  C --> D["📋 Cola de misiones"]
  C --> E["🚧 Bloqueos codificados"]
  C --> F["📄 Reportes + evidencia"]
  F --> G["🧑‍⚖️ Verificación distinta"]
  G --> H["✅ Cierre con hash"]
```

## Qué incluye

| Capa | Qué resuelve |
|---|---|
| Misiones | Estados, dependencias, prioridad y leases |
| Entrega | Reporte en workspace, relectura y compuerta mecánica |
| Contexto | Presupuesto, checkpoints, reanudación y perfiles |
| Cuota | Recibos, dossiers y registros para no releer todo |

## The agent operating system

By **Lucas Mateo Tabares Franco** (2026-12-10). Running a team of AI
agents day after day, we realized we had built an operating system
without planning to: a main processor that verifies and orchestrates,
cores that execute in parallel, a scheduler that dispatches, a bus that
connects everything, a process table with states, interrupts that wake
agents without burning quota, a watchdog timer that re-announces hung
processes, RAM that frees itself when work completes, a disk where the
brain lives, and a root user with exclusive permissions. Every piece
was born from a real failure, exactly like real operating systems:
nobody designs a watchdog for fun; it exists because a zombie process
stayed invisible for six hours.

| Operating system piece | House piece | Role |
|---|---|---|
| Main processor | **Muse 1** | Verifier and orchestrator. Never approves its own work: producer and verifier are always different. |
| Execution cores | **Muse 6, 7, 8, 9 and 10** | Equitable executors, no fixed specialty; context continuity only breaks ties. |
| Scheduler | **Hermes / Raquel** | Dispatcher and continuity safeguard; hands over if an agent disappears. |
| Data bus | **GemBridge on its own domain** | OAuth channel where cores claim missions, renew leases, report and submit for verification (67 tools verified live on 2026-12-10: 24 native + 43 from this companion). |
| Process table | **Mission queue** | Every mission is a process: ready, in progress, in verification, done or blocked, with shared lock and dated backups. |
| Interrupts | **Signed beacon** | Ed25519-signed signal that wakes the assigned agent when work waits, without constant polling or quota burn. |
| Watchdog timer | **Lease watchdog** | Every 5 minutes; expired leases are re-announced up to 3 times, then blocked is declared visibly. Never eternal silence. |
| CPU time slice | **Lease and heartbeat** | TTL by mission size, heartbeat with X/Y progress; delivery on an expired lease is rejected as a zombie process. |
| Verification unit | **Automatic verification without a connector** | Wake, mechanical gates first, judgment after, signed verdict, and a server registrar that closes the mission citing the verdict. Idempotent. |
| RAM | **Intermediate work folders** | Freed automatically once work completes and verifies; never the only copy, never final deliverables, always with a deletion manifest. |
| Disk / brain | **GitHub brain repository** | Succession and archive: everything useful is documented and verified by remote re-read, so the system can be rebuilt from the repo. |
| Root user | **Lucas Mateo Tabares Franco** | Exclusive permissions: spending, publishing under his name, and reserved matters stay his word alone. |

Honest state: **under observation, not perfect**. The mechanisms above
run in production and closed real verifications on their own on
2026-12-10, but no agent has yet passed a fully clean probe from claim
to delivery without a human prompt, so "automatic end to end" is not
claimed until each core passes that probe. Full map, the real failure
behind each piece, and what is still missing:
[docs/agent-operating-system.md](docs/agent-operating-system.md).

The verification and governance mechanisms behind this operating
system are packaged as a standalone toolkit:
[agent-ops-verification](https://github.com/iglm/agent-ops-verification)
— lease watchdog, signed-dictum closer, anti-stall protocol and
RAM rule, by Lucas Mateo Tabares Franco. Author's website:
https://lucasmateo.cloud

## Why

Long agent sessions lose track of *what state each piece of work is in*,
*what evidence proves it is done*, and *what is blocked on whom*. This
companion makes those three things mechanical instead of conversational:

- **Enforced transitions** — a mission moves
  `preparing → ready → in-progress → in-verification → done`
  (with `blocked` reachable from any active state). Illegal jumps are
  rejected, and `done` is terminal; reopening creates a new linked mission
  instead of mutating history.
- **Mandatory evidence** — submitting for verification requires a
  structured result (`diff`, `tests`, `risks`, `next_step`). No evidence,
  no transition.
- **Producer ≠ verifier** — completing a mission requires a `verifier`
  different from the mission owner, plus passing mechanical verification.
  Nobody approves their own work.
- **Coded blockers** — a mission cannot become `blocked` without
  `reason`, `unblocked_by`, and `advances_while_blocked`. The blocker
  inbox then shows every blocked mission, oldest first, with who unblocks
  it and what still advances meanwhile.

## Install

Not on PyPI (yet) — install from GitHub:

```bash
# Run without installing (uv)
uvx --from git+https://github.com/iglm/gembridge-companion.git gembridge-companion --help

# Or install persistently
pip install git+https://github.com/iglm/gembridge-companion.git
gembridge-companion --help
```

## Connect it to GemBridge's Local MCP Hub

GemBridge aggregates local stdio MCP servers behind its `/mcp` endpoint.
In the GemBridge console (`http://127.0.0.1:8787/ui`) go to
**MCP Hub → + Add manually → Paste JSON / JSONC** and paste an
`mcpServers` object (the standard stdio server shape GemBridge imports:
each entry has `command`, `args`, `env`, and optionally `cwd`):

```json
{
  "mcpServers": {
    "workflow-companion": {
      "command": "uvx",
      "args": [
        "--from", "git+https://github.com/iglm/gembridge-companion.git",
        "gembridge-companion",
        "--workspace", "/path/to/your/code"
      ],
      "env": {
        "GEMBRIDGE_COMPANION_HOME": "/path/to/your/code/.gembridge-companion"
      }
    }
  }
}
```

If you installed it with `pip` instead, use
`"command": "gembridge-companion"` and drop the `--from …` arguments.

Keep it in **Direct** mode (41 tools; use phase profiles to shrink further) and the tools appear to
cloud clients as `workflow-companion__workflow_mission_create`, etc.
**Catalog** mode (`mcp_hub_search` + `mcp_hub_call`) also works.

The same `mcpServers` JSON works in other MCP clients that import stdio
servers (Claude Desktop/Code, Cursor, VS Code, …), and the server can be
run standalone for testing:

```bash
gembridge-companion --state-dir ~/.gembridge-companion --workspace /path/to/your/code
# speaks newline-delimited JSON-RPC 2.0 (MCP) on stdin/stdout
```

### Configuration

| Setting | Flag | Environment | Default |
| :--- | :--- | :--- | :--- |
| State directory (persisted JSON state files, see above) | `--state-dir` | `GEMBRIDGE_COMPANION_HOME` | `~/.gembridge-companion` |
| Workspace root (confines context/checkpoint/CSV tools) | `--workspace` | `GEMBRIDGE_COMPANION_WORKSPACE` | current directory |
| Operator read-only library roots, referenced as `alias:relative/path` | — | `GEMBRIDGE_COMPANION_READ_ROOTS` (`alias=/abs/path`, comma-separated) | none |

Context, checkpoint, and CSV tools refuse paths outside the workspace
root, and context selection skips secret-looking filenames (`.env*`,
`*.pem`, `*.key`, `*credentials*`, `*secret*`, …).

## Tools

| Tool | Read-only | Purpose |
| :--- | :---: | :--- |
| `workflow_mission_templates` | ✓ | List generic templates (software + verify/research/CSV/content/handover/cold-review/apply-after-verification) with required parameters and verification checks |
| `workflow_mission_create` | | Create a `ready` mission from a template (`template` + `parameters`) or manually (`title` + `objective`); `owner` is the producer |
| `workflow_mission_list` | ✓ | Missions filtered by `batch_id`/`status`, with per-batch counts and mechanical-verification issues |
| `workflow_mission_next` | | Next `ready` mission; `claim: true` also moves it to `in-progress` |
| `workflow_mission_transition` | | Generic state-machine transition with the guards above |
| `workflow_mission_submit_verification` | | `in-progress → in-verification`; structured `result` evidence is mandatory |
| `workflow_mission_complete` | | `in-verification → done`; `verifier` must differ from the producer |
| `workflow_blocker_inbox` | ✓ | All blocked missions, oldest first (`format: "markdown"` for a brief) |
| `workflow_session_resume` | ✓ | Resume cards + opening brief from the persisted queue |
| `workflow_context_select` | ✓ | Workspace files relevant to a query, within an estimated token budget |
| `workflow_checkpoint_create` | | Snapshot files (sha256 manifest) before editing |
| `workflow_checkpoint_diff` | ✓ | Unified diff between a checkpoint and current files |
| `workflow_checkpoint_rollback` | | Restore a checkpoint (current state is snapshotted first, so rollback is reversible) |
| `workflow_csv_profile` | ✓ | CSV row/column profile with per-column empty/numeric stats |
| `workflow_privacy_guard` | ✓ | Scan for secret-looking patterns/denylist; reports file/line/rule, never the value |
| `workflow_csv_schema_validate` | ✓ | Required/numeric columns; verified-without-source and corrupt rows flagged |
| `workflow_claim_ledger_audit` | ✓ | Numbers with units in text lacking a matching claims-ledger value |
| `workflow_claims_validate` | ✓ | Claims CSV validation. The CSV header is Spanish by design: `afirmacion,valor,unidad,base,condicion,fuente_en_workspace,estado,observacion` (claim, value, unit, base, condition, source-in-workspace, status, note); `estado` is `verificada`/`verified` or `[por verificar]`/`por verificar`/`unverified`. Counts verified/unverified, flags corrupt rows and numeric claims missing unit/base/condition |
| `workflow_evidence_pack` | ✓ | sha256 + sanity checks (JSON status, CSV rows, word counts) for the exact files a verifier must audit |
| `workflow_prompt_render` | ✓ | Prompt rendered with the live tool names, so prompts never go stale. Generic mode (`role` + `objective`: producer/verifier/delegate/handover) is the default path for general work; the older chapter mode (`chapter_path`/`book_title`/`chapter_title`) exists for book-chapter batches and is not required for other missions |
| `workflow_link_integrity_check` | ✓ | Plain-text domains that are not clickable and broken relative links |
| `workflow_doi_syntax_check` | ✓ | DOI syntax validation in text, no network resolution |
| `workflow_decimal_locale_guard` | ✓ | Mixed decimal comma/point in one document, a silent dose hazard |
| `workflow_delegate_prepare` | | Zero-wait delegation: mission for a remote worker with acceptance checks, hard report byte cap and compact dispatch prompt; the host then stops |
| `workflow_delegate_status` | ✓ | Tiny poll reply (status, `wake_host`, report digest) for a deterministic watcher/cron, so the host model spends zero tokens waiting |
| `workflow_delegate_report` | | Worker's compact structured report (byte cap enforced) → `in-verification` with a cold-review prompt, or `blocked` with a coded blocker |
| `workflow_verification_pack` | ✓ | One-call pack: dependencies, typed criteria, open findings, rounds, delivery validation, attachments, evidence hashes |
| `workflow_batch_health` | ✓ | Ages, blocked age, rounds, open findings, pending dependencies, lease and stale missions |
| `workflow_attachment_manifest` | ✓ | Fail-closed image/PDF/text manifest by magic bytes (20 MiB, sha256); not ready while preview unconfirmed |
| `workflow_mission_heartbeat` | | Renew a claim lease; a live lease cannot be stolen by another actor |
| `workflow_tool_profile` | ✓ | Phase tool profile (claim 6 / production 12 / verification 10 / delegate 4 / admin 41) with schema-token estimate and saving vs all 41 tools |
| `workflow_receipt` | ✓ | Compact receipt for any payload: verdict, counts, first failures, sha256, detail path |
| `workflow_quota_invoice` | | Per-mission quota ledger: record measured/estimated entries, totals, 80% budget alert, cost per verified deliverable |
| `workflow_mission_preflight` | ✓ | Deterministic checks before waking an agent; `ready_to_wake` only when all pass and status is `ready` |
| `workflow_mission_dossier` | ✓ | One-call compiled dossier for a disposable session: objective, criteria, deliverables, dependencies, findings, phase profile, preflight, invoice, hash, token budget |
| `workflow_delta_read` | ✓ | ETag-style delta read: matching `known_etag` returns a tiny unchanged receipt; `known_line_hashes` returns only changed lines |
| `workflow_verify_incremental` | | Incremental memoized verification against a persistent hash ledger; unchanged items reuse their verdict with `needs_model=false` |
| `workflow_session_disposable` | | Disposable session lifecycle (start/check/close) with prompt-cache-ordered context: stable prefix first, volatile mission suffix last |
| `workflow_retrieval_index` | | Local TF-IDF retrieval index over workspace paragraphs; queries return cited paragraphs (path, line, score) with a stale-source warning |
| `workflow_route_phase` | ✓ | Cheapest tier allowed per task kind, sensitive veto to expensive-or-human, escalation after two failures |
| `workflow_quota_calendar` | ✓ | Spend the quota pool that expires first; each pool's reserve percent stays protected for urgent work |

### Zero-wait delegation

A host agent hands heavy work to a remote worker reached through an
authorized channel (an official provider API, or an MCP client the human
connected) with `workflow_delegate_prepare`, pastes the returned
dispatch prompt into that worker's chat, and stops. While the worker
runs, a deterministic watcher (cron/script/human) polls
`workflow_delegate_status` — a few hundred bytes — and wakes the host
only on `in-verification` or `blocked`. The worker answers through
`workflow_delegate_report` under a hard byte cap (default 4 KiB), so
the host reads a verdict, not a transcript, and a different verifier
reviews cold against the acceptance checks. Honesty note: polling from
inside a model session still costs that model a tool call; the
zero-token property holds when the waiting happens outside the model,
which is the pattern this protocol is shaped for. Implemented
clean-room for this companion (MIT, zero dependencies).

Provider boundary: delegation never means automating a consumer web UI,
sharing sessions/cookies/keys, rotating accounts to dodge limits, or
evading provider filters. See
[docs/provider-policy-boundary.md](docs/provider-policy-boundary.md).

## Delivery protocol: reports live in the workspace

A chat reply is not a deliverable. Every agent connected to the
workspace saves its full report as Markdown inside the workspace
(e.g. `reports/<mission-id>/REPORT-<agent>-<YYYY-MM-DD>.md`),
registers it in the companion leaving the mission `in-verification`,
and answers the human with the exact path, the mission ID, and a
one-line verdict — so the next agent reads the evidence directly.
The companion enforces it mechanically: deliverables are declared at
mission creation (default report path above) and submit-verification
is rejected until they exist in the workspace and pass deterministic
validators, with results attached as `delivery_validation`
instead of the human relaying copy-paste between chats. The rule is
taught in the connection prompt itself, repeated with a concrete
path in every mission prompt, and enforced by a verifier checklist
(producer ≠ verifier, figures sourced or `[to verify]`, no secret
values anywhere). Full protocol, copy-paste connection prompt
template, mission clause, and checklist:
[docs/agent-delivery-protocol.md](docs/agent-delivery-protocol.md).

## Sequence, rework, criteria, attachments (v0.3.0)

Missions may declare `dependencies` (a dependent mission cannot start or
finish until each dependency is `done` by a different verifier),
typed `acceptance_criteria` evaluated mechanically at completion
(`file_exists`, `report_sections_present`, `csv_schema_ok`,
`claims_unverified_max`, `privacy_clean`, `links_ok`,
`evidence_hashes_match`, `manual` with verifier note), and
`attachments` validated fail-closed. Rejection
(`in-verification → in-progress`) requires a verifier different from
the producer plus structured `findings` (severity, location, expected,
found, correction); rounds and open findings are tracked, and evidence
changed after delivery blocks completion until resubmission. Claims are
claim-ledger friendly: optional `claim_id` must stay consistent, and a
verified claim whose source looks like a workspace path must exist
there (preserved source). `operation_id` makes transitions idempotent,
`expected_revision` prevents lost updates, every transition is
appended to a transition log with actor and report hash, and claim
leases with heartbeat mark stale work in `workflow_batch_health`.
Operator-configured read-only roots
(`GEMBRIDGE_COMPANION_READ_ROOTS=lib=/abs/path`) are referenced by
alias (`lib:relative/path`) for reading libraries that must never be
written or rolled back. `workflow_prompt_render` also renders generic
role prompts (producer/verifier/delegate/handover) with interpolated
values delimited as data, not instructions. Unknown tool arguments
are rejected with the allowed list. Queue schema is version 2;
version 0/1 queues migrate on load.

## Example flow

```jsonc
// 1. Create work from a generic template
workflow_mission_create {
  "mission_id": "M1", "batch_id": "sprint-1", "template": "fix-bug",
  "parameters": {"bug_ref": "#42", "area": "auth"}, "owner": "agent-a"
}
// 2. Claim the next ready mission
workflow_mission_next {"batch_id": "sprint-1", "claim": true}
// 3. Blocked? Say who unblocks it and what still advances
workflow_mission_transition {
  "mission_id": "M1", "batch_id": "sprint-1", "target_status": "blocked",
  "blocker": {"reason": "waiting on upstream API key",
              "unblocked_by": "upstream team",
              "advances_while_blocked": ["write regression test"]}
}
// …or deliver: first write the declared report deliverable into the
// workspace (default path reports/<mission-id>/REPORT-<owner>-<YYYY-MM-DD>.md,
// with verdict/evidence/risks/next-step sections). The delivery gate
// rejects submit-verification until that file exists and validates —
// a chat reply alone does not count as delivered.
// Then submit with evidence, and a *different* verifier completes it:
workflow_mission_submit_verification {
  "mission_id": "M1", "batch_id": "sprint-1",
  "result": {"diff": ["src/auth.py: null check"],
             "tests": ["unittest: 12 passed"],
             "risks": ["none known"], "next_step": "ship it"}
}
workflow_mission_complete {
  "mission_id": "M1", "batch_id": "sprint-1", "verifier": "agent-b"
}
// Any time: what is stuck, and where did we leave off?
workflow_blocker_inbox {"format": "markdown"}
workflow_session_resume {}
```

## Relationship to GemBridge

This layer was first proposed as a contribution to GemBridge itself in
[mingzi206-gh/GemBridge#3](https://github.com/mingzi206-gh/GemBridge/pull/3).
The maintainer liked the mission queue and blocker inbox but could not
merge a whole branch that was not wired into GemBridge's `/mcp`, `/v1/*`,
`/ui`, and packaging, and suggested exactly this shape instead: an
independent stdio MCP companion connected through the Local MCP Hub.
This repository is that companion. Small, focused pieces may still be
proposed upstream separately after an RFC; until then, everything here
works without touching GemBridge.

## Development

```bash
pip install -e .
python -m unittest discover -s tests -v
```

Layout: `src/gembridge_companion/` contains `mission_queue/`
(state machine + generic templates), `blocker_inbox/`, `context_tools/`
(selector, checkpoint diff/rollback, session resume, CSV),
`quality_tools.py` (privacy guard, CSV schema, claim audit),
`batch_tools.py` (claims validation, evidence pack, prompt render),
`delegate_tools.py`, `inspector_tools.py`, `features.py` (criteria,
dependencies, findings, attachments), `quota_tools.py` (phase profiles,
invoice, receipts), `p1_tools.py` (delta reads, incremental
verification, disposable sessions, retrieval index, routing, quota
calendar), and `server.py` (the stdio MCP transport + tool layer).

## Quota saving (P0 in v0.4.0, P1 in v0.5.0)

Phase tool profiles (`workflow_tool_profile`, `tools/list` with `phase`),
per-mission quota invoice with 80% budget alert
(`workflow_quota_invoice`), compact receipts (`workflow_receipt`),
one-call compiled dossier for disposable sessions
(`workflow_mission_dossier`) and deterministic preflight before waking
an agent (`workflow_mission_preflight`), incremental memoized
verification (`workflow_verify_incremental`), disposable sessions with
prompt-cache-ordered context (`workflow_session_disposable`), ETag delta
reads (`workflow_delta_read`), a local TF-IDF retrieval index
(`workflow_retrieval_index`), routing by phase (`workflow_route_phase`),
a quota calendar (`workflow_quota_calendar`) and terse schemas
(`tools/list` with `detail="terse"`). See [docs/quota-saving.md](docs/quota-saving.md).

## Guides

- [Agent operating system](docs/agent-operating-system.md) — the full OS map: processor, cores, scheduler, bus, process table, interrupts, watchdog, RAM, disk and root, each piece tied to the real failure that created it.
- [Connecting clients](docs/connecting-clients.md) — public hostname, pairing-code handling, harmless probe, tool-count formula.
- [Agent delivery protocol](docs/agent-delivery-protocol.md) — reports live in the workspace.
- [Lifecycle and blockers](docs/lifecycle-and-blockers.md)
- [Cold review](docs/cold-review.md)
- [Handover](docs/handover.md)
- [Claims guide](docs/claims-guide.md)
- [Quota saving](docs/quota-saving.md) — the seven taxes every mission pays, tools per phase, compiled dossier, short receipts, verify only the delta.
- [Privacy boundary](docs/privacy-boundary.md)
- [Five-minute example](docs/five-minute-example.md)

## 🔀 Flujos de trabajo

Estos tres diagramas describen cómo se mueve una misión dentro de
`gembridge-companion`: qué piezas participan, cómo entra el trabajo desde un
cliente y cómo se comprueba antes de cerrarlo. La regla central es sencilla y
no se negocia: quien produce una entrega no es quien la aprueba.

### 1. Arquitectura

El cliente de IA no habla directamente con los archivos ni con la cola: pasa
por el hub MCP de GemBridge, y el companion aporta las piezas de continuidad
(cola, bloqueos, contexto y compuerta de entrega) sobre ese canal.

```mermaid
flowchart TD
  Cliente["🤖 Cliente IA<br/>(Muse, Gemini u otro)"]
  Hub["🌉 GemBridge<br/>Local MCP Hub"]
  Companion["🧩 gembridge-companion<br/>servidor MCP sin dependencias"]
  Cola["📋 Cola de misiones<br/>estados y leases"]
  Bloqueos["🚧 Bandeja de bloqueos<br/>códigos B-*"]
  Contexto["🧠 Contexto y cuota<br/>checkpoints y recibos"]
  Entrega["📄 Reportes en workspace<br/>evidencia estructurada"]
  Cliente --> Hub
  Hub --> Companion
  Companion --> Cola
  Companion --> Bloqueos
  Companion --> Contexto
  Companion --> Entrega
```

### 2. Flujo de trabajo y uso

El recorrido normal de una misión es: el cliente reclama trabajo, el hub lo
entrega a las herramientas del companion, el agente ejecuta con lease vigente
y al final deja un reporte en el workspace, no solo un mensaje en el chat.

```mermaid
flowchart LR
  A["1️⃣ Cliente reclama<br/>una misión lista"] --> B["2️⃣ Hub MCP<br/>enruta la llamada"]
  B --> C["3️⃣ Herramientas<br/>claim · heartbeat · avance X/Y"]
  C --> D["4️⃣ Ejecución<br/>con lease vigente"]
  D --> E{"¿Bloqueo?"}
  E -->|"Sí"| F["🚧 Bloqueo codificado<br/>visible, sin silencio"]
  F --> C
  E -->|"No"| G["5️⃣ Reporte en workspace<br/>diff · pruebas · riesgos"]
  G --> H["6️⃣ En verificación<br/>espera dictamen"]
```

### 3. Verificación y calidad

La entrega pasa primero por compuertas mecánicas (evidencia completa, lease
vigente, hash del reporte) y después por el juicio de un verificador distinto
del productor. Si algo falla, vuelve como corrección concreta, no como cierre
disfrazado; la CI del repositorio respalda el código que sostiene todo esto.

```mermaid
flowchart TD
  Prod["🛠️ Productor entrega<br/>reporte + evidencia"] --> Hash["🔐 Hash y relectura<br/>del reporte en workspace"]
  Hash --> Mec{"¿Compuerta mecánica<br/>en verde?"}
  Mec -->|"No"| Corr["↩️ Corrección pedida<br/>con motivo concreto"]
  Corr --> Prod
  Mec -->|"Sí"| Verif["🧑‍⚖️ Verificador distinto<br/>revisa contra la fuente"]
  Verif --> Dict{"¿Dictamen<br/>aprobado?"}
  Dict -->|"No"| Corr
  Dict -->|"Sí"| Cierre["✅ Cierre con hash<br/>cierre registrado e idempotente"]
  CI["🤖 CI en GitHub Actions<br/>pruebas en cada cambio"] -.->|"respalda"| Hash
```

Más detalle del sistema completo en
[docs/agent-operating-system.md](docs/agent-operating-system.md).

## License

[MIT](LICENSE). GemBridge is MIT-licensed by mingzi206-gh; this companion
is an independent MIT-licensed project and is not affiliated with
GemBridge or its author.
