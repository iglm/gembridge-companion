# Privacy Boundary

The companion service exists to give a connected client useful tools.
Every tool call is data crossing a boundary: from the operator's
environment to the client, and from the client back. This document
defines what may cross, what may cross only under conditions, and what
never crosses. When in doubt, the boundary wins over convenience; a
task can be re-run, but disclosed data cannot be undisclosed.


> **Scope — read this first.** This companion is a **stdio MCP server**: it
> has no HTTPS endpoint, no public hostname, no TLS certificate and no
> pairing code of its own. Where this guide mentions HTTPS, hostnames,
> certificates or pairing, that is the **host/gateway in front of it**
> (for example GemBridge, which exposes the companion to remote clients
> after you attach it through GemBridge's **Local MCP Hub**). If you run
> the companion directly from a local stdio MCP client, skip the
> hostname/certificate/pairing steps entirely — there is nothing to pair.

## Principles

- **Minimum necessary.** A tool receives and returns only what the
  task requires. Broad access "in case it is useful" is not a
  requirement.
- **Named, not implied.** Each category of data the companion can
  reach is listed explicitly in the deployment record. Access that is
  not listed is not granted, even if it is technically reachable.
- **Fenced workspace.** The companion operates inside a defined
  workspace or data scope. Paths, accounts, and datasets outside the
  fence are out of bounds even if the underlying process could read
  them.
- **The client is another party.** Treat data sent to a connected
  client as disclosed to that client's operator and infrastructure.
  Pairing is an access decision, not a formality.
- **Logs are disclosures too.** Anything written to a log, note,
  ticket, or document has crossed a boundary to everyone who can read
  it. Apply the same rules.

## Never crosses

- **Secrets:** passwords, tokens, API keys, private keys, session
  cookies, and pairing codes. Not to the client, not into logs, not
  into documentation, not "temporarily" for debugging. If a secret is
  exposed, revoke and rotate it; do not merely delete the message.
- **Unrelated personal data:** information about people that the task
  does not concern — identities, contact details, health, finances,
  location, private communications.
- **Data from other scopes:** material belonging to other clients,
  other projects, or other deployments that happen to share a host.
  Sharing a machine does not merge boundaries.
- **Internal identifiers with no task purpose:** private paths,
  internal hostnames, account identifiers, and infrastructure detail
  that the client does not need to complete the task.

## Crosses only under conditions

| Data | Condition |
| --- | --- |
| Task input supplied by the operator | The operator provided it for this task, knowing a client will process it |
| File contents from the fenced workspace | The file is inside the fence, relevant to the task, and the operator's instruction covers it |
| Aggregates and counts | Derived without exposing the underlying records; small groups that identify individuals are treated as personal data |
| Error messages | Exact error text is valuable evidence; scrub embedded secrets or personal data before sharing |
| Screenshots or screen content | Checked for pairing codes, notifications, and unrelated windows before sending |

When a condition is unclear, ask the operator before sending, and
state exactly what would be sent and to whom. "May I share the file?"
is a weaker question than "May I send `<filename>`, which contains
<category of data>, to the paired client for this task?"

## Tool design implications

- **Read-only by default.** A tool that only reads cannot destroy, and
  its disclosure surface is exactly what it returns. Write tools are
  added deliberately, scoped narrowly, and reviewed cold.
- **Return less.** A status tool returns status, not a configuration
  dump. A search tool returns matches, not the whole corpus. Design
  return values as disclosures, because they are.
- **No ambient authority.** A tool should not silently use credentials
  or access beyond its stated scope. If it needs elevated access, that
  need is stated in the deployment record and approved explicitly.
- **Fail closed.** When a request falls outside the fence or the named
  data categories, the tool refuses and says why, rather than
  improvising a partial answer from out-of-scope data.

## Operator duties

- Pair only clients whose operator and infrastructure are acceptable
  recipients for the data in scope.
- Revoke pairings promptly when a client, device, or operator changes.
- Review what the companion can reach whenever tools are added; a new
  tool is a new boundary decision.
- Keep the deployment record's data-access list current. A stale list
  is worse than none, because it certifies a boundary that no longer
  exists.

## Incidents

If data crosses the boundary that should not have:

1. **Stop the flow.** Revoke the pairing or disable the tool first;
   investigate second.
2. **Record what crossed:** category of data, recipient, time, and
   how it happened. Exactness matters more than comfort.
3. **Rotate exposed secrets** and revoke exposed sessions.
4. **Notify** whoever owns the data or the decision, with the record.
5. **Fix the cause**, not only the instance: scope, tool design, or
   procedure — whichever allowed the crossing.
6. **Re-verify** with the innocuous probe (`tools/list` plus
   `workflow_mission_templates`; the companion has no status/version/
   echo tool) and a fresh tool listing before returning to `in-use`.

Do not minimize an incident in the record. The record is how the next
operator learns where the boundary actually is.
