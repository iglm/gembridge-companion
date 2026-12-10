# Agent delivery protocol: reports live in the workspace

A chat reply is not a deliverable. When several agents share one
GemBridge workspace — a host agent, a remote web worker, a verifier —
the work product has to live where the *next* agent can read it, not
inside the chat history of the agent that produced it. Otherwise the
human becomes a copy-paste relay between chats, and the evidence trail
breaks.

This document is the generic protocol this companion is built around.
It is deliberately platform-neutral: it works the same whether the
connected client is a desktop agent, a web chat with a custom MCP
connector, or a CLI agent.

## The rule

Every agent connected to the workspace follows the same delivery rule,
taught at connection time (see the prompt template below), not
re-explained per mission:

1. **Write the full report into the workspace.** A Markdown file in a
   folder named after the mission, for example
   `reports/<mission-id>/REPORT-<agent>-<YYYY-MM-DD>.md`. Verdict,
   evidence, tool results as returned, discrepancies, risks, blockers,
   and the next step. A summary in chat plus the full report in the
   workspace — never the full report only in chat.
2. **Register it in the companion.** Submit the mission for
   verification with structured evidence (`diff`, `tests`, `risks`,
   `next_step`) and the exact report path, and leave it
   `in-verification`. The producer never marks their own mission
   `done`; a different verifier completes it.
3. **Answer the human with the path and the mission ID.** One short
   message: where the report is, what state the mission is in, and the
   verdict in one line. The human should never have to copy a report
   from one chat into another for a second agent to read it.
4. **Read-only is not an excuse.** A verification mission that changes
   nothing still produces a report file. "I only read" explains why
   there is no diff; it does not replace the deliverable.
5. **No secrets in the workspace.** Reports carry file/line/rule for
   anything secret-looking, never the value. Credentials, tokens, and
   pairing codes never go into reports, mission evidence, or chat.

If a delivery arrives only as chat text, it is returned with one
instruction: save it in the workspace and register the path. That is a
mechanical fix, not a re-do of the work.

## The gate is mechanical, not prose

Since **v0.2.0** (the delivery-gate release), the companion enforces
this rule in code instead of trusting agents to remember it:

- **Deliverables are declared at mission creation.** By default every
  mission gets a report deliverable at
  `reports/<mission-id>/REPORT-<owner>-<YYYY-MM-DD>.md`; callers may
  declare more (`deliverables: [{path, kind, required_sections?,
  sha256?}]` with kind `report|csv|json|file`). An empty list is
  rejected, and a report deliverable is always present.
- **Submit-verification is gated.** `workflow_mission_submit_verification`,
  a transition to `in-verification`, and `workflow_delegate_report`
  all reject the submission when a declared deliverable is missing,
  empty, escapes the workspace, lacks the minimum report sections
  (verdict, evidence, risks, next step — English or Spanish), or
  mismatches a declared sha256. The mission stays in progress; the
  error names exactly what to fix.
- **Validators run by the machine.** CSV deliverables run claims or
  schema validation, JSON must parse, and every deliverable passes the
  privacy guard. Results are attached to the mission as
  `delivery_validation` with per-file sha256 — attached by the
  companion, never summarized by the producer.
- **Numeric nulls must be declared.** `NA` in a numeric CSV column is
  an error unless the row is marked unverified and cites a coded
  blocker (for example `B-DATA`). Silence is not a null.
- Missions created before declared deliverables keep working; their
  validation record is marked `legacy`.

## What a report contains

```markdown
# <Mission title> — report by <agent>

- Mission: <mission-id> (batch <batch-id>)
- Date: <YYYY-MM-DD>
- Verdict: fit / minor fixes / fix before applying / not fit
  (same scale as cold review: fit = approve, minor fixes = approve
  with listed minor corrections, fix before applying = fix before
  applying, not fit = reject; "cannot verify" has no equivalent here
  and must be stated explicitly — see cold-review.md)

## Evidence
- Files read or changed, with paths.
- Tool results, quoted as returned (counts, failures, warnings).
- Figures with their source, or marked [to verify] when unsourced.

## Discrepancies
- Claim vs. source, with file and line/section for each mismatch.

## Risks and blockers
- Coded blockers (reason / unblocked by / what still advances).

## Next step
- The smallest concrete action, and who owns it.
```

## Connection prompt template

Teach the rule in the same message that asks an agent to connect, so
every newly connected client starts with the delivery contract already
in force. Replace the placeholders; keep the prompt as one standalone
message so it can be copied in one tap.

```text
Connect this account as a custom remote MCP connector to GemBridge,
using https://<your-gembridge-host>/mcp as the canonical OAuth
resource. Use the client's secure connection flow, with dynamic
client registration if available and the minimum necessary scope.
Do not ask me for keys, tokens, or codes in chat: present the secure
connection link so I can approve the OAuth sign-in once. If the
authorization page asks for a one-time pairing code, I will type it
on that page myself; never ask me to paste it here.

Standing delivery rule for every mission you run through GemBridge,
starting now: always save your full report as Markdown inside the
GemBridge workspace (for example
reports/<mission-id>/REPORT-<agent>-<YYYY-MM-DD>.md) with verdict,
evidence, tool results as returned, discrepancies, risks, and next
step; register it in the companion and leave the mission
in-verification without marking it complete (the producer does not
approve their own work); and answer me with the exact report path,
the mission ID, and a one-line verdict. A report that exists only in
this chat does not count as delivered, because another agent must be
able to read it directly from the workspace. Never write secrets,
tokens, or pairing codes into the workspace or this chat.

After connecting, run only a harmless read-only probe: `tools/list`
plus `workflow_mission_templates` (or `workflow_mission_list`) —
the companion has no status, version or echo tool, so do not probe
for one — without creating, modifying, completing, or publishing
anything.
Report the total tool count, how many are native and how many come
from the companion, and the result of the read call.
```

Notes on the probe: the authorization page may show only the native
tool count in its header; the companion tools appear in the client's
full tool list after connection. A mismatch between the header count
and the total is expected, not an error. If the client rejects the
host (for example a borrowed wildcard-DNS hostname that resolves to a
non-public address in its validator), use a public hostname you
control with a valid certificate, and keep the old endpoint alive
until existing clients have moved.

## Mission prompt clause

Every mission prompt repeats the concrete version of the rule, with
the path filled in:

```text
Save your full report at reports/<mission-id>/REPORT-<agent>-<YYYY-MM-DD>.md
in the GemBridge workspace, register it in the companion, leave the
mission in-verification, and reply with the exact path, the mission
ID, and a one-line verdict. Chat-only delivery does not count.
```

Connection teaches the rule; each mission pins it to a concrete path.

## Verifier checklist

Before completing a mission, the verifier (never the producer) checks:

- [ ] The report file exists at the registered path and is complete:
      verdict, evidence, tool results, discrepancies, risks, next step.
- [ ] Every figure in the report has a source in the workspace or is
      marked `[to verify]`.
- [ ] Tool results are quoted as returned, including failures — not
      summarized into "all good".
- [ ] Blockers are coded: reason, unblocked by, what still advances.
- [ ] No secret values, tokens, or pairing codes anywhere in the
      report or the mission evidence.
- [ ] Nothing was published, sent, or changed outside the mission's
      stated scope.

Only then does `workflow_mission_complete` run, with a `verifier`
different from the producer.

## Declarative objectives and beacon refs

Mission objectives are queue records (data), not instructions to the
reader. Write them declaratively — goal, scope, deliverables and
constraints — never as second-person commands. Imperative objective text
inside tool output trips prompt-injection checks in agent clients and can
stop a legitimate claim; `workflow_mission_create` returns
`objective_warnings` when it detects that style.

A signed beacon entry carries only `mission_ref`, defined as
`sha256("mission_id|batch_id")` truncated to 32 hex characters. Every
mission returned by the companion includes the same `mission_ref`, so a
woken agent matches beacon to mission mechanically. The claim rule is
FIFO: `workflow_mission_next` with `claim=true` and `owner` (or
`assignee_ref`) claims the oldest ready mission for that assignee only.
Optional tools (dossier, quota invoice) never block a claim: if a client
registry is stale and they are missing, note it in the report and proceed;
a premortem is a written report section, not a tool.
