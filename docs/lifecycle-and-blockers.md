# Lifecycle and Blockers

How a companion deployment moves from idea to retirement, and how
blockers are recorded so work stops honestly instead of silently.


> **Scope — read this first.** This companion is a **stdio MCP server**: it
> has no HTTPS endpoint, no public hostname, no TLS certificate and no
> pairing code of its own. Where this guide mentions HTTPS, hostnames,
> certificates or pairing, that is the **host/gateway in front of it**
> (for example GemBridge, which exposes the companion to remote clients
> after you attach it through GemBridge's **Local MCP Hub**). If you run
> the companion directly from a local stdio MCP client, skip the
> hostname/certificate/pairing steps entirely — there is nothing to pair.

## Two different state machines — do not confuse them

This document is about the **deployment lifecycle** (is this
installation/change trusted for real work yet?). That is a different
state machine from a **mission's status** inside the companion
(`preparing → ready → in-progress → in-verification → done`, with
`blocked` reachable from any active mission state), which the
companion enforces mechanically. A deployment can be `in-use` while
individual missions are `blocked`, and a mission reaching `done` says
nothing about the deployment lifecycle. The word `blocked` appears in
both; always say which machine you mean.

## Lifecycle states

A deployment (or a significant change to one) is always in exactly one
state. The state is written down where the team looks for status, and
it changes only when its exit criteria are met — not when someone
intends to meet them.

| State | Meaning | Exit criteria |
| --- | --- | --- |
| `draft` | Being designed or written; nothing running | Design reviewed; scope and privacy boundary stated |
| `staged` | Running somewhere non-production, or built but not connected | Innocuous probe passes in the staged environment |
| `paired` | At least one real client connected successfully | Probe passes from the client; tool count verified by formula |
| `verified` | Independently checked against its claims | Cold review verdict is "approve" — equivalently "fit" in delivery-protocol spelling (see [cold-review.md](cold-review.md)) |
| `in-use` | Relied on for real work | — (steady state; changes re-enter at `staged`) |
| `paused` | Deliberately stopped, expected to resume | Resume decision recorded with a reason |
| `blocked` | Cannot proceed; waiting on something external | Blocker cleared and recorded as cleared |
| `retired` | Permanently withdrawn | Clients disconnected, pairings revoked, data handled per retention rules |

Rules:

- **No skipping.** A change does not go from `draft` to `in-use`
  because it "looked fine". The probe and the count check are cheap;
  run them.
- **Changes re-enter the lifecycle.** A tool added to an `in-use`
  deployment is itself `staged` until probed and counted. The rest of
  the deployment stays `in-use`; the change does not inherit trust it
  has not earned.
- **State is a claim.** Writing `verified` asserts that a cold review
  happened. Writing `in-use` asserts real work depends on it. Do not
  write a state that is merely hoped for. See
  [claims-guide.md](claims-guide.md).
- **Paused is not blocked.** `paused` is a decision; `blocked` is a
  fact. Recording a decision as a blocker hides who decided, and
  recording a blocker as a pause hides what is needed.

## Blockers

A blocker is anything that prevents the next lifecycle transition and
cannot be resolved by the person doing the work, with the access they
already have, in the current session.

### Recording a blocker

Each blocker entry contains:

```text
id:        <short stable identifier>
since:     <date first observed>
state:     blocked (or the state it is holding)
waiting-on: <person, approval, access, upstream fix, or decision>
evidence:  <exact error, message, or observation — not a summary of it>
impact:    <what cannot happen until this clears>
next-step: <the single next action, and who owns it>
```

- **Evidence, not vibes.** "Connection failed" is not evidence. The
  exact error text, the hostname used, and the time are evidence.
- **Name the wait.** "Waiting on approval" is incomplete; waiting on
  whose approval, requested when, through which channel, is complete.
- **One next step.** If there are three next steps, there are probably
  three blockers. Split them.

### Working while blocked

- Do the unblocked parts. A blocked deployment step does not block
  documentation, review of other changes, or preparation that does
  not depend on the blocked item.
- Do not work around a blocker by weakening a boundary: no disabling
  certificate verification, no sharing pairing codes through chat, no
  widening data access "temporarily". A workaround that breaks the
  privacy boundary converts a delay into an incident. See
  [privacy-boundary.md](privacy-boundary.md).
- Re-check the blocker when its stated condition changes, not on a
  hopeful schedule. If the wait was "approval", the trigger is the
  approval arriving.
- Escalate with the record, not with urgency. Send the blocker entry:
  evidence, impact, and the decision or access needed. "Still stuck"
  without the record forces the reader to reconstruct it.

### Clearing a blocker

1. Verify the clearing condition actually happened (approval received,
   access granted, upstream fixed) — do not infer it from silence.
2. Re-run the step that was blocked, including the innocuous probe if
   the blockage touched connectivity.
3. Mark the entry cleared with the date and how it was verified.
   Keep the entry; the history of what blocked, and for how long, is
   operational knowledge.
4. Advance the lifecycle state only after the re-run passes.

### Common blocker categories

| Category | Example | Typical owner of the next step |
| --- | --- | --- |
| Approval | Publishing, connecting a new account, spending | The approver named in the record |
| Access | Missing credential, permission, or network route | Whoever administers that system |
| Upstream | Client or primary server lacks a needed capability | Upstream maintainer; locally, a design change |
| Verification | Cold review verdict is "fix before applying" | The author of the change |
| Data | Source material unavailable or unreadable | Whoever controls the source |
| Decision | Two acceptable options, no criterion to choose | The decision-maker named in the record |

If a blocker fits no category, write it plainly anyway. The category
is for sorting; the record is for acting.
