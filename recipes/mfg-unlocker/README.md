# MFG Unlocker for DLOR OptiScaler

Use this per-game add-on with **DLOR OptiScaler** on Windows x64 or for Windows
games on Linux/Proton. It requires a working DLOR-managed upstream OptiScaler 10
nightly from 2026-11-22 or later. The pinned DLOR core meets this requirement.
Legacy fgmod, OptiScaler 0.9 and unmanaged installations are unsupported.
[Upstream installation instructions](https://github.com/dashdogy/MFG-Unlocker/blob/v1.8.2/docs/optiscaler.md)
describe the supported routes and features that require a separate fork.

## Setup

1. Close the game. Remove other copies of MFG Unlocker, including renamed proxy
   DLLs. Other frame generation plugins may conflict at runtime.
2. Select **DLOR OptiScaler → Install** for the game. Keep ASI loading enabled.
   Import the separate **MFG Unlocker** recipe and select **Install/Update** in
   the **DLOR OptiScaler** group. Launch normally. The core and optional Nightly
   Upgrade run before the plugin. Repeat launches check the installed file.
3. For XeMFG in a compatible DirectX 12 game, select a working FrameGen input
   and **XeFG** output in **DLOR OptiScaler**. Enable frame generation as
   required by the input, such as DLSS Frame Generation in the game's settings
   for DLSSG input. Restart after changing routes. Check the actual multiplier
   in OptiScaler. **Backspace** opens MFG Unlocker's menu.

**None** is the default. Deselecting or choosing None leaves installed files
in place. **Uninstall** runs before core removal and removes only the recorded,
unchanged `MFGUnlocker.asi`. It also works after the INI or core is gone.
User settings, edited plugins, other files and download caches remain. Inspect
a retained edited plugin manually before reinstalling.

## Multiplier and runtime limits

The existing **OptiScaler FrameGen XeFG MFG Multiplier** dropdown writes
`OptiScaler_XeFG_InterpolationCount` through the core. One frame is real, so
2× through 6× request one through five generated frames. **5× writes 4** and
**6× writes 5**. None emits nothing and Auto requests the runtime default.
With Dynamic MFG the multiplier is a ceiling. A game-controlled count can take
precedence. Installing this plugin changes no FrameGen, ASI or Wine settings.

The selection is a request. Support varies by game, input, GPU, driver and
XeFG/XeLL versions. ReShade's DXGI proxy can prevent some frames reaching the
display at 5× and 6×. The upstream nightly's direct XeFG output does not
provide Vulkan XeMFG. Upstream describes a separate DLSSG replacement route in
[the XeMFG guide](https://github.com/dashdogy/MFG-Unlocker/blob/v1.8.2/docs/xemfg.md).
Upstream excludes anti-cheat games. The recipe performs no anti-cheat checks.
Installation tests do not establish gameplay or Proton compatibility.

## Files and recovery

The helper requires an active DLOR installation and checks the proxy against
its per-game journal. When the game already had an identical proxy, DLOR leaves
it unowned. In that case the helper verifies it against the cached package
receipt for the installed nightly. Run **DLOR OptiScaler → Install** again if
the receipt is missing. MFG Unlocker never takes ownership of the proxy.

Relative `[Plugins] Path` values resolve from the proxy directory.
Auto uses `plugins` under `[Libraries] OptiDllPath`, normally
`OptiScaler/plugins`. Run core Install first to apply environment overrides and
prepare the directory. Explicitly disabled ASI loading stops installation.
Auto requires nightly-20261221 or newer. Uninstall before changing paths.
Links, ambiguous paths and foreign destinations block installation.
Duplicate checks cover known names and byte-identical copies
of the pinned plugin in the game root, proxy, support and plugin directories.
Older renamed DLLs elsewhere can escape detection.

The only release download is
[`MFGUnlocker-v1.8.2.zip`](https://github.com/dashdogy/MFG-Unlocker/releases/tag/v1.8.2).
Both the ZIP and its root `MFGUnlocker.dll` must match the published SHA-256
values pinned in [the install action](actions/install.py). Only that DLL is
written as the ASI. No proxy, additional SDK, fork, installer or extra archive
member is installed. See [upstream notices](https://github.com/dashdogy/MFG-Unlocker/blob/v1.8.2/NOTICE.md).

Under `~/.dlor`, verified payloads live in `cache/mfg-unlocker/`, ownership
records in `state/mfg-unlocker/<game-hash>/` and diagnostics in
`logs/mfg-unlocker/<action>/`. Preserve the ownership record for updates and
removal. After a pin changes, refresh the recipe and select Install/Update.
To run the offline suite from the repository root, use `pnpm scripts:build`
then `python3 -I -B -m unittest discover -s recipes/mfg-unlocker/tests -v`.
