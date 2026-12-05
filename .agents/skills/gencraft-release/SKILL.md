---
name: gencraft-release
description: Sync the local GenCraft - Terra Viva CurseForge instance into its separate Pakku repository, build and verify client/server releases, and prepare approval-gated uploads to CurseForge project 1853808.
---

Work from this repository's root. Read `README.md` and `workflow.json` before changing the workflow. The live editing source is `.local.json` → `instance`, identified by GUID `2e7d227d-fafb-4e0b-b8f5-5458cc619dd0`. Release name: `GenCraft - Terra Viva`; project ID: `1853808`. Never substitute the separate Minecraft 26.2 or 1.20.1 instances.

## Local changes and releases

- The live CurseForge instance is the editing source. Use `python3 scripts/pack.py sync` to take a fresh, read-only snapshot. Changes made directly to `pack/config` are replaced at the next sync; show a diff and preserve them before syncing when relevant. Never copy changes back to the live instance without explicit approval.
- Use `./release.sh VERSION` to snapshot, import exact active project/file IDs, preserve configured overrides, build both ZIPs, and verify. Choose an unused version; do not overwrite `dist/VERSION`. Do not update mods automatically. A failed import/build must stop the release.
- `pakku import manifest.json` does not copy overrides and may exit successfully after an incomplete import. The wrapper copies configs and asserts exact imported IDs. Do not bypass these checks. `pakku sync` alone does not synchronize the external instance.
- Pakku 1.5.0 is installed and tested. The wrapper seeds its server export cache with hash-verified local JARs to avoid redundant download failures. This is a version-specific implementation detail; review and retest before upgrading. Do not hand-edit the generated lockfile.
- Side overrides live in `workflow.json`. File tags supply known CLIENT/SERVER sides; untagged mods default to BOTH and need server testing. Item Descriptions (1101501) and JEI Rewired (1742967) are CLIENT based on JAR metadata. Add further side decisions only with evidence. Keep all active project IDs in the client manifest, including SERVER-tagged files already present in the live client.
- Root override folders are explicitly listed in the workflow policy. Preserve configs, defaultconfigs, scripting/data folders, FancyMenu config layouts/assets and shader settings. `excluded_paths` removes nested runtime caches, temporary profiler/native JARs, machine fingerprints and personal voice-chat state. Exclude the separate `fancymenu_data` buddy/last-world state, saves, server lists, launcher metadata, logs, personal options and disabled mods. Unknown JARs/ZIPs stop the snapshot for review.
- Verify with `python3 scripts/pack.py verify VERSION`. Inspect `dist/VERSION/CHANGELOG.md`, hashes, and `git diff`. Archive checks do not prove gameplay compatibility. For server smoke tests, extract to a new ignored `.work` folder, use Java 21 and the included launcher, and inspect logs. Never accept Minecraft's EULA on the user's behalf or connect an external player without approval.
- Track workflow files, metadata, configs and lockfile in Git. Keep JARs, release ZIPs, `.local.json`, `.pakku`, credentials and test worlds out. Never push, publish, tag a public release, or alter a remote project as an implied part of building.

## Publishing boundary

`python3 scripts/publish.py VERSION client` prepares a local review only. Before invoking `--approve-upload`, obtain explicit user approval for that exact project, archive/hash, changelog and release type. Building or providing a download key is not upload approval. The upload token is separate from the Pakku download API key; prompt locally with hidden input and never print or commit either secret.

Upload the client first only after approval. If a matching server upload is separately approved, pass `server --parent-file-id CLIENT_FILE_ID`. Every upload is marked for manual release. An attempted upload creates an attempt marker: after errors/timeouts, inspect the Authors Console for success before any retry to prevent duplicates.

The documented Upload API supports `parentFileID` association but does not document a server-pack designation field. Do not invent an `isServerPack` upload parameter or treat game-version name `Server` as designation. Use/verify the Authors Console's additional-file/server-pack flow and report any required manual step. Public release and server-pack designation remain user actions unless explicitly authorized.
