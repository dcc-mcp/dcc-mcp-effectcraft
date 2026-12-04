# dcc-mcp-effectcraft

Independent candidate adapter for EffectCraft, a DCC-MCP Core-backed native
MCP candidate that is maintained separately from the frozen Craft provider.
It is a documentation-only repository today: no adapter source, package
metadata, release workflow or bundled vendor runtime is present. Nothing here
claims native qualification or an installable adapter yet.

## Scope and status

The reviewed profile covers static original solid layers in one bounded
project, headless CPU operation, and no GUI or desktop attachment, external
footage, expressions, scripts, plugins, file parameters, LUT or OCIO profiles.
Live schemas from the official host do not grant the full native catalog.
Unknown outcomes are preserved without replay, and Windows native mutations
fail closed.

The qualification target is official EffectCraft 0.16.0. A separate 0.17.0
observation is not an implicit qualification. Original half-alpha geometry,
RGBA data, saved and freshly reopened native projects, exact PdfCraft RGB and
SMask references, and declared preview tolerances are retained as acceptance
oracles. Inputs and oracles must not be changed to manufacture a pass.

One independent adapter entry point must not coexist with the frozen Craft
provider for effectcraft in a deployed profile; the Runtime owner chooses the
provider. This repository does not uninstall, update or migrate any profile.
No release, publisher, credential, tag, upload or visibility change is
authorized here. See [AGENTS.md](AGENTS.md) for the full candidate boundary
and [NOTICE](NOTICE) for upstream attribution.

## Install and enable the official CLI

dccmcp is the standard installation and enablement path for shell-capable
agents. The installer also provides `dcc-mcp-cli` as a compatibility alias.
Review the installer before running it. On Linux or macOS:

```bash
curl -fL https://raw.githubusercontent.com/dcc-mcp/dcc-mcp-cli/main/scripts/install-cli.sh -o install-cli.sh
cat install-cli.sh
sh ./install-cli.sh
```

On Windows PowerShell:

```powershell
Invoke-WebRequest https://raw.githubusercontent.com/dcc-mcp/dcc-mcp-cli/main/scripts/install-cli.ps1 -OutFile .\install-cli.ps1
Get-Content -Raw .\install-cli.ps1
& .\install-cli.ps1
```

Keep the CLI current with dccmcp update check and dccmcp update apply.
Use it to discover hosts and tools, review the returned JSON plan, then
execute only an approved installation:

```bash
dccmcp dcc-types
dccmcp list
dccmcp search --query "effectcraft solid layer" --dcc-type effectcraft
dccmcp describe <tool-slug>
dccmcp install --dcc-type effectcraft --json
dccmcp install --dcc-type effectcraft --execute --json
```

No dependency manifest exists in this repository, so no local `dcc-mcp-core`
version is declared or installed here. When an adapter implementation is
added, its manifest must require `dcc-mcp-core` 0.22.2 or newer and the shared
DCC-MCP Runtime must supply Python dependencies. The Core project retains its
Python 3.7 compatibility declaration; any future EffectCraft implementation
may require a newer language level only when its exact native qualification
needs it. See the
[adapter install runbook](https://dcc-mcp.github.io/dcc-mcp-core/guide/adapter-install-sop)
for verification, upgrade and removal steps.

## License

Adapter code and original acceptance geometry are MIT licensed; see
[LICENSE](LICENSE). Official EffectCraft code, fonts, models, media, codec
dependencies and ArtCraft marks retain their own conditions. No vendor
runtime is included in this repository.
