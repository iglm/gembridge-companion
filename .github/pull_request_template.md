<!--
Write in plain, natural language, in complete sentences, in Spanish or
English. Explain what changed, why it changed, and how you know it works,
so a reader who was not there can follow it without asking what a code
word or a one-line summary means. Green CI alone never merges anything:
merging is the maintainer's decision.
-->

## What changed and why

<!-- The problem, the change, and what deliberately stayed out of scope. -->

## Evidence — no proof, no "done"

<!--
List the exact proof: commands run and their results, tests added, CI
runs, or files re-read from GitHub after writing. Quote real output, not
intentions. Anything you could not verify stays marked as unverified;
never invent a result, a count, a date, or an identifier to fill a gap.
-->

- Proof:
- Still unverified (write "nothing" only if that is true):

## Verification by a distinct reviewer

<!--
Whoever produced the change does not approve it. Name the distinct
person, agent, or mechanical check that verified it against the source,
or state plainly that distinct verification is still pending.
-->

- Verified by:
- What they checked against the source:

## Errors and corrections

<!--
State errors first, before the good news. If this change fixes a mistake
that was already corrected once, say what guard now stops it from coming
back (a test, a check, a template), or why no guard is possible.
-->

- Errors found, including in this change:
- Guard against repeating a corrected mistake:

## Secrets and privacy

- [ ] No secrets anywhere in this change: no tokens, passwords, keys,
      cookies, or pairing codes in code, docs, tests, fixtures, logs,
      or screenshots. Test data is synthetic and carries no credentials.
- [ ] No personal data crosses the privacy boundary described in
      `docs/privacy-boundary.md`; identifiers are copied exactly from
      their source or left out.

## Scope boundary: clean fork or daily-use companion

<!--
Say which world this change belongs to, and do not mix them in one pull
request. House-only habits, names, and infrastructure stay in the
daily-use companion; anything meant for a clean fork or an upstream
project must stand on its own, with its own tests and no house context.
-->

- [ ] Daily-use companion (house workflow)
- [ ] Clean fork / upstream-bound (self-contained, no house context)
