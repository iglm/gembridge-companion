# Cold Review

A cold review is an independent check by someone who did not build the
change, performed against the evidence — not against the author's
summary of the evidence. Its purpose is to catch the gap between what
is claimed and what is true, while fixing that gap is still cheap.


> **Scope — read this first.** This companion is a **stdio MCP server**: it
> has no HTTPS endpoint, no public hostname, no TLS certificate and no
> pairing code of its own. Where this guide mentions HTTPS, hostnames,
> certificates or pairing, that is the **host/gateway in front of it**
> (for example GemBridge, which exposes the companion to remote clients
> after you attach it through GemBridge's **Local MCP Hub**). If you run
> the companion directly from a local stdio MCP client, skip the
> hostname/certificate/pairing steps entirely — there is nothing to pair.

## Principles

- **The producer does not approve their own work.** The reviewer must
  be a different person (or a separately tasked agent) from the author.
- **Review the artifact, not the report.** Open the actual files, run
  the actual probe, read the actual listing. A summary can be
  internally consistent and still wrong.
- **Read-only by default.** A review observes and reports. It does not
  fix, apply, publish, or connect anything. Fixes are a separate step,
  owned by the author, after the verdict.
- **Verdict first, detail after.** Every review ends in exactly one
  verdict, stated up front, so the reader knows whether to proceed
  before reading the reasoning.

## Verdicts

| Verdict | Meaning |
| --- | --- |
| `approve` | Claims match evidence; safe to apply or publish as scoped |
| `fix before applying` | Direction is sound, but specific defects must be corrected and re-checked first |
| `reject` | The change is wrong in approach, scope, or boundary; do not apply |
| `cannot verify` | Evidence needed for a verdict is unavailable; say exactly what is missing |

`cannot verify` is an honest verdict, not a failure. It is far better
than an `approve` resting on material the reviewer could not open.

Verdict vocabulary is shared with the delivery protocol
([agent-delivery-protocol.md](agent-delivery-protocol.md)), whose
report template uses `fit / minor fixes / fix before applying /
not fit`. They are the same scale, spelled two ways:

| Cold review | Delivery-protocol report | Meaning |
| --- | --- | --- |
| `approve` | `fit` | proceed as scoped |
| `approve` with listed minor corrections | `minor fixes` | proceed once the listed minors are applied; no re-review of the whole |
| `fix before applying` | `fix before applying` | correct the named defects, then focused re-review |
| `reject` | `not fit` | do not apply; wrong approach, scope or boundary |
| `cannot verify` | *(no equivalent — say so explicitly)* | evidence missing; never downgrade this to `minor fixes` |

Use one spelling per document and, when quoting the other, give the
equivalent in parentheses so nobody has to guess the mapping.

## Checklist

### Scope and claims

- [ ] The stated scope matches what the artifact actually does — no
      silent extras, no missing promised parts.
- [ ] Every capability claim is phrased as observed, intended, or
      unverified, per [claims-guide.md](claims-guide.md).
- [ ] Counts (tools, files, records) were derived from a live listing
      or the artifact itself, and the arithmetic checks out.
- [ ] Dates, versions, and identifiers are copied exactly from their
      source, not retyped from memory.

### Connectivity (when applicable)

- [ ] Host/gateway public hostname resolves externally; certificate
      matches the hostname and is in date. (The companion itself is
      stdio — no hostname, certificate or pairing of its own.)
- [ ] Pairing with the host/gateway was done with an on-screen code,
      and no code appears in any log, note, or document produced
      along the way.
- [ ] The innocuous probe was run after pairing and its result
      recorded with a time. For this companion the probe is
      `tools/list` plus `workflow_mission_templates` (read-only);
      there is no status/version/echo tool to call.
- [ ] Tool count satisfies the formula in
      [connecting-clients.md](connecting-clients.md), counted as unique
      names from the client's view.

### Privacy and safety

- [ ] Nothing crossed the boundary that
      [privacy-boundary.md](privacy-boundary.md) forbids: no secrets,
      no unrelated personal data, no private paths or identifiers.
- [ ] New data access is the minimum the task needs, and is named
      explicitly rather than implied.
- [ ] No boundary was weakened as a workaround (certificate checks,
      pairing rules, access scope).
- [ ] Destructive or irreversible steps, if any, are listed, scoped,
      and separately approved.

### Quality of the work itself

- [ ] The artifact works when exercised, not only when read. Run the
      example; follow the instructions as written, literally.
- [ ] Instructions are followable by someone without the author's
      context: placeholders defined, order correct, no step silently
      assumed.
- [ ] Errors encountered during review are reported with their exact
      text, not paraphrased away.
- [ ] Placeholder or sample data is clearly marked as such and cannot
      be mistaken for real data.

## Writing the review

```text
verdict:    <approve | fix before applying | reject | cannot verify>
reviewed:   <artifact and version/commit/date reviewed>
reviewer:   <who reviewed; confirm independence from the author>
evidence:   <what was opened, run, or listed — concretely>
findings:
  - <severity> <finding, with location and evidence>
  - ...
required:   <for "fix before applying": the exact corrections needed>
not-checked: <anything in scope that could not be examined, and why>
```

- **Severity** distinguishes "must fix" from "consider". A review that
  marks everything critical teaches authors to ignore it.
- **Findings cite locations.** File and line, tool name, timestamp —
  whatever lets the author find the issue without asking.
- **Praise is optional; precision is not.** "Looks good" is not a
  finding. "Count verified: 24 unique names listed, formula gives 24"
  (24 is an invented illustrative number here, not a real count;
  this companion exposes 41 tools at v0.5.0 before any host baseline)
  is.

## After the verdict

- `approve` — the author may proceed within the reviewed scope.
  Expanding the scope afterwards needs a new review of the expansion.
- `fix before applying` — the author fixes the listed items; the
  reviewer re-checks those items (a focused re-review, not a full
  repeat, unless the fixes touched more).
- `reject` — stop. Record why, so the same approach is not retried
  unchanged.
- `cannot verify` — obtain the missing evidence or narrow the claim
  to what can be verified, then review again.
