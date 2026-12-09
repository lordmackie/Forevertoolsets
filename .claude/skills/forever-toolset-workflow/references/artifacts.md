# Publishing a spot check to the claude.ai artifacts

Read this only when the owner asks for a spot check. Nothing is published to an artifact otherwise (ticket agent-review/09). A spot check publishes the branch's site to the **Toolset** artifact, unless the owner names a tool artifact.

## The artifacts (all private, owner-only)

- Toolset (all three tools, in `calc/`, `charts/` and `gear/` subfolders): `76fbcb44-0143-42f4-8246-06e5efc32b4d`
- Gear Finder: `df47acca-bf51-44a4-b575-d25e3abb6a91` (files at the root: `index.html`, `data.json`, `rank.js`, `stat_weights_sim.txt`, `icons.jpg`)
- Build Calculator: `85fc5f38-41f4-49db-8bc7-90a810d8967e`
- DPS Charts: `bfe9aae7-0b89-4c08-829a-cc9212ca1a86`

## Publishing with the claude-artifacts tools

- The working tree has CRLF line endings (git autocrlf). Publish LF copies made in a scratch folder.
- Run `list_files` on the artifact first and publish only changed files (compare sha256 of the LF copies). Remove files the site no longer has.
- The standalone Gear Finder artifact serves its icon sprite as `icons.jpg`; the site and the Toolset use `../calc/item-icons.jpg`. Swap that path in the Gear Finder artifact's copy of `index.html`.
- The Toolset's root `index.html` keeps the artifact's own title ("Toolset"). Leave it unless the shell page itself changed.
