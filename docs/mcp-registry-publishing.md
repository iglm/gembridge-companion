# MCP Registry publishing — preparation note

Status: **preparation only. Nothing has been published** to PyPI or to the
official MCP Registry from this branch, and this branch is not merged.

Registry name prepared on this branch: `io.github.iglm/gembridge-companion`

Prepared files:

- `server.json` — registry metadata pointing at the PyPI package
  `gembridge-companion` version `0.5.1`, stdio transport.
- `README.md` — carries the exact ownership marker
  `<!-- mcp-name: io.github.iglm/gembridge-companion -->`, which must be live in the README of the
  published PyPI version and match `server.json` character for character.

Remaining steps, in order, only after explicit approval to publish:

1. Choose ONE registry name before uploading to PyPI. A published PyPI
   version is immutable: version `0.5.1` can carry only one `mcp-name`
   marker, so the other name variant would need a new package version.
2. Publish `gembridge-companion` `0.5.1` to PyPI from the chosen branch so
   the marker above is live in the published README.
3. Authenticate with the registry using the GitHub account that owns the
   `io.github.iglm/*` namespace (`mcp-publisher login github`).
4. Publish to the registry.
   Before publishing, validate locally with `mcp-publisher validate`
   against the current registry schema, then run `mcp-publisher publish`.
5. Verify the listing resolves in the registry and that installation from
   PyPI works in a clean environment.

No functionality was changed by this preparation.
