# Connecting Clients

How to connect a client to the companion service, confirm the
connection is healthy, and diagnose the failures that occur most often.
All values are placeholders; substitute the deployment's real values at
connection time, and never commit real values back into this document.


> **Scope — read this first.** This companion is a **stdio MCP server**: it
> has no HTTPS endpoint, no public hostname, no TLS certificate and no
> pairing code of its own. Where this guide mentions HTTPS, hostnames,
> certificates or pairing, that is the **host/gateway in front of it**
> (for example GemBridge, which exposes the companion to remote clients
> after you attach it through GemBridge's **Local MCP Hub**). If you run
> the companion directly from a local stdio MCP client, skip the
> hostname/certificate/pairing steps entirely — there is nothing to pair.

## Prerequisites (host/gateway side)

- The companion service is running and reachable from the network the
  client will use.
- A public hostname, `<public-hostname>`, resolves to the service
  (directly or through a reverse proxy).
- A valid TLS certificate covers `<public-hostname>`.
- The operator can see the service's pairing screen or console.
- The client supports the transport the service exposes (for example,
  a streamable HTTP endpoint at `<endpoint-path>`).

## 1. Public hostname and certificate

Clients should connect to a stable public hostname, not to a raw IP
address and not to a temporary tunnel name that changes between
sessions. A stable name keeps client configuration valid across
restarts and makes certificate validation meaningful.

Before pairing, verify:

1. **DNS resolves.** `<public-hostname>` returns the expected address
   from an external network, not only from inside the host network.
2. **The certificate matches the hostname.** The certificate's subject
   alternative names include `<public-hostname>` exactly. A certificate
   issued for a different name will fail validation in strict clients
   even if the service itself is healthy.
3. **The certificate is in date.** Check both the start and expiry
   dates. An expired certificate presents as a connection failure, not
   as an application error.
4. **The chain is complete.** The server presents the intermediate
   certificates, so clients do not need a locally installed root to
   validate the chain.
5. **The endpoint answers over HTTPS.** A request to
   `https://<public-hostname>/<endpoint-path>` reaches the service.
   Depending on the transport, an unauthenticated request may return an
   authorization error; that still proves routing and TLS are working.
   A connection reset, a TLS handshake failure, or a DNS error does
   not.

Do not work around certificate problems by telling users to disable
certificate verification. Fix the name, the chain, or the expiry
instead; a client trained to ignore certificate errors will also
ignore a real interception.

## 2. Pairing with an on-screen code

Pairing proves that the person connecting the client also controls the
service console. The flow is:

1. The operator opens the pairing screen on the service side. The
   screen shows a short-lived `<pairing-code>`.
2. The operator starts the connection in the client and enters
   `https://<public-hostname>/<endpoint-path>` as the server address.
3. When prompted, the operator types the `<pairing-code>` exactly as
   shown on screen.
4. The service confirms the pairing on its screen, and the client
   shows the connection as established.

Rules for the pairing code:

- **Read it from the screen, type it into the client.** Do not send it
  through chat, email, tickets, screenshots, or logs. Anyone holding a
  live code can pair their own client.
- **Codes expire.** If pairing fails because the code is stale,
  generate a fresh code on the pairing screen and retry. Do not reuse
  an old code from a note.
- **One code, one pairing.** After a successful pairing, the code is
  consumed. A second client needs its own code.
- **Failure is information.** Repeated pairing failures usually mean a
  mistyped code, an expired code, or that the client is talking to a
  different deployment than the screen the operator is looking at.
  Check the hostname before retrying many times; some services lock
  pairing after repeated failures.

## 3. The innocuous probe

Immediately after pairing, run one harmless, read-only probe before
doing any real work. The probe proves the full path — DNS, TLS,
pairing, transport, and tool dispatch — without changing any state.

A good probe has all of these properties:

- **Read-only.** It cannot create, modify, send, or delete anything.
- **Content-free.** It sends no personal data, no file contents, and
  no credentials. A fixed, meaningless input is ideal.
- **Unambiguous.** Its result is obviously right or obviously wrong,
  with no interpretation needed.
- **Cheap.** It completes in seconds and costs nothing to repeat.

The companion has **no status, version or echo tool** — do not probe for
one. The concrete harmless probe for this companion is: `tools/list`
(non-empty; 41 companion tools in admin/all mode at v0.5.0, fewer under a
phase profile) plus one read-only call such as
`workflow_mission_templates` (or `workflow_mission_list`). Both change
nothing and send no file contents.

If the probe fails, stop. Do not escalate to real tasks "to see if
those work"; diagnose with the error table below first. A failed probe
after a successful pairing usually indicates a transport or permission
problem, not a pairing problem.

Record the probe result in the session notes: time, hostname used,
probe performed, and outcome. "It worked earlier" is not a probe
result.

## 4. Verifying the tool count

Never state a tool count from memory. Counts drift whenever tools are
added, renamed, disabled, or shadowed by a tool with the same name in
the primary server. Derive the count from a live listing every time
it matters.

### Count formula

```text
advertised = number of unique tool names in the live listing

expected   = baseline_tools
           + companion_tools
           - name_overlaps
           - disabled_tools
```

Where:

- `baseline_tools` — tools the primary server exposes on its own.
- `companion_tools` — tools the companion adds.
- `name_overlaps` — names present in both servers. Depending on the
  client, an overlapped name may appear once, shadow the other
  implementation, or be rejected. Count unique names, not entries.
- `disabled_tools` — tools present in code but turned off by
  configuration for this deployment.

### Procedure

1. List tools from the connected client (the same view a real task
   will use), not only from the server console. The client's view is
   the one that counts.
2. Count unique names: `advertised`.
3. Compute `expected` from the formula using current configuration.
4. If `advertised == expected`, record both numbers and the time.
5. If they differ, do not average, round, or explain the difference
   away. Diff the actual name list against the expected name list.
   The usual causes are a renamed tool, a disabled tool that is still
   advertised, an overlap shadowing a tool, or a stale client cache
   that needs a reconnect.

When reporting the count, report it as observed: "the client listed
N unique tools at HH:MM" — not "the service has N tools" as a
timeless property. See [claims-guide.md](claims-guide.md).

## 5. Common errors

| Symptom | Likely cause | First check |
| --- | --- | --- |
| DNS name does not resolve | Record missing, wrong record type, or propagation delay | Resolve `<public-hostname>` from an external network |
| TLS handshake failure | Certificate expired, incomplete chain, or TLS terminated at the wrong layer | Certificate dates and chain for `<public-hostname>` |
| Certificate name mismatch | Certificate issued for a different hostname | Subject alternative names vs. the hostname in the client |
| Connection refused | Service down, wrong port, or proxy not forwarding | Service process and proxy target |
| Connection timeout | Firewall, routing, or a proxy that accepts but never answers | Reachability from the client's network, not the host's |
| 404 on the endpoint | Wrong `<endpoint-path>`, or the proxy strips the path prefix | Exact path configured in the client vs. the service |
| 405 Method Not Allowed | Client using the wrong transport or HTTP method for the endpoint | Client transport setting |
| 401 / 403 after pairing | Pairing not completed, code expired, or session revoked | Re-pair with a fresh on-screen code |
| Pairing code rejected repeatedly | Mistyped code, stale code, or wrong deployment's screen | Hostname in the client vs. the screen being read |
| Connects, but tool list is empty | Companion not loaded, all tools disabled, or wrong server paired | Companion status on the service console |
| Tool count differs from expected | Rename, overlap, disabled-but-advertised, stale client cache | Diff actual vs. expected names; reconnect the client |
| Works, then drops mid-session | Proxy idle timeout closing long-lived streams, or service restart | Proxy timeout settings; service uptime |
| Probe fails, pairing succeeded | Transport or permission problem downstream of pairing | Error returned by the probe call itself |

General diagnostic order: DNS → TLS → routing/path → pairing →
transport → tool listing → probe. Fix the earliest failing layer
first; errors from later layers are often just consequences.

## 6. Disconnecting and revoking

- Disconnecting in the client ends that client's session; it does not
  unpair other clients.
- Revoking on the service side invalidates a pairing immediately and
  is the correct response to a lost device or a code that may have
  been exposed.
- After revoking, confirm with the innocuous probe from a still-paired
  client that the service itself is healthy, so a revocation is not
  mistaken for an outage.
