# Handover

A handover transfers operation of the companion deployment from one
operator to another without transferring confusion. It is complete
when the receiving operator can run, verify, and if necessary stop
the deployment using only the handover record and their own access —
without asking the previous operator what anything means.

## When a handover is needed

- The operator changes (person, team, or agent).
- Operation resumes after a long pause.
- A deployment moves to a new host, hostname, or account.
- A backup operator takes over during an absence.

## Handover record template

Copy this template and fill every field. Write `none` or
`not applicable` where a field does not apply; a blank field is
ambiguous, an explicit `none` is information.

```text
deployment:      <what this is, in one sentence>
state:           <lifecycle state, per lifecycle-and-blockers.md>
since:           <date the state was entered>
hostname:        <public hostname, or "recorded in <secure location>">
endpoint:        <endpoint path>
certificate:     <issuer, expiry date, renewal method>
pairing:         <how a new client pairs; where the pairing screen is>
probe:           <the innocuous probe for this deployment>
tool count:      <last verified count, date/time, formula inputs>
clients:         <which clients are paired, by label — no secrets>
data access:     <exactly what data the companion can reach>
privacy notes:   <deployment-specific boundary decisions>
open blockers:   <blocker ids, or "none">
known issues:    <defects and quirks, with workarounds if any>
recent changes:  <last changes, dates, and where they are recorded>
stop procedure:  <how to pause or shut down safely>
revoke procedure:<how to revoke a pairing>
escalation:      <who decides what the operator cannot>
```

## Rules

- **No secrets in the record.** Pairing codes, tokens, passwords, and
  keys never appear in a handover. The record says where a secret is
  kept and how the new operator obtains their own access; it does not
  carry the secret itself. Access is granted to the new operator
  through the normal channel, not inherited by copying credentials.
- **State with evidence.** "Working" is not a state. The lifecycle
  state plus the last probe result and last verified count, with
  dates, is a state.
- **Blockers travel.** Open blockers are listed by id with their
  records attached or linked. A handover that omits a blocker does
  not remove it; it removes the new operator's chance to see it
  coming.
- **Decisions travel too.** If a boundary was drawn a particular way
  for a reason, the reason goes in the record. Without it, the new
  operator will eventually "fix" a deliberate decision.
- **Quirks are content.** The workaround everyone knows and nobody
  wrote down is exactly what a handover exists to capture.

## Handover procedure

1. **Outgoing operator** fills the record and marks anything
   unverified as unverified, with the date it was last checked.
2. **Receiving operator** reads the record cold — before any walkthrough
   conversation — and lists every point they cannot act on. That list
   is the true measure of the record's quality.
3. **Joint verification:** together (or in sequence), run the
   innocuous probe from a paired client and re-derive the tool count
   by formula. The handover is not complete until the receiving
   operator has personally observed both succeed.
4. **Access transfer:** the receiving operator obtains their own
   access through the normal channel; the outgoing operator's access
   is reduced or revoked as appropriate. Pairings belonging to the
   outgoing operator are revoked or explicitly transferred.
5. **Sign-off:** both parties record the date, the state at transfer,
   and any items accepted as known-unknowns. From this point the
   receiving operator owns the state, including its blockers.

## Receiving a handover you cannot verify

If the probe fails, the count does not reconcile, or access cannot be
obtained, say so in the sign-off and set the state to `blocked` with a
blocker record — do not accept `in-use` on trust. Accepting an
unverified state makes the receiver the author of a claim they never
checked. See [claims-guide.md](claims-guide.md).
