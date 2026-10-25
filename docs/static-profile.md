# Static-solid profile and source boundaries

This candidate admits a small self-contained subset of native EffectCraft JSON.
It does not claim to validate every valid `.ecproj` or accept all files that the
official application can open. Its closed field sets intentionally reject other
legitimate upstream features until a separate reviewed workflow needs them.

The exact official source was read with the existing gh CLI at v0.16.0 commit
`9581b53c3f8945683252af0eb5fac79e0e43aed4`. Byte counts, SHA256 and immutable
source links are in `profile-source-receipts.json`:

- `crates/project/src/lib.rs`: schema2, Project/ProjectSettings/Comp/Layer,
  Solid, ItemKind and their serde model. This source includes file footage,
  3D/model layers, OCIO, render templates/preferences and other capabilities
  deliberately outside this adapter's closed static-solid field sets.
- `crates/project/src/props.rs`: numeric/bool static values and property groups;
  expressions, keyframes, Effect groups and File UI parameters are rejected.
- `crates/time/src/lib.rs`: Tick uses254016000000units per second; FrameRate
  uses a numerator/denominator. Bounds are enforced before native open.

The committed positive fixtures are original DCC-MCP acceptance work captured
from the historical qualified Craft a118abb example's fresh reopen, rather
than upstream source files. They establish a concrete positive regression,
not comprehensive model coverage or native qualification of this new package:

- `tests/fixtures/static-alpha.ecproj`: the320x200,30fps,1second composition
  with one centered96x64 red solid at50percent opacity, schema2.
- `tests/fixtures/static-alpha.png`: its RGBA8 native frame, retained so output
  admission can be checked offline without executing the official application.

Inputs are read from an owned private no-follow file snapshot, bounded to8MiB;
the same snapshot is validated before every open. Save/render results are read
once, admitted and published as exactly those bytes with create-new semantics.
Publication failure after a native result preserves that result as an unknown
outcome and revokes reuse. These file checks are not an OS security sandbox.

Profile limits are at most64items,32layers per composition,1920x1920 project
geometry,1–60fps,0–10seconds timing, numeric/bool static properties, original
Solid references and normal blending. Empty masks/effects containers are
permitted as part of the native default property tree. External footage,
proxies, expression/keyframe execution, file/effect parameters, OCIO/working
profiles, render queues/templates/preferences, parented/matte/3D/adjustment
layers and unknown fields are rejected. The live command layer is narrower:
`comp.new`, `layer.newSolid` and static `transform/opacity` only, plus reviewed
inspection/open/save/frame operations.

Output PNG admission requires bounded complete RGB8/RGBA8 static PNGs, verified
chunk CRCs and scanline expansion, with a small reviewed metadata set. It does
not perform an ICC/OCIO transform. The separate native case retains the exact
geometry/RGBA and PdfCraft RGB/SMask/preview oracles from `native-contract.md`.
No historical result qualifies the independent wheel; CI records its own
exact source commit and distribution version before making that claim.
