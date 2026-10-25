# Independent EffectCraft MCP adapter

This unpublished `0.1.0.dev0` package owns one EffectCraft standalone service.
It reuses DCC-MCP Core's public server/Skill APIs, its AssetSync revision contract
and the official MCP SDK. It has one module, console command, adapter entry point
and packaged Skill; it does not depend on Craft or a sibling product adapter.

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

This adapter requires `dcc-mcp-core>=0.22.2,<0.23.0`. The shared DCC-MCP
Runtime supplies Python dependencies. The adapter uses Python 3.10 or newer
for the official MCP SDK; this does not change Core's Python 3.7 declaration.
See the [adapter install runbook](https://dcc-mcp.github.io/dcc-mcp-core/guide/adapter-install-sop)
for verification, upgrade and removal steps.

## Candidate service and validation

```sh
dcc-mcp-effectcraft info
dcc-mcp-effectcraft doctor --cli /approved/path/effectcraft-cli
dcc-mcp-effectcraft serve --cli /approved/path/effectcraft-cli --workspace /owned/output
```

Doctor is filesystem-only. An explicit executable or bounded Launcher location
hint is not provenance or a native/GUI connection. Serve owns a new headless CPU
session with the official `mcp --empty` and explicit automation read/write roots.
Native identity/schema handshake precedes Core readiness. Core supplies the
loopback listener and service lifecycle; the Skill publishes product-scoped tools.
Reuse an approved shared DCC-MCP Runtime instead of installing an interpreter.

The reviewed surface creates a bounded composition and original solid layer,
sets static opacity, saves/freshly opens admitted self-contained JSON `.ecproj`
and renders metadata-only PNG output. Effects, expression/keyframe execution,
external footage/proxies, scripts, plugins, file parameters, LUT/OCIO and generic
commands are excluded. The live catalog remains describable without granting
unreviewed execution. Input projects are checked against the static model, not
claimed as arbitrary After Effects/EffectCraft format support.

Product operations serialize preparation, native calls, admission and publication.
Outputs are validated and the exact admitted snapshot is create-new published.
Native completed errors remain errors; timeout/EOF/uncertain publication revokes
reuse without retry or reconnect. Private-file safeguards require POSIX dir_fd,
nonblocking no-follow and create-new semantics. Windows mutations fail closed.
Official roots are file access restrictions, not an OS sandbox against peers.

The exact source qualification remains EffectCraft0.16.0/
9581b53c3f8945683252af0eb5fac79e0e43aed4. Upstream0.17.0/
362474a843ddb67555d4c2d19ad6a590388aad0e was observed on2026-10-25, but is not
qualified by this candidate. Qualification is a separate root-controlled Linux
CI job using pinned official archive/CLI/license hashes. It repeats the original
96x64 half-alpha red solid in320x200, save/fresh reopen, exact RGBA/geometry and
the existing PdfCraft consumer's RGB/SMask and fixed-preview contract. Craft's
historical qualification is provenance, not evidence that this new wheel ran.

Unit tests use actual SDK/Core and fixture peers only. GUI, Windows native edits,
Gateway registration, ICC/OCIO, full After Effects binary compatibility, PyPI
ownership and public distribution are separate unverified claims. No release
workflow, publisher, credential, tag, merge or upload is created by this source.

Before a future Runtime installation, select exactly one distribution providing
the `effectcraft` entry point. The preserved Craft wheel offers the same product
ID; it must not be silently coinstalled or removed. This source does not migrate
or alter a deployed Runtime/profile or the frozen Craft PR.

Adapter code and original acceptance geometry are MIT. Product-local SDK/file
policies retain source attribution in NOTICE. Official release MIT/Apache/NOTICE
and third-party/font/codec/mark terms remain separate; application licensing does
not establish whole-bundle free redistribution. No native binary/font is bundled.
