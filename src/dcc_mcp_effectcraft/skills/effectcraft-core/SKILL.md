---
name: effectcraft-core
description: Discover and call a bounded official EffectCraft headless composition workflow through Core.
compatibility: Python 3.10+; official MCP SDK; approved shared DCC-MCP Runtime
metadata:
  dcc-mcp:
    dcc: effectcraft
    version: "0.1.0.dev0"
    layer: application
    requires_in_process: true
    tools: tools.yaml
    tags: [pipeline]
---

Load this Skill on the selected EffectCraft standalone service, discover the
installed native schemas with native_tools, and inspect one with native_describe.
native_call executes only the reviewed composition/solid/static-opacity,
project save/reopen and PNG-frame workflow; discovery does not grant execution
of every upstream command. Use explicit logical basenames for saved outputs.

The official CLI session is CPU/headless (`mcp --empty` and explicit roots).
It never attaches to an existing editor and does not enable GPU or autosave.
Files publish only with POSIX no-follow create-new support; Windows mutation
is unavailable. A native timeout or uncertain output cannot be replayed.

Build original compositions, save `.ecproj`, close the owned service, and reopen
in a new service using explicitly staged input_paths. Inspect composition
dimensions/time/layers and render a bounded PNG with transparent:true to test
alpha. This does not establish GUI, ICC/OCIO or broad format compatibility.
