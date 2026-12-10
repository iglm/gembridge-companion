# Five-Minute Example

A complete, harmless walkthrough: connect a client, pair it, probe
it, and verify the tool count — in about five minutes, using
placeholders only. Nothing in this example sends real data, changes
state, or requires anything beyond the pairing screen and the client.

Use it as a smoke test after installation, after a restart, after a
configuration change, or when receiving a handover.


> **Scope — read this first.** This companion is a **stdio MCP server**: it
> has no HTTPS endpoint, no public hostname, no TLS certificate and no
> pairing code of its own. Where this guide mentions HTTPS, hostnames,
> certificates or pairing, that is the **host/gateway in front of it**
> (for example GemBridge, which exposes the companion to remote clients
> after you attach it through GemBridge's **Local MCP Hub**). If you run
> the companion directly from a local stdio MCP client, skip the
> hostname/certificate/pairing steps entirely — there is nothing to pair.

## Before you start (30 seconds)

Confirm you have:

- [ ] The server address: `https://<public-hostname>/<endpoint-path>`
- [ ] Access to the pairing screen on the service side
- [ ] The expected count inputs: baseline tools, companion tools,
      known name overlaps, disabled tools
- [ ] A place to note the time and results

If any item is missing, stop here and obtain it. Guessing a hostname
or a count input invalidates the whole exercise.

## Minute 1 — Check the hostname and certificate

1. Resolve `<public-hostname>` from a network outside the host.
   It must return an address.
2. Open `https://<public-hostname>/<endpoint-path>` in a browser or
   with a command-line HTTP client.
3. Confirm the certificate is valid for `<public-hostname>` and in
   date. An authorization error from the service is acceptable at
   this stage; a certificate warning is not.

Pass condition: DNS resolves, TLS validates, the service answers.
Fail: use the error table in
[connecting-clients.md](connecting-clients.md), starting at the DNS
and TLS rows. Do not continue to pairing.

## Minute 2 — Pair the client

1. Open the pairing screen. It shows a fresh `<pairing-code>`.
2. In the client, add a server with the address
   `https://<public-hostname>/<endpoint-path>`.
3. When prompted, type the `<pairing-code>` exactly as shown.
   Read it from the screen; do not copy it into any note or message.
4. Confirm both sides agree: the screen shows the pairing, and the
   client shows the server as connected.

Pass condition: paired on the first or second attempt with a fresh
code. Fail: check that the hostname in the client matches the screen
you are reading, generate a new code, and retry once. Repeated
failure is a blocker to record, not a reason to keep guessing.

## Minute 3 — Run the innocuous probe

The companion has **no status, version or echo tool** — do not probe for
one. The concrete harmless probe for this companion is: `tools/list`
(non-empty; 41 companion tools in admin/all mode at v0.5.0, fewer under a
phase profile) plus one read-only call such as
`workflow_mission_templates` (or `workflow_mission_list`). Both change
nothing and send no file contents.

Send nothing else: no files, no personal data, no real task.

Pass condition: `tools/list` returns promptly and non-empty, and
`workflow_mission_templates` answers with the template list.
Fail: pairing succeeded but the path downstream did not. Record the
exact error and consult the error table; do not proceed to real work.

## Minute 4 — Verify the tool count

1. From the client, list the tools and count **unique names**.
   Call this `advertised`.
2. Compute the expectation:

   ```text
   expected = baseline_tools + companion_tools
            - name_overlaps - disabled_tools
   ```

   Worked example with invented numbers: baseline 20, companion 5,
   overlaps 1, disabled 0 → expected 24. If the client lists 24
   unique names, the count reconciles.
3. Compare. Equal: proceed. Not equal: diff the actual names against
   the expected names before doing anything else. The difference is
   the finding; do not explain it away.

Pass condition: `advertised == expected`, or a named, understood
difference recorded as a finding.

## Minute 5 — Record and conclude

Write down, while it is fresh:

```text
date/time:     <when, with time zone>
hostname:      <public-hostname>
certificate:   valid for hostname, expires <date>
pairing:       succeeded (attempt <n>)
probe:         <what was run> → <result>
tool count:    advertised <n> unique; expected <n> (formula inputs)
verdict:       <ready for use | blocked: <blocker id>>
```

Then state the conclusion in claim-safe language, for example:
"At 14:05 the client paired, the probe passed, and the listing
showed 24 unique tools matching the formula." (The 24 here continues
the invented worked example above — it is not this companion's real
tool count, which is 41 at v0.5.0 before any host baseline.) That sentence is an
observed claim with a time attached — exactly what
[claims-guide.md](claims-guide.md) asks for.

## What this example does not prove

- That every individual tool works — only that listing and the probed
  tool work.
- That the deployment is private enough for a given dataset — that is
  the [privacy-boundary.md](privacy-boundary.md) decision, made
  separately.
- That it will still work tomorrow — certificates expire, codes are
  consumed, configurations change. Re-run the five minutes whenever
  the answer matters.
