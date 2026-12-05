# GenCraft - Terra Viva terminal releases

Project: [GenCraft - Terra Viva](https://www.curseforge.com/minecraft/modpacks/gencraft-terra-viva/preview), ID **1853808** (provided by owner).
Minecraft **1.21.1**, NeoForge **21.1.267** at setup. The loader/version is read from the live instance on each snapshot.

## Quick start in iTerm

```bash
cd ~/git/gencraft-terra-viva
./release.sh 1.0.0
```

Edit and test your pack in CurseForge, finish installing mods, then run the command with a fresh version. It builds **locally only**. It does not upload, push, tag, change the original mods/configs, or accept an EULA. The verified setup build is `0.0.3`; earlier intermediate builds were retired into ignored `.work/` and must not be published. Output: `dist/VERSION/`, containing client/server ZIPs, checksums, inventory, input hashes and a generated changelog.

Useful commands:

```bash
python3 scripts/pack.py sync         # snapshot only
python3 scripts/pack.py verify 0.0.3 # recheck saved release
git diff --stat
git diff -- pack/pakku.json pack/manifest.json
git status --short
```

Read the generated changelog before uploading: the first build lists all added projects. Later builds compare against the most recently built local distribution and count config/override file changes. Use Git to review the actual config diff; the generated text is not a gameplay changelog.

## Source and synchronization

`.local.json` (ignored) points to:

```text
~/Documents/curseforge/minecraft/Instances/GenCraft - Terra Viva
```

The source GUID is pinned in `workflow.json`. A sync makes a staging copy, checks installed file hashes, creates a standard CurseForge `manifest.json`, runs `pakku import manifest.json`, and checks every imported project/file ID before promoting it to `pack/`. Failed staging attempts and previous snapshots stay in ignored `.work/` for recovery. There is no write-back operation.

The initial profile has 262 installed entries; 250 are enabled (240 mods, 7 resource packs, 3 shader packs). Disabled entries are deliberately excluded. Active local JARs/ZIPs unknown to CurseForge metadata stop the workflow rather than being silently redistributed. Finish any CurseForge installs/updates before syncing. Concurrent changes to copied files or metadata stop the snapshot.

Configs, `defaultconfigs`, `kubejs`, `scripts`, `datapacks`, `moonlight-global-datapacks` and `data` are shared overrides when present. Shader `.txt` settings are client overrides. FancyMenu layouts/assets under `config/fancymenu` are preserved; the separate `fancymenu_data` buddy/last-world state is excluded. `.DS_Store`, `.bak` config backups, nested caches/temp files, machine fingerprints and voice-chat username/player-volume state are excluded through `workflow.json` → `excluded_paths`. Worlds, personal options, server lists and launcher/account metadata are not distributed. Other custom content folders (for example custom blueprints/schematics) require a deliberate addition to `workflow.json` before inclusion.

Make intended pack edits in the live instance, or change the policy/scripts. Direct edits under `pack/` are replaced at the next sync. Previous copies are retained under `.work/previous-*`. Close the game while building to reduce config churn. Changing the source path or GUID requires explicit review.

## Client and server sides

`workflow.json` contains reviewed `side_overrides`. Installed CurseForge file tags mark CLIENT/SERVER sides. Untagged files default to BOTH; this does not prove they support dedicated servers. JAR descriptors identified Item Descriptions and JEI Rewired as CLIENT even though their CurseForge tags did not.

The client manifest preserves **all enabled entries** from the live instance, including 14 SERVER-tagged mods already installed there. The server excludes known CLIENT mods, resource packs and shaders. At setup, 35 active mods are CLIENT and 205 mods are server candidates. Pack settings are preserved with the runtime/personal exclusions above; mod behavior still requires a boot test.

Pakku's server ZIP contains actual JARs. It does not install the loader by itself, so this workflow includes the official NeoForge installer plus `start-server.sh`. Use Java **21** and run `bash start-server.sh` after extracting. The launcher selects Java 21 on macOS unless JAVA_HOME is explicitly set. It installs libraries on first run, then delegates to NeoForge's generated `run.sh`. Review `user_jvm_args.txt` for memory settings.

No `eula=true` is included. Read and accept Minecraft's EULA yourself before a full boot. Test in a separate temporary folder, never the live CurseForge instance. A clean server boot and matching client connection are the final compatibility checks; ZIP verification alone is insufficient.

Setup smoke test: the official installer completed in `.work/smoke-0.0.1/`; Java 21 launched the dedicated server and reached the EULA refusal without accepting it or creating a world. The log contains optional-mixin and dedicated-side warnings, so this is only an installation/launch preflight, not proof that every mod initializes or that multiplayer works. Java 17 was also tested and the final launcher rejects it with a clear Java 21 instruction. Your default JAVA_HOME selected Java 17 at setup; in iTerm select Java 21 for server testing:

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 21)
```


## Pakku commands and credentials

Installed with `brew install juraj-hrivnak/pakku/pakku`; tested version **1.5.0**. Current commands verified with CLI help: `pakku import manifest.json`, `pakku cfg --version VERSION`, `pakku export`, `pakku cfg prj --side CLIENT PROJECT_ID`, and `pakku sync`.

`pakku sync` reconciles the current Pakku folder with its local project files; it does not pull changes from an external CurseForge instance. The wrapper snapshots that external source and imports a fresh lockfile, so removals and exact versions are preserved. It never runs a mod update command.

Pakku import **does not copy overrides**. Its 1.5.0 server exporter also downloads mod JARs again instead of reading installed ones. One redundant download failed during setup. The wrapper seeds `pack/build/.cache/serverpack/mods/` with hash-verified snapshot JARs before export. This cache behavior is verified in the pinned v1.5.0 source and tested locally, but is an implementation detail, not a documented CLI feature. The final ZIP's mod set and every JAR hash are independently checked. Revisit this small adapter before upgrading Pakku.

Your download API key is stored only in Pakku's `~/.pakku/credentials`, with owner-only permissions. Never paste it into a command, repository file, release archive or terminal transcript. For a new machine, use Pakku's interactive credential prompt when initializing a CurseForge pack. For rotation, use a trusted hidden-input procedure to update the private credential file; avoid putting the literal key in CLI arguments. Do not run `cat` on the credentials file.

This repository's reusable agent instructions are in `.agents/skills/gencraft-release/SKILL.md`. Open this folder as your agent workspace, or explicitly point the agent at that file. No global agent configuration was changed.

## Publishing: explicit approval required

Create a separate **Upload API token** at [CurseForge API Tokens](https://authors.curseforge.com/account/api-tokens). The Studios download API key is not the upload token. The publishing helper prompts for the token invisibly and sends it to curl over stdin; it is never saved or placed in a URL or command arguments.

First prepare the concrete review (no network request):

```bash
python3 scripts/publish.py 1.0.0 client --release-type alpha
```

Review project ID **1853808**, ZIP/hash and generated changelog. Edit `dist/1.0.0/CHANGELOG.md` if needed, rerun the preview, and explicitly approve that upload. Only then run:

```bash
python3 scripts/publish.py 1.0.0 client --release-type alpha --approve-upload
```

The helper uploads one file using the documented multipart `metadata` and `file` fields to `https://minecraft.curseforge.com/api/projects/1853808/upload-file`. Client metadata uses `gameVersionNames: ["1.21.1", "NeoForge"]`, `releaseType`, changelog and `isMarkedForManualRelease: true`. Successful responses return the new file `id`, saved as an ignored receipt. No upload has been performed during setup, so account permissions, the endpoint response and exact version-name acceptance remain untested.

To prepare a matching server attachment after receiving the client file ID:

```bash
python3 scripts/publish.py 1.0.0 server --parent-file-id CLIENT_FILE_ID --release-type alpha
# Only after explicit approval of this second upload:
python3 scripts/publish.py 1.0.0 server --parent-file-id CLIENT_FILE_ID --release-type alpha --approve-upload
```

Replace `CLIENT_FILE_ID` with the returned numeric ID of the matching client version. Server metadata sets `parentFileID` and omits `gameVersions`/`gameVersionNames`. Both uploads request manual release, so approval by moderators will not itself release them publicly.

**Server-pack designation limitation:** The documented Upload API exposes parent-file association, but no field to designate a Minecraft server pack. Do not invent an `isServerPack` field or assume a `Server` version tag does this. Check the Authors Console under the matching client file → additional files. If an API-uploaded attachment cannot be marked as a server pack there, use the console's **Upload Additional File** server-pack flow for the server ZIP instead of uploading a duplicate through both routes. Confirm the association/designation in the UI before making files public. The exact available UI controls for this new project have not been verified.

An attempt marker is written before each POST. On a timeout or error, inspect the project's Files page before clearing that marker and retrying. This prevents blindly creating duplicate uploads. The helper never automatically retries uploads, designates server packs or releases files publicly. Agents must obtain fresh approval before each remote mutation.

After reviewing and testing a release, local Git commits/tags can record it:

```bash
git add .
git diff --cached --stat
git commit -m 'Prepare Terra Viva 1.0.0'
git tag v1.0.0
```

The public source repository is `danny-doza/gencraft-terra-viva`. Release builds do not push Git changes or upload files automatically.

## Verified upstream references

Checked December 5, 2026:

- [Pakku import and credentials](https://juraj-hrivnak.github.io/Pakku/setting-up-a-modpack.html)
- [Pakku export](https://juraj-hrivnak.github.io/Pakku/exporting-a-modpack.html), [side overrides](https://juraj-hrivnak.github.io/Pakku/overriding-projects-properties.html), [override paths](https://juraj-hrivnak.github.io/Pakku/adding-overrides.html), [sync](https://juraj-hrivnak.github.io/Pakku/pakku-sync.html)
- [Pakku 1.5.0 export cache implementation](https://github.com/juraj-hrivnak/Pakku/blob/v1.5.0/src/commonMain/kotlin/teksturepako/pakku/api/actions/export/RuleContext.kt)
- [CurseForge Upload API](https://support.curseforge.com/support/solutions/articles/9000197321-curseforge-upload-api)
- [Outstanding server-pack API feature request](https://curseforge-ideas.overwolf.com/ideas/CF-I-5068)
- [Official server-pack console tutorial](https://blog.curseforge.com/server-packs-tutorial/)
