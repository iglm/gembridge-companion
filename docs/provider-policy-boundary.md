# Provider Policy Boundary

This companion is a local stdio MCP server: it calls no provider, holds
no provider credential, and automates no provider interface. The
boundary below governs how operators and agents may connect workers
around it, so the workflow never depends on access a provider has not
authorized.

## Consumer apps are for humans; APIs are for automation

- A consumer AI web app (for example Gemini in the browser) is for
  interactive human use. Do not operate it with agents, macros, UI
  automation, or scraping, and do not extract its answers
  programmatically, even at low volume or on a paid personal plan.
- Programmatic work goes through the provider's official API (for
  Gemini: the Gemini API or Vertex AI) under its own billing, quota,
  and terms. A consumer subscription does not include API usage.
- A worker in this protocol is therefore reached through an authorized
  channel only: an official API, or an MCP client the human connected
  through the provider's own sign-in flow.

## Credentials and OAuth

- Never share, copy, or reuse another session's cookies, tokens, or
  API keys; never paste keys into chat, missions, reports, or the repo.
- API keys live in a secret manager or server environment, are scoped
  to one project, and are revoked/rotated on any exposure.
- OAuth sign-in is done by the human in the provider's own flow. This
  project never asks for passwords, pairing codes, or session cookies.

## Rate limits and multiple accounts

- Quota pools in `workflow_quota_calendar` are legitimately separate,
  authorized budgets or projects. They are never extra accounts, keys,
  or projects created or rotated to circumvent a provider limit.
- On HTTP 429 or any provider restriction: pause or queue, honor the
  stated reset, and report blocked. Do not switch identity to keep
  going, and do not retry safety-blocked prompts unchanged.
- Routing by cost across legitimately held providers is fine; rotating
  identities within one provider to dodge its limit is not.

## Scraping and filters

- No scraping of provider interfaces, no CAPTCHA or filter evasion, no
  jailbreak or prompt-injection techniques, no spoofed user agents or
  proxies to disguise automated access.
- If a provider filter blocks a request, record the blocker and stop;
  reformulating to evade the filter is out of bounds.

## Polling

- Watchers poll this companion's local queue, not a provider. Any
  external watcher uses a modest interval with backoff and stops on
  `in-verification` or `blocked`.

## When a provider restricts an account

Stop the automated path, keep the human path human, use the provider's
official review/appeal channel, and move programmatic work to the
official API. A restriction is never answered with a replacement
account, a borrowed session, or a quieter automation.
