# Independent static-alpha qualification contract

This is the unchanged original static-solid acceptance example from the MIT
Craft a118abb source snapshot, now exercised through `dcc-mcp-effectcraft`.
Historical Craft results are retained separately and do not qualify this new
distribution or source head. Only future exact-source Linux CI can do that.

## Fixed work and independent oracles

- Own a new official EffectCraft0.16.0 CPU/headless stdio session through the
  official MCP SDK and a separate Core standalone HTTP service.
- Create `InteropAlpha`:320x200,30fps,1second; one centered96x64 red solid at
 50percent opacity. No footage, expressions, plugins, masks, LUT or OCIO file.
- Read composition/layer geometry, render transparent RGBA8 at time0, and save
  the native `.ecproj`. Close the owned session/Core listener normally.
- Start a fresh native/Core session, stage the original saved project, reopen,
  inspect and render again, then save under a new name. Require project and
  PNG bytes to match across sessions and the original project to remain intact.
- Independently decode every pixel: center straight RGBA[255,0,0,128] with the
  unchanged1-unit quantization tolerance; solid bounds[112,68,208,132]; all
  interior/outside/one-pixel-boundary-band pixels checked. Expected total alpha
  is786432 with the unchanged6468-unit quantization coverage allowance. Every
  nontransparent pixel must retain straight red RGB. A point or wrong extent
  that merely matches the old center samples fails.
- Publish the PNG using public Core FileAssetSyncStore. Its revision manifest
  stays path-free; stale expected revision must conflict without changing head.
  Materialize its exact hash beneath an operator-owned consumer root.
- Use the existing PdfCraft adapter source63e2cbd35c5b25a3b79b3fdedfcbd84c0c64fe5d
  and pinned official PdfCraft0.13.0 CLI for8 actual native calls: create/save/
  close, then fresh-process reopen/info/render/close. The PDF must retain the
  exact RGB and alpha soft-mask planes, one320x200point unrotated page.
- Native and independent Poppler white previews retain the predeclared full
  frame RGB MAE ceiling2. Poppler rasterizes at288dpi and samples every source
  grid cell at fixed(4*x+2,4*y+2), without filtering or dropping edge pixels.
  This same fixed contract previously passed; do not tune it after a failure.

## Source, lifecycle and evidence

Native runtime provenance pins the exact official tag, source, archive, sums,
CLI bytes and both source licenses/NOTICE in `runtime-qualification.json`.
Latest upstream0.17.0 is a separate, unqualified target; it is not silently
substituted for0.16.0. The fetcher uses the existing gh CLI, verifies before
execution and extracts only the CLI. It never installs or launches the editor.

The new native report identifies `dcc-mcp/dcc-mcp-effectcraft`, its supplied
reviewed source commit, installed independent distribution/version and script
hash. CI must pass `--adapter-source-commit` (or set
`DCC_MCP_QUALIFICATION_SOURCE_COMMIT`) to the exact PR head/main SHA. Record Core
and SDK versions, actual tools/list and raw load results. Resolve each live
tool uniquely using the currently advertised bare/namespaced name and reject
missing or ambiguous names. Do not reuse another service's temporary slug.

Every attempted native call and raw response is recorded before assertion;
cleanup errors stay separate from the original failure. Unknown outcomes are
not replayed. Case metadata distinguishes completed calls from failed attempts.
Artifact receipts cover published files only; no hidden work-copy is promoted
as an admitted project. The PDF helper is test-only, loaded from the pinned
consumer checkout without altering runtime Skill search/import paths.

Qualification does not prove Gateway registration (disabled in CI), desktop/
GUI binding, Windows native mutation support, full After Effects/project binary
compatibility, scene-linear/ICC/OCIO equivalence, a PyPI project or publication.
These are interoperability acceptance samples, not final promotional content.
No app binary, font, model or paid media belongs in the distribution.

## Opt-in CI invocation

The native job runs only on an explicit `workflow_dispatch` invocation for the
reviewed branch. Pull requests and pushes run fixture and package checks only.
The repository owner controls dispatch authorization and repository protection;
workflow conditions alone are not a security sandbox. Qualification verifies
that the declared adapter commit equals the checkout containing this script.

After the existing PdfCraft source/CLI qualification steps:

```sh
python scripts/fetch_qualification_runtime.py --output runtime/effectcraft
python scripts/native_acceptance.py \
  --effectcraft-cli runtime/effectcraft/effectcraft-cli \
  --effectcraft-provenance runtime/effectcraft/provenance.json \
  --pdfcraft-cli runtime/pdfcraft/pdfcraft-cli-0.13.0-linux-x86_64/pdfcraft-cli \
  --pdfcraft-source pdfcraft-proof \
  --adapter-source-commit <reviewed-full-source-sha> \
  --output evidence/native-effectcraft
```

The source CLI is never run by local unit tests. Fixtures and HTTP fault
injection prove only their labelled offline contracts. A new independent
package/native CI result must retain its own exact source/artifact evidence.
