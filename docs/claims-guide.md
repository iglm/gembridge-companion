# Claims Guide

How to state what the companion service does, has, and achieved —
accurately enough that a reader can act on the statement without
being misled. Most operational harm from documentation comes not from
errors of fact but from claims that were true once, somewhere, under
conditions that no longer hold.


> **Scope — read this first.** This companion is a **stdio MCP server**: it
> has no HTTPS endpoint, no public hostname, no TLS certificate and no
> pairing code of its own. Where this guide mentions HTTPS, hostnames,
> certificates or pairing, that is the **host/gateway in front of it**
> (for example GemBridge, which exposes the companion to remote clients
> after you attach it through GemBridge's **Local MCP Hub**). If you run
> the companion directly from a local stdio MCP client, skip the
> hostname/certificate/pairing steps entirely — there is nothing to pair.

All tool counts in the examples below (24, 20 + 5 − 1, …) are
**invented illustrative numbers**, chosen so the arithmetic is easy to
check. They are not measurements of this companion, which exposes 41
tools at v0.5.0 before any host baseline is added.

## The three kinds of claim

Every capability statement is one of these. Know which kind you are
writing, and write it so the reader knows too.

| Kind | Meaning | Phrasing |
| --- | --- | --- |
| Observed | Seen in a live check, in this session, under stated conditions | "At 14:05 the client listed 24 unique tools." |
| Intended | Designed or configured to behave this way; not just observed | "The configuration enables 24 tools." |
| Unverified | Believed, remembered, or reported by someone else | "Reported as 24 tools; not re-checked today." |

Rules:

- **Never upgrade a claim silently.** An intended count does not become
  an observed count by being repeated. Only a check upgrades it, and
  the check gets a date and time.
- **Observed claims expire.** "The probe passed" was true when run.
  After a restart, a configuration change, or a long interval, it is
  history, not current state. Re-run before relying on it.
- **Unverified is a label, not a shame.** Marking a claim unverified
  protects the reader and the author. Omitting the label is the
  problem, not the uncertainty.

## Counts

- Derive counts from a live listing; show the formula inputs when the
  count matters (see [connecting-clients.md](connecting-clients.md)).
- Count unique names, and say so. "24 entries, 23 unique names" is a
  different fact from "24 tools".
- A count without a time is a claim about all times. Attach the time.

Bad: "The service provides 24 tools."
Good: "At 14:05, from the paired client, the listing contained 24
unique tool names, matching the formula (20 baseline + 5 companion
− 1 overlap − 0 disabled)."

## Capabilities

- Claim the capability you exercised, at the scope you exercised it.
  A probe that lists tools proves listing works; it does not prove
  every tool works.
- Distinguish "supports" (the code path exists), "is configured for"
  (this deployment enables it), and "was used successfully" (observed
  end to end). Readers act differently on each.
- Negative claims need the same care as positive ones. "No tool can
  delete data" requires checking the tool list and the permissions,
  not just intending it. If the check was partial, say what was
  checked: "none of the 24 listed tools is a delete operation;
  server-side permissions were not reviewed."

## Results and outcomes

- Report the outcome that was observed, including partial success.
  "7 of 9 items processed; 2 failed with <exact error>" is a result.
  "Processed the items" is a hope.
- A started task is not a finished task. "Queued", "running", and
  "submitted" are states, not outcomes; do not report them as done.
- If verification is pending, the claim is "produced, awaiting
  verification" — even if the author is confident. Confidence is not
  verification, and self-approval is not review. See
  [cold-review.md](cold-review.md).

## Identifiers, dates, and quotations

- Copy identifiers — hostnames, paths, version strings, error text —
  character for character from their source. A retyped identifier is a
  new, untested identifier.
- Dates include the year and, where the time of day matters, the time
  zone. "Yesterday" is not a date in a record that will be read next
  month.
- Quote errors exactly, then interpret them separately. Interpretation
  mixed into the quotation destroys the evidence.

## Correcting a claim

When a claim turns out wrong:

1. Correct it where it was made, visibly — do not silently edit
   history that others may have acted on.
2. State what was wrong, what is now known, and how it was verified.
3. Check what depended on the wrong claim (decisions, counts,
   downstream documents) and flag those for re-checking.

A prompt, visible correction preserves trust. A quiet edit spends it.

## Quick self-check before publishing a claim

- [ ] Which kind is this: observed, intended, or unverified?
- [ ] If observed: when, from where, under what conditions?
- [ ] If a count: derived how, unique names, formula shown?
- [ ] If a capability: exercised, or only configured?
- [ ] Could a reader act on this and be misled if conditions changed
      since the check? If so, add the condition or the date.

## The claims CSV schema (Spanish headers, by design)

`workflow_claims_validate` validates a claims ledger whose header row
is Spanish. This is intentional and stable — do not translate the
headers, or validation will report missing columns:

```text
afirmacion,valor,unidad,base,condicion,fuente_en_workspace,estado,observacion
```

| Column | Meaning | Rule |
| --- | --- | --- |
| `afirmacion` | the claim | must not be empty |
| `valor` | numeric value (ranges/text allowed) | `NA`/`null`/… only when the row is unverified **and** cites a coded blocker such as `B-DATA` |
| `unidad` | unit | required whenever `valor` is present |
| `base` | base/denominator the value refers to | required whenever `valor` is present |
| `condicion` | condition under which the value holds | required whenever `valor` is present |
| `fuente_en_workspace` | source, as a workspace path or URL | required for verified rows; a path-like source must exist in the workspace |
| `estado` | status | `verificada` or `verified`; or `[por verificar]`, `por verificar` or `unverified`. Anything else is an `unknown_status` error |
| `observacion` | free-text note | optional; an optional `claim_id` column, if present, must keep one consistent value+unit |

Rows with extra unquoted commas are flagged as corrupt
(`extra_fields_unquoted_commas`) rather than silently shifted.
