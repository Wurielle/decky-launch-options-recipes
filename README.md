# Decky Launch Options Recipes

Decky Launch Options Recipes is a collection of launch options recipes for
the [Decky Launch Options](https://github.com/Wurielle/decky-launch-options) plugin.

This plugin is mainly made for debugging purposes but can be used to allow easy installation of launch options in
coordination with [Decky Launch Options](https://github.com/Wurielle/decky-launch-options).

By default, the source of the recipes is the generated `recipes.json` file in this repo. You can point the recipes
source to a different file hosted anywhere so you can easily create your own set of launch options recipes.

> Make sure you **TRUST** the source of the recipes if you point to a different file. Decky Launch Options will ask you
> to review any launch option added but to be safe, only point to a `recipes.json` file you trust or that you can host
> and
> review yourself.

Recipe sources live in either `recipes/<name>.ts` or `recipes/<name>/index.ts`, and each source exports exactly one typed
recipe with an explicit, stable, unique hyphen-case `id` (for example, `lossless-scaling`).
Keep this identity unchanged when renaming its display name. The directory form can keep supporting files beside the recipe. `recipes.json` is generated from those sources
automatically, so there is no registry file to maintain. Shared recipe code and types live in `recipes/shared/`, which
the generator never treats as a recipe source.

## Store manifest

`store.json` describes the store:

```json
{
  "name": "My recipe store",
  "description": "Launch options maintained by my community.",
  "type": "github",
  "github": {
    "repository": "example/recipe-store",
    "branch": "dev"
  }
}
```

Edit `store.config.ts` to change the store's metadata. `pnpm recipes:build`
generates the metadata in `store.json` and the separate recipe array in
`recipes.json`, preserving recipe order and commit-pinned commands. Read
`recipes.json` from the repository and branch identified by the store metadata.
Do not edit either generated JSON file by hand. The standalone Recipes plugin
continues to use `recipes.json`.

For `type: "github"`, `github.repository` uses the `owner/repository` format and
`github.branch` identifies the source branch. The repository uses
`RECIPE_REPOSITORY_OWNER` and `RECIPE_REPOSITORY_NAME`,
matching the source of generated script commands. `RECIPE_BRANCH` supplies the
store's branch; local builds default to the checked-out branch. Detached builds
must supply it explicitly. CI uses the pull request's source branch or the push
branch, including branch names containing `/`.

For a local build, set the existing recipe environment variables and run:

```sh
RECIPE_REPOSITORY_OWNER=example \
RECIPE_REPOSITORY_NAME=recipe-store \
RECIPE_COMMIT_SHA="$(git rev-parse HEAD)" \
pnpm recipes:build
```

Run `pnpm test:store` for isolated generator checks, including fork metadata,
legacy recipe compatibility, branch handling, and reproducible output.

Here's what the generated recipes look like:

The following excerpt shows the OptiScaler action dropdown, two of its
upscaler choices, and the complete Lossless Scaling recipe.

```json
[
  {
    "id": "optiscaler",
    "name": "OptiScaler",
    "environments": [
      "linux",
      "decky"
    ],
    "launchOptions": [
      {
        "id": "optiscaler",
        "group": "",
        "name": "OptiScaler",
        "on": "",
        "off": "",
        "enableGlobally": false,
        "valueId": "optiscaler",
        "valueName": "None",
        "fallbackValue": true
      },
      {
        "id": "optiscaler-install",
        "group": "",
        "name": "OptiScaler",
        "on": "~/fgmod/fgmod %command%",
        "off": "",
        "enableGlobally": false,
        "valueId": "optiscaler",
        "valueName": "Install"
      },
      {
        "id": "optiscaler-uninstall",
        "group": "",
        "name": "OptiScaler",
        "on": "~/fgmod/fgmod-uninstaller.sh %command%",
        "off": "",
        "enableGlobally": false,
        "valueId": "optiscaler",
        "valueName": "Uninstall"
      },
      {
        "id": "optiscaler-upscaler-dx11-ffx-12",
        "group": "OptiScaler",
        "name": "OptiScaler Upscaler (Dx11)",
        "on": "OptiScaler_Upscalers_Dx11Upscaler=\"fsr31_12\"",
        "off": "",
        "enableGlobally": false,
        "valueId": "optiscaler-upscaler-dx11",
        "valueName": "FidelityFX / FSR4"
      },
      {
        "id": "optiscaler-upscaler-dx12-ffx",
        "group": "OptiScaler",
        "name": "OptiScaler Upscaler (Dx12)",
        "on": "OptiScaler_Upscalers_Dx12Upscaler=\"fsr31\"",
        "off": "",
        "enableGlobally": false,
        "valueId": "optiscaler-upscaler-dx12",
        "valueName": "FidelityFX / FSR4"
      }
    ]
  },
  {
    "id": "lossless-scaling",
    "name": "Lossless Scaling",
    "environments": [
      "linux",
      "decky"
    ],
    "launchOptions": [
      {
        "id": "lossless-scaling",
        "name": "Lossless Scaling",
        "on": "~/lsfg %command%",
        "off": "",
        "enableGlobally": false
      }
    ]
  }
]
```

Where the collection is an array of recipes containing an array of launch options.

## Supported recipe environments

Add an optional `environments` array alongside each recipe's `id`, `name` and
`launchOptions`. This example supports Windows and Linux in both the desktop
app and the Decky plugin.

```json
[
  {
    "id": "example-tool",
    "name": "Example Tool",
    "environments": ["windows", "linux", "decky"],
    "launchOptions": [
      {
        "id": "example-tool-overlay",
        "name": "Show overlay",
        "on": "EXAMPLE_OVERLAY=1",
        "off": "",
        "enableGlobally": false
      }
    ]
  }
]
```

Desktop checks for its operating system (`windows` or `linux`). The Decky
plugin requires both the operating system and `decky`. A Steam Deck can run
either OS. If the plugin cannot identify the OS, it shows only legacy recipes
that omit the field. Filtering leaves saved launch options and local profiles intact.

| `environments` | Desktop | Decky |
| --- | --- | --- |
| Omitted (legacy) | All | All |
| `["linux"]` | Linux | None |
| `["windows", "linux"]` | Windows and Linux | None |
| `["linux", "decky"]` | Linux | Linux |
| `["windows", "decky"]` | Windows | Windows |
| `["windows", "linux", "decky"]` | Windows and Linux | Windows and Linux |
| `["decky"]` or `[]` | None | None |

Use lowercase letters and digits with optional single hyphens between words.
Clients match IDs exactly and ignore unknown valid IDs, so a future host can
appear alongside a supported one. A malformed field such as `"decky"` or
`["linux", "decky", null]` excludes only that recipe when reading a catalog. The build
reports invalid declarations in source before replacing the generated files.
Keep the full array in `recipes.json` so all hosts can use the same catalog.

I reserve the right to update the recipes at any time for my own testing. I recommend cloning this repo or adding the
example above to a gist and point the recipes source to it inside the plugin.

## Installation

* [Download](https://github.com/Wurielle/decky-launch-options-recipes/releases) `decky-launch-options-recipes.zip` and
  import it
  in Decky Loader
* Or copy the link to `decky-launch-options-recipes.zip` and import it in Decky Loader

> **Note:** You might need to enable `Developer mode` in the Decky Loader settings

## Contributing

I welcome contributions!

If you want to create a recipe, add either `recipes/<my-recipe-name>.ts` or `recipes/<my-recipe-name>/index.ts`. Export a
single object that satisfies the `Recipe` type. Use the directory form when the recipe has supporting files such as
scripts.

### Python recipe scripts

Write each command in `recipes/<recipe-name>/actions/<script-name>.py`. Define
`action(args, log_path)` and return an integer exit status or `None` for success.
The runner passes the game installation directory as the first argument. It can
be empty, so validate it before using it as a path. The optional log path is for
background tasks that outlive the command. Regular output and errors are logged
automatically, with the newest ten logs kept per command.

Use `actions/common.py` for code shared between a recipe's actions. Commands that
load a verified multi-file bundle use `actions/bundle.py`, `actions/source.json`
and a recipe-local `scripts/update-source-hashes.py` generator. Its runtime pin
can differ from the catalog revision. Follow the recipe's instructions when
changing those pinned modules.

`pnpm recipes:build` runs `pnpm scripts:build` automatically before compiling
the recipes and generating the catalogs. Run `pnpm scripts:build` on its own
to refresh only the scripts. On push, GitHub Actions commits any new or changed
entrypoints and updated download manifests before pinning the catalogs to that
commit. Pull request builds validate the generated files without pushing.

Use `pnpm scripts:build --verify-pins` to run the publication check locally.
It requires the pinned commits in Git history and compares each generated
manifest and its runtime hashes with the exact blobs at that revision.
An ordinary script build still supports preparing a new bundle offline.
Commit the runtime and manifest first, then repin `actions/source.json` and
commit the regenerated commands. Push both commits together so the workflow
can verify the pins before publishing.

- `scripts/<script-name>.py` is a standalone Python command. A runner can
  download this file alone and run it with `python3 -I -B`.
- `scripts/<script-name>.sh` is the Linux compatibility file. The installed
  launcher fetches just one shell file, so the generator includes the same
  Python source verbatim after a Steam environment cleanup step. This keeps
  pinned commands usable offline with a warm cache.

Use `pnpm test:scripts` to check regeneration and run every Python entrypoint
with `--help`. Linux also exercises each Bash adapter. To inspect an individual
command without launching the game, run

```sh
python3 -I -B recipes/<recipe-name>/scripts/<script-name>.py --help
```

The Python command runs in a separate process and exits before the runner
continues the game. Individual commands may require platform-specific host tools.

### Windows recipe commands

DLO can fetch the pinned `recipes/<recipe-name>/scripts/<script-name>.py`
directly. Pass the installation directory as a single argument to embedded
CPython 3.14. For example, in PowerShell, with the paths in variables, run

```powershell
& $pythonExe -IB $scriptPath $gameDirectory
```

Use the Python file alone for the entrypoint. Bundled commands still verify
and cache their own pinned dependencies. They use Windows curl for HTTPS.
Logs are UTF-8 under `%USERPROFILE%\.dlor\logs\<recipe-name>\<script-name>`.
Linux-only actions report a skip on Windows and exit successfully.

For development, a Windows checkout must exclude the literal wildcard
directory under `presets/steam`. The catalog builder does not read presets.
Set `$env:PYTHON` to the full path of the embedded `python.exe` if it is
outside PATH. Run `pnpm scripts:build` and `pnpm test:scripts` from the root.
The Windows checks use temporary profiles, local bundle snapshots and
synthetic directories to exercise no-ops and expected refusals offline.

### Recipe tests

Keep recipe-specific tests under `recipes/<name>/tests/`. Run discovery from the
repository root; shared runner, generator, and plugin suites remain under `scripts/`.

```sh
python3 -I -B -m unittest discover -s recipes/decky-launch-options/tests -v
python3 -I -B -m unittest discover -s recipes/mfg-unlocker/tests -v
python3 -I -B -m unittest discover -s recipes/non-steam/tests -v
python3 -I -B -m unittest discover -s recipes/optiscaler/tests -v
python3 -I -B -m unittest discover -s recipes/reframework/tests -v
```

The OptiScaler settings tests require Node and the pinned pnpm on `PATH`.

### Remote script launcher

The plugin installs `~/.dlor/run`, a utility for downloading and running remote scripts
hosted in the same repository as `recipes.json`. Use it in launch options:

```sh
~/.dlor/run <recipe-name> <script-name> [commit-sha] -- %command%
```

The Linux launcher downloads `recipes/<recipe-name>/scripts/<script-name>.sh`.
Omit the extension from the command. A full commit SHA pins the version and enables command caching
under `~/.dlor/cache/commands/`. Cache keys include the exact repository, full SHA,
recipe, and script. Warm pinned commands run without a network request, including
offline. Before execution the runner checks SHA-256 on a private copy; missing or
corrupt entries are downloaded again. Failed, empty, or invalid-shell downloads
are never executed or published. Per-key locks serialize acquisition, and complete
script/checksum pairs are published by an atomic directory rename.

The checksum is recorded from the first successful HTTPS download. It detects
later cache corruption, but is **not independent authentication** of that first
download and does not protect against someone able to replace both the script and
its checksum. Cache directories must belong to the current user; cache-internal
symlinks are not followed. The runner uses Bash, curl, GNU coreutils, and `flock`.

Omitting the SHA always downloads from the mutable `dev` branch, without cache
reuse or stale/offline fallback. In both modes the game starts even if acquisition
or the helper fails, with its original arguments and Steam environment.

This behavior requires updating the plugin that installs `~/.dlor/run`; merely
refetching/importing recipes does not update an already installed runner. Existing
pinned launch options work unchanged once the updated runner is installed. Cached
commands have no expiry; removing `~/.dlor/cache/commands/` between launches clears
them without changing recipe payload caches.

In recipe sources, use `remoteScript(recipe, script)` from
`recipes/shared/remote-script.ts` to generate a pinned command.
For forks, prefix the command with `DLOR_REPOSITORY="owner/repository"`;
the generator does this automatically for builds from another repository.

Runner logs are saved to `~/.dlor/logs/run/`.

### Remote Steam UI testing

With SSH access to the test device and Steam's CEF debugging endpoint available
on its loopback port 8080, install dependencies and use Playwright to control the
running Steam UI:

```sh
CONSOLE_SSH_HOST=<ssh-alias> pnpm console:ui pages
CONSOLE_SSH_HOST=<ssh-alias> pnpm console:ui snapshot
CONSOLE_SSH_HOST=<ssh-alias> pnpm console:ui screenshot
CONSOLE_SSH_HOST=<ssh-alias> pnpm console:ui click-text "Manage recipes source"
```

The helper opens a temporary SSH tunnel and disconnects after each command without
closing Steam. Screenshots default to `.generated/console-ui/latest.png`.
Set `CONSOLE_UI_PAGE` to another title from `pages`, or `CONSOLE_CDP_PORT` if needed.
Run `pnpm console:ui help` for mouse, keyboard, text entry, and diagnostic commands.
Keep screenshots and device credentials out of commits. Run offline frontend
regression checks with `pnpm test:frontend`.

For a real paste regression check, open **Manage recipes source** and copy a recipe
URL on the test device, then run `pnpm test:console-clipboard` with the same SSH
host setting. It clears the field, clicks the installed plugin's Paste button,
checks non-empty saved text, captures the result, and restores the original source.

### Build-time environment variables

Recipe string fields can use `{{env:VARIABLE_NAME}}` placeholders. The recipe generator replaces each placeholder with
the matching environment variable and fails when a required variable is missing.

The GitHub workflow provides the source repository owner, repository name, and commit as
`RECIPE_REPOSITORY_OWNER`, `RECIPE_REPOSITORY_NAME`, and `RECIPE_COMMIT_SHA`. This allows recipes to reference files
from the exact repository revision containing the generated scripts. The workflow
pushes the script and catalog commits together after validation.
`RECIPE_BRANCH` supplies the source branch recorded in `store.json`.
