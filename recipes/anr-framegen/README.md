# OptiScaler FrameGen ANR

**Addon only.** This toggle adds the Frame Generation provider from ANR v0.2.1 to an
**already installed and working OptiScaler with custom FG provider support**.
It never installs, upgrades, replaces, or removes OptiScaler, its injection proxy,
Wine overrides, ASI settings, upscaler settings, or game environment.

## Use in Decky Launch Options

Import **OptiScaler FrameGen ANR** in the **OptiScaler** group. Its dropdown has
**None / Install / Uninstall**, with **None** as the inert default. Select **Install**
for the game and launch normally. Preparation runs unattended before the game,
using the stock `remoteScript` / `~/.dlor/run` helper contract. No executable picker,
desktop dialog, running process, manual addon build, or separately enabled
dependency is required. Select **Uninstall** and launch again to remove unchanged
owned files and restore still-owned settings. Selecting **None**, deselecting an
action, or disabling the dropdown does nothing; it does **not** uninstall ANR.
Close an already running game before changing installation actions.

The shared dropdown ID is `optiscaler-framegen-anr`; its choice IDs are
`optiscaler-framegen-anr-none`, `optiscaler-framegen-anr-install`, and
`optiscaler-framegen-anr-uninstall`.

The same dropdown is included in **DLOR OptiScaler**, with independent
`dlor-optiscaler-framegen-anr-*` choice IDs and
`valueId: dlor-optiscaler-framegen-anr`. Its Install runs after the DLOR core and
any selected Nightly Upgrade; its Uninstall runs before core removal. Both
dropdowns manage the same per-game add-on, so select actions through one of them.

If you imported the earlier Boolean option (`anr-framegen`), remove that saved
option before importing this dropdown: recipe re-import does not delete retired
saved IDs. Removal of the saved option is not the uninstall action; select the new
**Uninstall** choice if you want to remove an existing managed ANR installation.

**Turn on DLSS/NVIDIA frame generation in the game's own settings.** This selects
ANR as that provider; it does not add native DLSSG input support to games without
it. It does not force FG enablement, multipliers, GPU spoofing, or presets.
The shipped ANR defaults remain unchanged, including `model_size=large` and
`max_generated=5`; those defaults are not proof of a selected or working 6X mode.
Restart the game after changing provider settings.

### Existing OptiScaler capability prerequisite

Select **Install** in the updated DLOR OptiScaler recipe before ANR. Its
[December 31 nightly](https://github.com/optiscaler/OptiScaler-nightly/releases/tag/nightly-20261231)
supports custom DLSSG providers. Nightly Upgrade is optional. ANR never installs or
upgrades the core itself. If DLOR's journal records the previous October 25
archive and its proxy still matches the installed hash, ANR stops before fetching
the addon. That build predates [custom DLSSG support](https://github.com/optiscaler/OptiScaler/commit/941ce6a1c12f16fec5dfec2898a027fdce06dd2c).
Other installations must support custom providers. Version labels alone cannot
establish compatibility.

**ANR Install takes priority for the four FrameGen settings below.** Each
launch applies them after core Install and Nightly Upgrade, even with a
**DLSSG input + XeFG output** preset, a **No Frame Generation** output or
an in-game save. Your profile choices stay intact. To use XeFG again, select
ANR **Uninstall** and keep the desired core preset selected. OptiScaler
[disables the separate output for NvngxFG](https://github.com/optiscaler/OptiScaler/blob/248994c93b947bc2974b9e40ccb0fc55701659a0/OptiScaler/dllmain.cpp#L1896-L1897).

ANR leaves `[FrameGen] Enabled` alone. In this build
[NvngxFG selects the provider directly](https://github.com/optiscaler/OptiScaler/blob/248994c93b947bc2974b9e40ccb0fc55701659a0/OptiScaler/framegen/nvngx/Nvngx_FG.cpp#L1786-L1795)
and [the game's DLSSG mode controls generation](https://github.com/optiscaler/OptiScaler/blob/248994c93b947bc2974b9e40ccb0fc55701659a0/OptiScaler/hooks/Streamline_Hooks.cpp#L1605-L1679).
Enable DLSS Frame Generation in the game and avoid a zero interpolation
count override, which can switch it off.

If a core preset first ran while ANR was active, its own rollback value can be `nvngxfg`.
After removing ANR, selecting **None** can therefore bring that input back
when the core retires the preset. Choose **Auto** for FrameGen Input and
Output with core Install selected to explicitly reset both on every launch.

## Discovery, placement and configuration

The selected Steam installation directory is canonicalized once, accepting a
symlinked game root or Steam-library ancestor. Its physical directory supplies the
ownership/lock identity, so alternate library aliases share one installation.
Discovery then searches that tree recursively, matching `OptiScaler.ini`
case-insensitively. Exactly one anchor must exist. Its containing directory is
treated as the existing OptiScaler proxy/config directory **P**. No game EXE or
running process is needed. Multiple anchors, ambiguous path components, duplicate relevant INI
sections or keys, unsupported encoding and unsafe destinations are refused.
Discovery skips unrelated links such as ReShade assets without traversing them.
It warns and skips a descendant directory it lacks permission to open. The root
must remain accessible and the single visible INI must match any recorded anchor.
A linked INI, library directory, custom provider destination or owned file is
refused. These checks also cover Windows junctions.

The effective library root **M** follows the inspected native loader:

- Missing/empty/`auto` `[Libraries] OptiDllPath`: use **P/OptiScaler** if a directory,
  otherwise **P**. Filesystem matching is case-insensitive.
- An explicit relative path resolves against **P**, not the launch working
  directory. A nonexistent/non-directory selected path falls back to **P**,
  matching native initialization rather than the bundled shell installer's
  approximation.
- Absolute POSIX and Wine `Z:` paths are supported only when contained in the
  selected game tree. Unknown Wine drive mappings, `..` traversal, paths outside
  the game, and redirected/ambiguous paths are refused. Paths are not rewritten.

Install verifies and places only the **45** files in
`M/custom/Apex Neural Rendering/dlssg/`, including model packs, tables,
`nr_fg.ini`, `vulkan_requirements.ini` and `nvngx_dlssg.dll`. The game's own DLL
is untouched. The official addon also contains SR/RR. This recipe skips those
files, leaves shared `dlss/` content alone and does not change the upscaler,
FSR Agility SDK or dynamic resolution. No upstream installer runs.

After Uninstall, ANR's native bridge can leave runtime files beside the
provider. A pre-existing unowned `dlssg/` must contain only one or more
of these items for Install to proceed.

- Regular, single-link logs named `nr_fg-YYYYMMDD-HHMMSS.log`.
- An empty `bridge/` directory.
- On Windows, a regular, single-link `anr-vkloader.dll` byte-identical to
  `vulkan-1.dll` in the directory returned by `GetSystemDirectoryW`.

These items stay unowned and survive Uninstall. On fresh Install or migration,
links and unexpected entries block acquisition. A mismatched or unverifiable DLL also blocks acquisition,
including on Linux where the helper has no trusted Windows system copy.
With the game closed, inspect and move any unverified leftovers out of
`dlssg/` before retrying. Keep any unrelated files backed up.

Repeat Install of an owned provider checks individual managed paths and leaves
unowned additions such as backups and runtime DLLs alone. A successful repair
does not verify those additions. Case-only renames of owned files are supported,
but collisions and linked targets are refused.

Only these settings are written, without quotes or inline comments:

```ini
[FrameGen]
FGInput=nvngxfg
FGNvngxReplacement=Apex Neural Rendering
DisableHudless=false
FGOutput=auto
```

V.B19 used the provider name `Apex Neural Rendering FG`. Install migrates an
owned provider to the new directory, switches the owned selector, then removes
unchanged old files. Edited `nr_fg.ini` is copied into the new provider while
the original remains in place. Recovery checks the saved copy's digest and
destination even if the original has since changed. Other modified files stay at their old paths.
Uninstall can remove an old installation directly without downloading either ZIP.

V.B19 and v0.2.1 require `DisableHudless=false`. Install reapplies these four
settings over stale menu selections. It keeps displaced edits for Uninstall
and retains the earlier rollback values across formatting changes and repairs,
including when a rewritten INI omits `FGOutput`.

Native custom-provider discovery scans `M/custom/<name>/dlssg/nvngx_dlssg.dll`.
No registration file, ASI loader, `Plugins.Path`, or generic DLSS DLL override is
needed. The upstream installer record `anr_optiscaler_addon.json` is not registration
and is not fabricated here.

## Reversibility and failure handling

- Ownership and version/release/member provenance live in a private per-user
  cache keyed by the absolute game directory. Per-game advisory locks serialize
  this recipe's operations. No shared runner or other recipe is modified.
- A durable write-ahead transaction records original/desired bytes **before**
  game changes. Every operation is preflighted. Retry completes an interrupted
  plan only when files still match its recorded before/after state. Recovery
  validates a four-key activation policy. Earlier two- and three-key plans
  retain their original scope, including on Uninstall.
  Conflicting foreign changes fail closed, retain the journal, and require
  resolving that conflict; they are never silently overwritten.
- ON installs payloads before selecting ANR. OFF restores configuration before
  removing payloads. Atomic replacements are synced and preserve the current
  INI's ordinary permission bits even under a restrictive umask.
- With no intervening edit, OFF restores exact original INI bytes, including BOM,
  line endings, whitespace, missing keys/section, and final-newline state. With
  edits, it restores only settings that still match the installed values,
  including values reformatted by Save Settings. Later changes are retained.
- Install updates an existing recipe-owned installation through the same
  transaction, replacing only unchanged owned payloads with unchanged permissions.
  Edited `nr_fg.ini`, other changed payloads, and permission changes are retained
  with their previous release hashes/provenance, not adopted as new bytes. New
  release-member collisions are refused, even for identical foreign files.
  Removal and interrupted-transaction recovery validate the private journal's
  recorded official-addon descriptor/member paths, sizes and hashes rather than
  requiring equality with today's manifest. Future pins need no release-specific
  uninstaller or growing runtime allowlist. The local ownership journal is trusted
  as a record of earlier acquisition, not as a publisher signature; malformed or
  out-of-scope records fail closed. V.B14 → V.B19 is regression-tested.
- Changed owned files, changed payload permission bits, logs, and foreign additions
  survive OFF. Only known empty directories created by this recipe are pruned.
  Retained files make a later fresh ON a foreign-directory collision rather than
  silently reacquiring ownership. Existing modified provider/configuration files
  are not reset by repeated ON; the log reports preserved modified files on OFF.
- Changing `OptiDllPath` while owned makes ON refuse a move. OFF uses the recorded
  old destination and preserves the user's new path setting. Renaming the game
  directory/INI or deleting ownership records is not an automatic migration.
- OFF never downloads or unpacks the addon. Verified source/ZIP caches persist
  across OFF. Cold source acquisition may still be needed for OFF; the stock
  runner can reuse a cached commit-pinned entrypoint.
- Auxiliary failures return nonzero and are logged; the stock runner continues
  the game. Failure does not prove the game is compatible or that frame generation
  works. Locks protect cooperating recipe invocations, not a malicious same-user
  process racing filesystem operations. No gameplay/performance result is claimed.

Logs: `~/.dlor/logs/anr-framegen/{install,uninstall}/<timestamp>.log`, newest 10 per
action. Logging is best-effort; unavailable/unsafe log paths use the console.
ANR's own logs, when generated by the game, are beside its `dlssg/nr_fg.ini`.

## Acquisition and provenance

`./scripts/downloads.json` contains the official URL, version, size, full SHA256,
ANR code revision, and each installed member's size/digest/path. Normal ON fetches
only the official **v0.2.1 OptiScaler addon**, size **75255241** bytes, SHA256
`8d9d6e56d27bfa79dd74ebd11b536b543c933857a685e1082d47db74f21c6dd4`.
The manifest records the build revision from `anr_package.json`.

The archive and every selected member are verified; unsafe archive paths/types,
symlinks, privileged modes, encryption, and case-colliding entries are rejected.
This matches published release bytes; it is not a publisher signature or vendor
endorsement. No OptiScaler core, Python package, setup program, or additional model
is acquired.

The standalone [install.py](scripts/install.py) and [uninstall.py](scripts/uninstall.py)
commands take the game directory as their argument. The generator uses
[actions/source.json](actions/source.json) to pin the bundle repository and
revision. Each command verifies a private read-only snapshot of the JSON
manifest, then verifies a private copy of `loader.py` against the manifest
before starting isolated Python. The loader rechecks both files. The generated
Linux compatibility copies run the same Python commands with Steam environment
cleanup scoped to the helper.

### Licensing boundary

The inspected addon supplies **no explicit ANR license/redistribution grant**.
OptiScaler's GPL license does not establish ANR's license. This recipe fetches
unchanged official release bytes directly to the user's machine, records provenance in
the ownership journal, and does not bundle, mirror, modify, or redistribute the
ANR binaries or copy the upstream installer implementation. No consent or terms
acceptance is invented. This is a technical integration, not legal clearance for
repackaging. Obtain publisher clarification before redistributing ANR artifacts.

Upstream inspected contracts:
[release](https://github.com/apex-compute/ANR/releases/tag/v0.2.1), addon
`README.txt`, `install.sh`, `install.ps1`, `anr_package.json`; native
[Config.cpp](https://github.com/optiscaler/OptiScaler/blob/2fff542e78e257a1e4ff5a1e21a69a166c78c335/OptiScaler/Config.cpp#L836-L867),
[dllmain.cpp](https://github.com/optiscaler/OptiScaler/blob/2fff542e78e257a1e4ff5a1e21a69a166c78c335/OptiScaler/dllmain.cpp#L1703-L1723),
[CustomProviders.h](https://github.com/optiscaler/OptiScaler/blob/2fff542e78e257a1e4ff5a1e21a69a166c78c335/OptiScaler/misc/CustomProviders.h),
and [Nvngx_Custom.cpp](https://github.com/optiscaler/OptiScaler/blob/2fff542e78e257a1e4ff5a1e21a69a166c78c335/OptiScaler/framegen/nvngx/Nvngx_Custom.cpp).

## Maintainer verification and publication boundary

Tests use synthetic fixtures and verified official archives without executing
DLLs, setup scripts or games. Set `TMPDIR` to a private temporary directory.
The three archives are external test inputs.

- `ANR_TEST_ARCHIVE` defaults to `$TMPDIR/anr-0.2.1-optiscaler-addon.zip`.
- `ANR_TEST_B19_ARCHIVE` defaults to `$TMPDIR/anr-fg-V.B19-addon.zip`.
- `ANR_TEST_PREVIOUS_ARCHIVE` defaults to `$TMPDIR/anr-fg-V.B14-addon.zip`.

Only tests use the historical descriptors in `tests/fixtures/`.

```sh
python3 -I -B -m unittest discover -s recipes/anr-framegen/tests -v
node_modules/.bin/tsc -p tsconfig.recipes.json --noEmit
```

Run `python3 -I -B recipes/anr-framegen/scripts/update-source-hashes.py` to
prepare the runtime. Commit the reviewed `loader.py` and `downloads.json` bytes
together. Update the pin with

```sh
python3 -I -B recipes/anr-framegen/scripts/update-source-hashes.py --bundle-revision <full-runtime-bundle-commit>
```

Commit `actions/source.json` with the regenerated install and uninstall
commands (both Python and Bash). Run `pnpm scripts:build --verify-pins` and
push both commits together. An ordinary rerun retains the saved revision.
The generator never commits, fetches, or builds `recipes.json`.
Verify published bundle availability and the
actual DLO consumer/stock-runner path, then generate the catalog against a source
commit containing the repinned entrypoints. File-preparation and launcher tests
do not establish native initialization, GPU compatibility or gameplay results.
