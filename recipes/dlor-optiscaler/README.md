# DLOR OptiScaler

A self-contained OptiScaler installer recipe. No OptiScaler, driver, SDK, or plugin binaries are stored in this repository. Selecting **Install** downloads and verifies the selected components, discovers the selected game's rendering directory, installs the files, and declares the fixed DXGI Wine override through DLO's normal environment handling. Selecting **Uninstall** restores originals and removes only unchanged recipe-owned files. **None** is selected by default and runs no helper, downloads nothing, and leaves any existing installation untouched.

## Options

The separate [MFG Unlocker recipe](../mfg-unlocker/README.md) adds an ASI plugin
to a managed installation. Choose **Install/Update** for that game and use the
existing XeFG multiplier control for 5× or 6× on supported systems. Uninstall
ANR before switching to MFG Unlocker, and vice versa.

The **OptiScaler FrameGen ANR** dropdown is also available in the **DLOR OptiScaler**
group with **None / Install / Uninstall** choices. Select **Install** for both DLOR
OptiScaler and ANR to prepare the core before the add-on; an enabled Nightly Upgrade
also runs before ANR. When removing both, ANR Uninstall runs first so it can restore
its settings before core removal. None and deselection are inert. The copied
dropdown uses `dlor-optiscaler-framegen-anr` and choice IDs ending in `-none`,
`-install`, and `-uninstall`, independently of the standalone recipe. Both controls
manage the same per-game add-on; select actions through one of them. See the
[ANR instructions](../anr-framegen/README.md) for game-side frame generation and
compatibility requirements.

Install pins `nightly-20261231`, which supports the custom DLSSG provider in ANR
v0.2.1. A failed Nightly metadata fetch after Install leaves that core in place.
[ANR Install](../anr-framegen/README.md) runs last and reapplies `FGInput=nvngxfg`,
`FGOutput=auto`, `FGNvngxReplacement=Apex Neural Rendering` and `DisableHudless=false`
on each launch. These four settings take priority over saved menu values and
explicit core choices. ANR leaves your profile and `Enabled` choice intact.
Enable DLSS Frame Generation in the game. Select ANR **Uninstall** to use
your DLSSG input and XeFG output preset again.

Nightly configuration controls, including FSR4 model/GPU support and XeFG/DLSSG MFG, are bundled in this recipe. Select them in the **DLOR OptiScaler** group; the separate **OptiScaler** recipe targets legacy v0.9 and must not supply conflicting settings to a v10 installation. See the [versioned settings documentation](../optiscaler/README.md). The bundled Nightly Upgrade option is compatible and explicitly opts the core into latest resolution. Unselected dropdowns preserve the INI; selected settings are explicit environment overrides.

- **DLOR OptiScaler:** an ungrouped action dropdown with **None** (default), **Install**, and **Uninstall**. Install and Uninstall run on each launch while selected. Choosing None stops helper execution without uninstalling. The legacy `dlor-optiscaler` ID belongs to None so re-importing clears the old automatic OFF uninstaller.
- **Core:** the manifest-pinned official nightly from `optiscaler/OptiScaler-nightly`, using its newer supporting-DLL directory layout. There is no stable-core selector or flat 0.9 package fallback; stale release-channel environment settings cannot select stable.
- **OptiScaler Proxy:** appears alongside the DLOR OptiScaler action in the default group. Choose `dxgi.dll`, `winmm.dll`, `d3d12.dll`, `dbghelp.dll`, `version.dll`, `wininet.dll`, or `winhttp.dll`. **None** defaults to `dxgi.dll` when Install runs. With **Install** selected, changing the proxy replaces the unchanged DLOR-owned injector on the next launch, removes its old filename, and updates the existing private ownership journal; no extra file is placed in the game. The destination must be vacant. Modified, missing, unmanaged, or ambiguous injectors are not automatically switched. If the old proxy has a backed-up original DLL, Uninstall first so that original can be restored safely.
- **OptiPatcher:** mandatory in the main install, pinned to the official `optiscaler/OptiPatcher` versioned stable release in the JSON manifest (currently `v0.42`, source `OptiPatcher_v0.42.asi`), installed as `OptiPatcher.asi`, using its full SHA256 and the existing cache. Installs into the resolved ASI plugin directory and defaults only `[Plugins] LoadAsiPlugins=true`; an explicit user environment override can select `false`. The retired optional checkbox is removed; stale `DLOR_OPTISCALER_OPTIPATCHER=0` cannot disable this component. OptiPatcher only supports the games/versions documented upstream; it does not universally add DLSS inputs.
- **FSR Override:** one file-source dropdown using `dlor-optiscaler-fsr-override` as its dropdown ID and `dlor-optiscaler-fsr-override-<value>` for its choices. Its preference starts **global** because GPU/source preferences usually apply across games; DLO can still override it per game. **AMD SDK** is the initial global selection and the only fallback. **None** remains an explicit inert opt-out: it exports nothing, preserving explicit user environment policy. Direct installer calls or None without `DLOR_OPTISCALER_FSR_PROFILE` still use the bundled upscaler. The renamed dropdown has new IDs; remove previously imported FSR4 compatibility entries and select your preferred source after re-importing. The main action dropdown defaults to None globally. Selecting another global value replaces that one global selection; it does not enable every sibling.
  - **Bundled** (`bundled`): restore/use the upscaler shipped in the pinned official OptiScaler core.
  - **AMD SDK** (`sdk-amd`, default): AMD FidelityFX SDK `v2.4.0`'s signed DX12 upscaler DLL (FSR `4.1.2.4555`), acquired directly from the full-commit SDK source with its full AMD license. No SDK installer, new loader, Vulkan payload or driver pair is needed for OptiScaler's direct DX12 upscaler-loading route; other core components remain bundled.
  - **RDNA 2 - Exact / Lossy**, **RDNA 3 - Exact / Lossy**, **RDNA 2 iGPU - Exact / Lossy**, and **RDNA 3 iGPU - Exact / Lossy** are separate generation/variant choices. RDNA 2 maps to RX 6000, RDNA 3 to RX 7000, and RDNA 2 iGPU includes Steam Deck. Values are `zgauthier2000-<family>-exact` / `zgauthier2000-<family>-lossy`, with families `rx6000`, `rx7000`, `igpu-rdna2`, `igpu-rdna3`. These opt-in modified DLLs come from `zgauthier2000/fsr4-shader-performance-overrides`, pinned to `dll-2026-11-22`; only the selected archive member is installed. Exact preserves the corresponding AMD model's output according to upstream; Lossy trades image accuracy for speed and can delay brightness changes or introduce history artifacts. No performance or image-quality claim has been independently verified by this recipe. Current upstream has no distinct `lossy2` member—its Lossy is the retrained successor—so no misleading Lossy2 alias, historic release or Lite choice is added.
  - Refetch and re-import this recipe, retain the desired FSR Override choice, and select **Install** to update an existing owned FSR payload to the pinned release. **Nightly Upgrade** alone retains the installed FSR archive and member hashes, including older date-bearing releases; it updates only the core unless a different FSR source is explicitly selected. **Uninstall** can remove an older owned release directly without downloading either release's payloads.
  - The retired `rdna23-int8`, `rdna34-official-411`, and `rdna2-valve-411` entries are no longer offered. Runtime compatibility and their pinned artifacts remain available for existing imported selections and ownership journals. DLO re-import does not automatically delete previously imported options; remove those saved legacy entries explicitly if present.

All sources are **files-only**, not activation presets: they do not select an upscaler/backend/model, enable FG, change GPU support or add shader-override environment settings. Choose the appropriate source for the GPU; no hardware autodetection is claimed. AMD does not explicitly list Steam Deck in SDK 2.4.0's support list. The optimized iGPU builds are experimental, require DX12/Shader Model 6.6, and are not for RX 9000 or RDNA1/RX 5000. Their Proton support is not native Linux/Vulkan support. Native loading, provider/API compatibility and rendering on each game/GPU remain unverified.

The nightly already includes Nukem’s `OptiScaler/dlssg_to_fsr3_amd_is_better.dll` and integrated FakeNVAPI (`[fakenvapi] UseFakenvapi=auto`, upstream default true). No separate legacy FakeNVAPI DLL or older injector is added. This recipe does not force frame-generation settings or claim Framegen parity. Explicit user environment settings are supported as described below.

Every dropdown's **None** entry leaves explicit user environment policy untouched. Third-party profiles are file choices only: their files are not guaranteed to be activated under the preserved user/upstream configuration. Do not run multiple independent OptiScaler installers against the same game; remove the legacy fgmod installation option when replacing it with this recipe.

## Downloads and integrity

**Windows requires no 7-Zip installation.** When a 7z archive needs extraction,
the helper checks Program Files and absolute PATH entries for the pinned
standalone console or a known x64 `7z.exe` and `7z.dll` pair (25.01 or 26.07).
It skips the working directory and game tree. Other versions, incomplete pairs
and checksum mismatches trigger the portable fallback.

The fallback uses the [official 26.07 release](https://github.com/ip7z/7zip/releases/tag/26.07)
of `7zr.exe` (x86, 601600 bytes). The manifest fixes its SHA-256 and size.
Install and both nightly paths share the verified copy under
`~/.dlor/cache/dlor-optiscaler/artifacts/7zip-windows/`. A warm console cache
works offline. Nightly core metadata still requires a fresh response.
Missing or corrupt console bytes require a verified download before extraction
can proceed. Each extraction uses a fresh directory containing only verified
files. Each listing and member read rechecks those files under a read lock.
The helper leaves PATH and the system installation unchanged.

The checked-in [`scripts/downloads.json`](scripts/downloads.json) pins the exact URLs, SHA256, sizes, repositories, tags and names of all **17 external payload downloads**. These include the official nightly core, mandatory official stable OptiPatcher, four DLLs across the three legacy compatibility profiles, conditional Linux and Windows consoles, the official SDK DX12 upscaler and full license, four optimized GPU-family archives, and the optimized project's GPL license. Only the selected source is acquired. Ordinary installation does not query mutable release metadata. Release-asset pins were checked against GitHub metadata and complete downloaded bytes. SDK and legal source-file pins use full-commit URLs and complete-byte hashes. Missing, unsupported, or mismatched digests abort preparation before game files are changed. Each raw payload, archive and cached extracted package is verified before use. The private per-game journal records source/profile identity and exact descriptor provenance. Selected archive members additionally record their paths and SHA256 values.

The SDK's full license and optimized GPL license, archive `NOTICE.md`, and selected Lossy `WARNING.txt` are installed under the effective supporting-library directory's `licenses/fsr-profile/`, through the same ownership transaction as the DLL. Returning to bundled restores the core upscaler and removes unchanged obsolete source files/notices; user edits are preserved. Optimized binaries are third-party modifications with AMD's signature removed, not AMD-endorsed builds. Their upstream source/license notices are retained; no legal audit or complete reproducibility claim is made, and upstream reports some current Lossy build tools are not yet published. No payload is rehosted in this repository.

GitHub-provided hashes establish agreement with the GitHub-hosted release. They are **not publisher signatures, a malware scan, proof of AMD endorsement, or a guarantee that an experimental driver works on a particular GPU**. Third-party profiles are opt-in. Never use graphics injection mods in an anti-cheat-protected online game without that game's explicit permission.

Caches live under `~/.dlor/cache/dlor-optiscaler/`; journals/backups under `~/.dlor/state/dlor-optiscaler/`. Normal installs use the JSON pins regardless of metadata-cache age. With **OptiScaler Nightly Upgrade** enabled, the core requests a fresh official nightly response on every enabled launch, bypassing metadata TTL and refusing stale/offline fallback. A fresh complete upstream `sha256:` digest is mandatory; unavailable/invalid metadata fails closed while the stock runner continues the game. Other components, including the named FSR 4.1.1 profiles, remain pinned. Valid extracted files are reused; corrupted/incomplete preparation is rebuilt. Uninstall does not resolve release metadata or download mod payloads, and reusable download caches remain.

ZIP, supported tar formats, and 7z/BCJ2 are handled without running upstream setup scripts. On Linux, if no compatible native 7zip console exists, an official `ip7z/7zip` console is downloaded, SHA-verified, and cached privately. No sudo, global pip installation, desktop dialogs, or system package changes are used. Archive traversal, links, devices, privileged modes, ambiguous Windows paths, and size/count overflows are rejected.

## Placement and restoration

Discovery stays inside `STEAM_COMPAT_INSTALL_PATH`. It never follows descendant symlinks and refuses symlinked or case-ambiguous executable/INI candidates and their ancestors. Unrelated symlinks and case-colliding assets do not block discovery; all managed destinations and configured paths still undergo strict path validation. A unique existing `OptiScaler.ini` wins; otherwise bounded AMD64 PE metadata and generic shipping-executable evidence are combined with a normalized executable-name match to the game title or installation-folder name. A local Steam title is advisory only: the bounded `appmanifest_<SteamAppId>.acf` must identify the same app and install folder; unavailable, duplicate, invalid or symlinked metadata is ignored. Name matching does not require static graphics imports. Generic launcher/updater/installer/crash-reporter names are not preferred, paired Unreal shipping executables remain supported, and genuinely ambiguous variants or unassociated nested renderers are refused with candidate paths and reasons in the log. The normal helper receives only the installation root and needs no running game process or game-specific path list. `DLOR_OPTISCALER_EXECUTABLE` remains an optional advanced disambiguation override, not ordinary setup.

The archive's directory structure and INI contract determine placement. In the v10 nightly the injector/INI remain beside the renderer, while supporting DLLs remain under `OptiScaler/`, including its D3D12 subtree. As in the [December 31 core](https://github.com/optiscaler/OptiScaler/blob/248994c93b947bc2974b9e40ccb0fc55701659a0/OptiScaler/Config.cpp#L920-L927), relative `Libraries.OptiDllPath`, supported per-library overrides and explicit `Plugins.Path` resolve from the proxy DLL's directory regardless of launch directory. The default plugin folder remains `plugins/` under the support directory. Custom paths retain their original INI spelling. Outside-game, ambiguous, symlinked, quoted and otherwise unresolvable paths are refused.

Without explicit environment overrides, the only production INI setting changed or restored is `[Plugins] LoadAsiPlugins`. Other settings—including FG, FSR, FakeNVAPI, fonts and custom paths—remain intact; no profiles force configuration presets. A new INI comes from upstream with only ASI loading enabled.

OptiScaler's **Save Settings** can write its enabled ASI default as `auto`.
When this replaces DLOR's implicit `true`, Install and Nightly Upgrade leave
the line intact and continue applying selected settings such as XeFG.
Uninstall leaves that line alone. A later manual change to `false` still
stops an implicit update. Explicit environment overrides keep their usual priority.

### Explicit environment-to-INI settings

Install and managed Nightly Upgrade reapply active choices before launch.
**Auto** explicitly writes `auto`. **None** sends no assignment and retires a
previous override on the next core update. OptiScaler's [Save Settings](https://github.com/optiscaler/OptiScaler/blob/248994c93b947bc2974b9e40ccb0fc55701659a0/OptiScaler/Config.cpp#L1458-L1464)
can reformat `FGOutput=xefg` as `FGOutput = XeFG`. Such spacing and case
changes to FGInput and FGOutput retain the original rollback value.
To use XeFG, select a compatible input and remove ANR via its Uninstall action.

Windows folds environment variable names to uppercase. The bare `Path`
setting is ignored there to avoid importing the system executable search path.
Use `OptiScaler_Plugins_Path` for an explicit plugin directory. Ambiguous
case-insensitive matches are refused.

The physical `scripts/update_optiscaler_config.py` ports the user's [Decky-Framegen updater contribution](https://github.com/xXJSONDeruloXx/Decky-Framegen/blob/main/defaults/assets/update-optiscaler-config.py), retaining its BSD-3-Clause attribution. It is distributed and SHA-verified with this recipe, not fetched from Framegen at runtime. The three familiar environment formats target **existing, case-sensitive keys**:

- `OptiScaler_Section_Key=value`, for example `OptiScaler_Plugins_LoadAsiPlugins=false`.
- `Section_Key=value`, for example `Plugins_LoadAsiPlugins=false`.
- `Key=value`, only when that exact key occurs in exactly one section.

Sections may use their exact spelling or omit `-` and `.`, so `OptiScaler_VSync_Key` and `VSync_Key` target `[V-Sync] Key`. Deterministic priority is **full OptiScaler prefix > section prefix > unique bare key**, independent of environment enumeration order. Conflicting equal-priority aliases and ambiguous normalized section/key matches are refused. Unknown keys and ambiguous bare keys are ignored. On Linux, `PATH` and `Path` remain distinct. Use ordinary DLO environment assignments. Prefer the full prefix to avoid accidental collisions with unrelated ambient variables.

Overrides are resolved against the existing INI, or the verified upstream template for a new installation, **before** library/plugin placement. The same effective bytes are checked under the installation lock and committed through the ownership transaction. Unsafe/outside-game/symlinked/ambiguous paths are still refused, not repaired. An explicit `LoadAsiPlugins=false` wins over the default and disables ASI loading, including OptiPatcher; it does not omit the mandatory ASI file.

Each selected value is one literal native INI right-hand side: backslashes, `$`, `%`, `#` and `;` are not regex replacements, interpolation or shell code. CR, LF and NUL are refused. Unrelated lines/comments, UTF-8 BOM, CRLF, final-newline state and current INI permissions are retained. The targeted old right-hand side is displaced in full (including any inline suffix) and recorded for exact restoration; place persistent comments on their own lines. The standalone compatibility function `update_optiscaler_config(file_path)` is available, but the installer reuses pure resolution/rendering and never invokes that unmanaged writer after installation. Values are not dumped to logs.

An active override is a fresh request on **every install/launch**. If an overlay/user edited that same setting, the explicit value wins again and the latest displaced user line becomes its restoration baseline. Untargeted owned-setting guards remain unchanged. On removing an environment assignment, the next launch with Install selected restores its prior owned line only if the current value still matches the recipe's last value; Uninstall does the same. Later foreign edits are retained. This reversible DLO lifecycle deliberately differs from Framegen's original unmanaged persistent writer. Equal pre-existing values do not grant restoration/removal ownership. Private journals/backups necessarily contain the selected INI values; logs do not print them.

Old journals relinquish ownership of non-ASI settings without restoring their old values. This protection is sticky across updates: even an exact old installed hash cannot authorize whole-file restore/removal of those retained bytes. Uninstall applies the same migration without requiring a prior new Install. An unfinished legacy transaction involving an INI is refused before recovery writes; its current files, journal and backups remain for review. New transactions distinguish ASI-only operations from explicit-environment operations. Environment transactions record their exact key allowlist and retired owned overrides; recovery replays those narrow operations against the verified previous backup and checks the resulting digest before any rollback writes. A broad environment marker cannot authorize unrelated setting restoration. Unrelated file ownership/backups are unchanged.

Install overwrites every file in its installation plan, including manually replaced FSR DLLs and other supporting files, even without an explicit FSR Override selection. The default bundled source is reapplied when no source is selected. INI settings retain the narrow configuration policy above. Original files are backed up before replacement, with a durable transaction journal that also restores custom bytes if an update fails. Equal pre-existing files are not acquired as removal-owned files. Uninstall and obsolete-file cleanup preserve later external edits, and originals whose restoration is blocked retain retryable ownership. No broad-name upstream uninstaller is invoked. Preparation failures do not prevent the original game command from running.

## Entry points and runner contract

The Install and Uninstall choices use `remoteScript` with the existing Linux runner. The standalone Python commands are [install.py](scripts/install.py), [uninstall.py](scripts/uninstall.py) and [update-nightly.py](../optiscaler/scripts/update-nightly.py). They take the game directory as their argument. Edit [actions/bundle.py](actions/bundle.py) for action selection and host settings. The [shared builder](../shared/build_scripts.py) generates the Python commands and their Linux compatibility copies.

Explicit OptiScaler Proxy choices export `DLOR_OPTISCALER_PROXY` with the DLL basename. None exports nothing. Install appends the matching Wine override to the existing list in its pre-launch command, defaults to DXGI when the variable is unset or empty, and sets `SteamDeck=0`. The stock runner continues the original game command after helper failure, with the selected override still applied. All OFF fields are empty.

[actions/source.json](actions/source.json) pins the bundle repository and full revision independently of the catalog revision. Direct callers can override the source location with `DLOR_OPTISCALER_SOURCE_REPOSITORY` and `DLOR_OPTISCALER_SOURCE_REVISION`. The expected manifest hash remains fixed.

The Python entrypoint verifies the manifest SHA-256 before parsing its runtime map. It verifies the loader against that map and launches it from a private, read-only snapshot with isolated Python. The loader rechecks the manifest and compiles verified source bytes for the required modules, ignoring cached bytecode. Normal Install and Uninstall skip the legacy `nightly.py` module. Source downloads use bounded HTTPS requests with closed stdin. Verified files are published by rename within the private cache. The helper accepts symlinked home ancestors and rejects symlinks inside the cache.

A pinned command can reuse the runner cache offline. The source bundle and release payloads have separate caches. Each action keeps up to ten logs in its own folder under `~/.dlor/logs/`. The Linux runner keeps its own logs under `~/.dlor/logs/run/`. Logging failures leave the helper runnable. On interruption the entrypoint stops its child and cleans up the temporary snapshots. The runner retains the game's original arguments, stdin, inherited descriptors, environment and exit status, including when a helper fails.

### Compatible Nightly Upgrade

The existing **OptiScaler Nightly Upgrade** option retains ID `optiscaler-nightly-upgrade`, its name, priority `-1`, and empty OFF. Its ON field is only the standard file-backed `dlor/run` call. Install first prepares the pinned installation; the later Nightly script explicitly upgrades the core through the same ownership transaction. Successful Uninstall leaves no owned files, so the later upgrade is a no-op; an absent or changed owned proxy also refuses upgrading a partially removed installation. The Nightly script owns its source context and latest selection, without exposing orchestration variables to the game.

Nightly alone against a valid existing DLOR journal requires an unchanged owned proxy, retains the installed SDK/optimized/legacy FSR profile unless explicitly overridden, and uses the same transaction/backups/config policy as Install. Its retained profile uses the journal's exact artifact descriptors and selected archive members, not newly substituted profile pins or an implicit bundled fallback; legacy unmarked mirror provenance is also recognized. Only the core resolves fresh. Ownership is rechecked under the final write lock, so a concurrent Uninstall cannot become a fresh install. An empty DLOR journal is a no-op, not an invitation to run legacy copy logic. No fgmod DLL or overlay is copied into a DLOR-managed tree. After disabling Nightly Upgrade, the next ordinary Install uses the pinned core again.

Only a game with no DLOR journal can take the physical legacy fgmod updater path. It preserves the existing selected variant, supporting-DLL precedence, case-aware modern/flat layout, INI bytes, `OPTISCALER_CACHE_DIR` override and default temporary cache. It always fetches latest official core metadata, verifies archive SHA/size before extraction, and verifies extracted-cache inventories before reuse. It does not execute setup or DLLs. Do not use the separate legacy Install/Uninstall actions to manage a DLOR-owned game.

### Updating pins and runtime sources

Update exact asset descriptors in `scripts/downloads.json` after checking the intended official/versioned release and rehashing the complete downloaded bytes. Keep named FSR 4.1.1 selections on their selected tags; do not silently substitute a different driver release. Prefer versioned stable OptiPatcher URLs, not mutable `rolling` assets. If an upstream URL's bytes change, old pins deliberately fail closed until explicitly reviewed/updated; never accept a fresh hash for mismatched bytes automatically.

1. After editing pins or runtime modules, regenerate the JSON hashes with `python3 -I -B recipes/dlor-optiscaler/scripts/update-source-hashes.py`. Commit the updated runtime modules and `scripts/downloads.json` together.
2. Rerun that generator with `--source-revision <full-bundle-commit>` and, for a forked bundle, `--source-repository owner/repository`. Commit `actions/source.json` with the regenerated install, uninstall and nightly upgrade entrypoints (both Python and Bash). Later builds read the saved pin.
3. Run `pnpm scripts:build --verify-pins` and push both commits together. Re-import saved options after publication.

Action or index changes can keep the previous immutable bundle, provided its JSON and runtime bytes still match. No source context is added to the action commands. The generator does not touch shared runner/schema or `recipes.json`.

## Validation boundary

Run `python.exe -IB -m unittest discover -s recipes/dlor-optiscaler/tests -p test_windows_7zip.py -v`
for offline console checks. Set `DLOR_TEST_7ZR` to a local copy of the exact
manifest-pinned executable to include the BCJ2 integration test. It checks
the bytes before running a private copy and exercises managed preparation
and legacy nightly extraction with synthetic files and simulated HTTP responses.
No game or extracted payload runs.

The [pinned nightly](https://github.com/optiscaler/OptiScaler-nightly/releases/tag/nightly-20261231)
`OptiScaler_v10.0.1-pre1_20261231_248994c9.7z` matched the published size of
73,086,023 bytes and SHA256 `b242b9df1a7311bacdc3f0bac102183c1e515133ce45fb84ef038be9a38427c0`.
Its bundled `OptiScaler/custom/Custom Plugins README.txt` describes custom DLSSG
providers. A disposable nested game tree exercised Install, Upgrade, a simulated
metadata outage, ANR selection and removal with the verified archives and an inert
OptiPatcher fixture. No DLL, setup program or game was executed.

Offline tests also use explicitly synthetic PE/SDK fixtures for discovery, corruption, rollback, config ownership, source verification, and game-command handoff. Launcher tests execute the real DLO parser at commit `a3996e590b61f0a985a0182cb89278a4850e39f6` and the backend-installed, unchanged helper-only runner against harmless game/installer fixtures. To run them, set `DLO_CONSUMER_SOURCE` to a directory containing that revision's unmodified `run.py` and `shared.py`; their SHA256 values are checked. Run `python3 -I -B -m unittest discover -s recipes/dlor-optiscaler/tests -p 'test_*.py' -v` with the repository's Node toolchain/dependencies available. Source transfers, including failed/partial responses, are local fixtures; no mod or game binary is executed by these tests. Coverage includes no downloads or helper execution for default/explicit None and legacy toggle states, exact short action strings, Install/Uninstall/failure continuation and declared Wine policy, other DLO-managed Wine assignments, quoted/space/Unicode paths, argv/stdin/descriptor preservation, cold/warm/corrupt source caches, partial-transfer cleanup, home/cache symlink boundaries, logging retention/fallback, and untrusted bytecode. It does not claim the removed bootstrap's acquisition or parent-only cancellation semantics.

Source-selection fixtures additionally cover global preference/per-game override through that actual parser/runner, exact profile/member retention on standalone core upgrades, canonical verified-cache reuse without payload networking, legacy provenance migration, custom FSR library paths, foreign originals and user edits, preparation refusal, transactional rollback, and Uninstall without payload acquisition. Safety characterization tests were checked with deliberately removed guards in memory; no mutation is shipped.

These tests do not establish Steam Deck UI behavior, Wine DLL loading, GPU compatibility, image quality, frame generation, or performance. Real device/game validation remains necessary.

Upstream references: [OptiScaler installation](https://github.com/optiscaler/OptiScaler/wiki/Manual-Installation), [official nightly releases](https://github.com/optiscaler/OptiScaler-nightly/releases), [OptiPatcher](https://github.com/optiscaler/OptiPatcher), [AMD FidelityFX SDK](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/releases/tag/v2.4.0), [zgauthier2000 DLL release](https://github.com/zgauthier2000/fsr4-shader-performance-overrides/releases/tag/dll-2026-11-22), [Framegen source](https://github.com/xXJSONDeruloXx/Decky-Framegen), [third-party compatibility releases](https://github.com/xXJSONDeruloXx/OptiScaler-Bleeding-Edge/releases). Preserve the downloaded components' own license notices; this recipe does not relicense or redistribute their payloads.
