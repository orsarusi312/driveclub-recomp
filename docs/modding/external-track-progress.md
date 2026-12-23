# External-track continuation: implementation and status

## Current checkpoint — Forward road support

The Windows `9592f60` crest investigation passed. Preserve its eight-report
archive (SHA256 `f192008c31c7f46e341fca55abf7eb03b9010afa910f0b250903573ed48af042`).
The 32 × 5 m rise had 3.82 mm maximum sampled offline discrepancy. Of 149
scenery draws, 132 fit both tile counts and zero distinct pairs passed the
placement checks. Use the four measured ground draws for a Y-only trial.

| Ground candidate | Referenced rows in first trial | Rows above stored Y | Worst sampled rise error |
|---|---:|---:|---:|
| Shape2117 | 48 | 1 | 24.95 mm |
| 556 LOD1 | 70 | 2 | 26.29 mm |
| 556 LOD2 | 51 | 0 | 37.84 mm |
| 556 LOD3 | 41 | 5 | 57.74 mm |

No reported range conflicts. All four draws reference scene 00149435813843cd
and contiguous parts of position buffer 0003a8908986f62b. The LOD names do
not prove the game selects these draws.

The main-only Havok resource 000a8d7dfa09480a and patch-only 000a8fafc3a5c9e7
differ in hash and length (1,727,073 vs 1,727,051 bytes). Each has 753 crest
and 596 mixed-region float triplets, with 865 adjacent 12-byte spacings.
Neither matched the prior wheel-face vertex anchors. Both contain strings
including hkpMeshMaterial and hkpMoppBvTreeShape. Neither exposed a recognized
packfile or TAG0 container. Separate road_data 003497e6c675af12 has 4 and
6 triplets respectively. These are leads only. No shape registration,
active provider or road contact owner is established.

**Next step.** Use `tools/track_import/road_trial.py --data-root H:\DC-Track-Test`
on the installation holding the original sign and crest archives. This runs
offline only. Return the new `work/road-trial-*/evidence.zip` even if a gate
stops. The earlier `inspect_crest.py` experiment is complete. Do not rerun it.
The runner introduced after `e15d696` combines resource comparisons, bounded
static tyre-field inspection and private four-draw visual staging. The first checkpoint
is `b902ca6`. The connected-surface follow-up passed 208 Python tests including
a synthetic four-draw RPK round trip, plus the native modkit and TrackProbe
checks. Real road payloads and the prepared BBPROBE6 executable are absent
from the cloud. Use Python 3.10+ with Capstone 5.0.6 in a separate environment.
Preserve the original crest and sign ZIPs in place. The runner locates them
by exact SHA256, reads the previous launcher as data, and uses the existing
`out/dcmod.exe` with DLLs in `H:\MSYS2\clang64\bin`. No game build is required.

### Decision gates for the next archive

1. Check `failure.json` first. On a stop, retain the new archive and keep
   any private output out of the mods directory. The archive contains
   top-level JSON only. The three extracted resources are temporary.
2. Inspect `comparison.json` for equality of the ordered XYZ byte sequences
   in each region. Equal counts alone do not imply equal coordinates.
   Inspect `world.json` and `patch.json` independently. Compare nearest
   visual offsets, grade residuals and consecutive triplet runs.
   Provider activation is unknown. In `level.json`, sparse offsets and proximity
   test for a different representation. No inferred road_data schema.
3. For each proposed record layout and shift check `corridors`. A full
   lead requires 66/66 points on one component at ±0.85 m from the measured
   heading, one-metre spacing over 32 m, within 50 mm of stock Shape2117.
   Faces must share an exact full edge with incidence two to join. Coincident
   duplicate triangles are excluded. Missing references, ambiguous heights
   and competing components cannot count as hits. Compare
   `best_component_loaded_by_run` against 6 W and 8 sign observations at
   the crest. Inspect `candidate_minus_visual_m` at the same measured XZ
   and the mixed-region control (8 loaded observations). A following word
   grouped by surface kind is only a correlation. In particular one kind-4
   observation cannot establish a material table. This bounded test can
   miss indexed, transformed, quantized or compressed shapes.
4. Inspect `tyre-sites.json` for code storing both a surface pointer and
   a blend weight before the tyre update. The bounded linear disassembly
   can miss optimized code or reuse a register for unrelated objects.
   Require a traced query result, registered body/shape and active resource
   link before considering collision edits. If there is no coherent serialized
   lead, follow the surface producer upstream from the tyre code. This repo
   exposes telemetry in the host runtime but no established replacement
   road-query ABI. Do not edit MOPP geometry without handling its acceleration
   structure, bounds and material references.
5. Independently read `lift.json` and `wheel-reference.json`. The planner
   tries one common 10–16 cm profile at shifts 0, −2, −4 or −6 m, with
   a 5 m core and a 3 m fade on each side. It changes only exclusive Y
   values in a private RPK, never clipping to stock bounds. It checks
   99 locations per draw and limits profile error and inter-draw differences
   to 40 mm. The reconstructed GLBs are independent offline references.
   Staging and readback do not establish visual selection or wheel support.

### Physical acceptance criteria

Do not use a stale material slot as a support measurement. W sample 28
wheels 2 and 3 retained weighted material records at zero load. For a future
controlled test compare stock, visual-only and collider-enabled passes at
matched XZ stations, speed, car and line. Sample densely on approach, rise
and departure. Compare actual wheel-query contact heights and normals,
loaded wheel centres, vertical loads, independently verified chassis pose
and suspension travel. Require the response to track the authored profile
and recover outside the section. TrackProbe's centre averages wheel positions.
The telemetry bridge's normalized suspension channel is load-derived.
Neither independently measures chassis motion or damper travel. No physical
pass has been recorded.

## Verified regressions — Forward crest, wire 628

The vehicle [star and rings](external-track-body-star.md) at `6ca8057` and
the stationary [overhead W](external-track-world-star.md) at `d672fb1`
are separate Windows gameplay regressions. Retain both experiments unchanged.
The W run modified XYZ only. The 17 previews show the approach, overhead
crossing and rear view (including 14.290 s). All four full-size captures
regenerate their corresponding previews exactly. The car crossed X=1468 at
571.02 m travelled, wheel centre Y=61.2862, Z=801.7883. The measured player
positions and the visible W support the stored XYZ placement for this span.
They do not establish a general scene transform.

| W baseline | Evidence |
|---|---|
| Evidence ZIP SHA256 | `1aad1ba8bc994da619accfd369937a63ad9dc1e33ad8fc10a321c908d7c0e762` |
| Comparison ZIP SHA256 | `2ea64c99dbe833efb278301364ccaabbec9346f72888f2e96c73e7cf3254dd26` |
| Staged RPK SHA256 | `d7ab44a093dc40fbcef9dbfd565bea510cdf647a82d5ea6bcb71ce68ffb37216` |
| Direct draw | Lane 0, attempt 2, serial 1962412, exact delta 0, 666 indices, stride 12, base vertex 0, VS 9b745920, PS 1518cb56 |
| Slot | `000824a03d712ed9_0_wirePoly628Shape`, rows 7866–8017 in `0003bf1dbfe31c28`, 222 triangles in `000463610eb30ccd` |
| Local evidence | Scene dependency `00143af50f47b66c`, four telegraphwires material hints. No duplicate geometry IDs in the checked update layer. |

The previous diamond's material hints were road line paint. This is a lead
about inherited shading, not a diagnosis of its missing pixels.

### Verified Windows regression — original stationary topology

At `fd216eda8d653616597fbdcb0e9433fb97fcc18e` the GLB **TC2000**
rendered between slashes on the same native wire draw. The comparison ZIP
holds 17 W and 18 sign previews. All 18 sign filenames and trigger poses
match the recorded requests. Downsampling the four full-size captures
reproduces the decoded preview pixels. Compare the approach at 11.267 s,
overhead at 12.267 s and reversed lettering at 15.335 s. Keep the existing
Windows folders. No new control or sign drive is needed.

| Sign baseline | Evidence |
|---|---|
| Evidence ZIP SHA256 | `42946deb781a28918592083b330538a864bc6340b06b18f15f9fec6895a9545a` |
| Comparison ZIP SHA256 | `c54b663b288be18f43f09eea18cab768a716450fe0370f84b71619e784e1c383` |
| Staged RPK SHA256 | `4879cb51b79e9c043eaaf828d9495d2e07a35c49546c2c45d973797e8c5f5096` |
| Direct draw | Exact lane 0, attempt 2/4096, serial 2632068, delta 0, 666 indices, stride 12, base vertex 0, same shader pair as W |
| Passage | Exit 0. Samples 28–29 cross X=1468 at 575.70 m, mean wheel Y=61.3203, Z=800.3408. The crossing helper retains the historical wire_w label. Use preparation.aim.shape for the staged geometry. |

The generated TC2000.glb and a supplied `--world-glb FILE` go through the
same loader. Use one static, joined, triangulated mesh with transforms baked,
GLB 2, metres, Y up, centred at the origin with front +Z. Export normals and
optionally UV0, no extensions. The existing Blender bridge can flatten a
hierarchy before this step. The strict envelope is ±9.6, ±1.25, ±0.45 m.
The mapping is (1468+z, 70.2+y, 804.5−x). Positive local X follows the right
side of the westbound car. Do not auto-scale or reuse these offsets for a
different object. Normals and UVs are validated on input. The native wire
shader, attribute data, draw counts and allocations stay unchanged.

For V referenced GLB vertices and F faces, F must be even, F ≤ 222, and
V+(222−F)/2 ≤ 152. The bridge subdivides the largest triangles at their
centroids and splits coincident seam rows to fill the native range without
dummy faces. Vertices split at export count individually. The supplied sign
starts at 120 rows and 220 triangles. Gates include nondegenerate float32
triangles, no duplicate faces, exclusive storage, unchanged mesh records,
full pack byte comparison outside edits and independent geometry readback.
A failure stops before launch. No automatic donor substitution.

### Physics and placement follow-up

The confirmed W crossed about 8.91 m above the mean wheel position. That
speaks to placement only. In its 256 weighted contact records, 255 reported
kind 0 and raw fields (1,0). One reported kind 4 and (1,2.15) at sample 19,
wheel 1, at 446.805 m travelled, XYZ (1583.9924,55.1095,779.3917), load
5474.431 N. The other three wheels at that sample were on kind 0.
`runtime_pad.c` identifies these kinds as asphalt and gravel and wheel 1
as left front. `runtime_track_probe.h` reads wheel positions at state
+0x180 + 0x40*w. For each wheel block at vehicle +0x5d0*w it reads three
surface pointers from +0x2e0 and weights from +0x2f8. The kind and two
grip fields belong to the pointed-to surface. These reads do not expose the
triangle, body, loaded pack or contact query that selected the surface.

`support.json` accompanies the sign experiment. It reuses the verified W
recording and current full mesh report. It compares stored triangle heights
at the four wheels for samples 19, 27 and 28, restricted to at most 32 draws
whose boxes contain a wheel in XZ, with a one-metre Y tolerance. It uses
untransformed static float XYZ draws only. An overlap is a spatial lead only,
and a miss leaves other coordinate frames and procedural roads open.
The capacity shortlist checks disjoint reported ranges in the same scene
dependency as wire 628. It excludes the road-name candidates for visual
replacement, but the separate height comparison includes them. Trial use of
a larger draw would still require proving its scene selection, LOD, material,
position format, index span, patch providers and cull envelope.

The stock Forward main pack counts 33 Havok resources, 130 rigid-body
bindings, 130 scene objects and two solids. Equal counts do not imply a
one-to-one mapping. The support report records directed resource dependencies
in the main, update, Canada common and level-data packs, suppressing ambiguous
destinations. The current dcmod extract command emits all TOC dependencies
even with an ID filter. A temporary directory holds the manifest and one
small resource per pack during inspection. The shared ZIP excludes these
files. Missing providers and inspection errors limit conclusions. No physics
bytes are edited.

### Road evidence and next decision

Sign telemetry has 256 weighted kind-0 contacts. The 12 wheels in
`support.json` are from the **W reference**. All eight at samples 27–28
project onto slot 1 of polySurfaceShape2117 and three polySurface556 LOD
candidates. Wheel Y minus Shape2117 Y spans 0.3281–0.3664 m. All four at
sample 19 project onto Shape2115 and three 554 LOD candidates, including
the gravel observation. Wheel centres are above the surface. Proximity
alone cannot distinguish the active LOD or explain surface selection.

The world references 33 local and 29 common Havok resources. The patch
world references 32 of the 33, 29 common and one patch Havok resource,
`000a8fafc3a5c9e7`, named for the circuit. Check the set difference against
the patch and the distinct level road data `003497e6c675af12`. The main
scene and notground3 point to separate solids resources. The 130 main
binding edges lead to hierarchies. None of these edges identifies the
owner of a tyre query. The 149 larger draws were selected for storage,
not ground placement. Seven of the largest eight are overhead wires and
the remaining draw is near the local origin.

### Completed Windows preflight — first graded road section, offline only

Run `python tools/track_import/inspect_crest.py --data-root H:\DC-Track-Test`
from this revision. Keep the original sign evidence under
`work/world-replay-*/evidence.zip`, the three stock inputs in
`work/visual-recovery`, the verified dcmod executable, and the original pair
launcher for its base/update paths. No runtime, user profile or cloned save
is needed. Each invocation creates a new `work/crest-*` folder.

* `wheel-surfaces.json` rechecks the W face numbers and heights from the
  stock pack, then projects the independent sign wheel observations at
  their **own** coordinates. Sample 19 wheel 1 differs by 4.88 m between
  drives. Neither timestamps nor sample indices establish identical ground.
  The stored frame remains a hypothesis outside the verified wire draw.
* `section/crest.json` is a private v2 package, with two 16 m visual tiles
  (165 vertices, 256 triangles each) and two separate collider tiles
  (85 vertices, 128 triangles each). The axis comes from sign samples 27–28,
  centred at X=1475.32132, Z=797.89863. Each of 325 lattice points uses
  stored Shape2117 triangle height. Missing or conflicting layers stop the
  build. The profile adds 0.08 × (1 + cos(πd/16)) metres for signed distance
  d between −16 and +16 m. Its end slopes are zero relative to the base
  grade. Width is 5 m. Open side edges still need shoulder transitions.
  The offline spawn and friction are authoring parameters only.
* `rise.json` records lattice error and predicted surface-height differences
  at eight loaded wheel coordinates. The checker reads the GLBs back, checks
  normals, clearance and support, and limits the offline collider's sampled
  deviation to 15 mm. No prediction here is a measured vehicle response.
* `capacity.json` retains all 149 scenery entries. Two separate slots must
  pass the count, centroid-split parity, patch and stored XYZ bounds tests.
  Even then, scene transforms, exact writable ranges, material, streaming
  and culling would need confirmation. Never treat multiple LODs as
  consecutive track segments. The road family is evaluated separately.
  For each of the four crest draws an in-memory lift trial tests the existing
  vertex density against the analytic rise at 51 locations and reports peer
  conflicts and rows above stock bounds. No allocations are written.
  With a synthetic 4% grade at the measured alignment, the eight available
  largest entries fit by counts but none contains a tile. The full stock
  result requires the local pack.
* `delta.json`, `world.json`, `patch.json` and `level.json` inspect only the
  two circuit Havok resources identified by the dependency difference,
  three solids (including notground3 as a comparison) and level road data.
  Little-endian binary packfiles are checked for section and finish records.
  A global pointer can target a finished shape exactly, while the preceding
  finish record at its source is only context. Class strings alone are
  weaker. Float32 triplets in the two measured regions are compared with
  vertices of the wheel-projected faces. Even three matching coordinates
  do not prove an index triple, loaded object, transform or tyre query.
  A miss leaves compressed, local, procedural and alternate layouts open.
  Only the JSON reports go to `evidence.zip`. On failure keep that ZIP,
  including `failure.json`. Do not distribute extracted resources or tiles.

**Decision before driving.** First establish which provider supplies a road
surface, the mapping to native shape/triangle and surface material, and how
its acceleration structure is built. Never change vertices behind a stale
BVH. If the data is opaque, the available engine-side alternative is to
observe the guest query producing the wheel surface pointers and weights
upstream of tyre update +0x7c5a40. The runtime exposes downstream telemetry,
not the original engine's road registration API. Altering FFB, grip fields
or the displayed pose cannot validate road support. A later physical A/B
needs matching XZ paths, enough samples over the rise, sustained wheel
loads and a repeatable height change relative to stock, with donor support
excluded. Check body clearance and visual placement separately.

## Historical implementation notes

This continues `ca8f4cd` on `feat/external-track-foundation`, retaining its modkit
base and original asset. No original dump, prepared game executable or KN5 was
present in the workspace. **The flat loop is still not driveable in DriveClub.**
The source changes below are concrete tools and diagnostics to advance the
render/contact investigation; automated checks do not establish in-game success.

## Implemented changes

- Import review fixes: malformed JSON structures/alignment and malformed RPK
  stream counts now fail explicitly; isolated imports require valid finite
  indexed triangles, refresh normals/tangents even for smaller replacements,
  and permit verification of translated geometry beyond the source-local 10 km
  limit. Staging prepares output first and removes partial publication on errors.
  Default synthetic RPK round trips remain byte-identical.
- The Blender exporter accepts local `.glb`/`.gltf` through `--input`. A preflight
  checks buffer/image dependencies and rejects missing files, remote URLs and
  path escapes before import. Blender evaluates hierarchy/instances/modifiers;
  the exporter bakes evaluated world matrices and fixes reflected winding.
  Materials/textures are inventoried, not converted into DriveClub shaders.
  Existing donor-material limitations remain. Missing textures fail rather than
  quietly producing an incomplete conversion.
- `track_package.py` adds an independent v2 authoring format with explicit visual
  and collision tiles, local origin/yaw/uniform scale, shared source-mesh cache,
  surface metadata and named grid/respawn/pit spawns. The original flat-loop
  `package.json` intentionally assigns the same original geometry to two roles;
  arbitrary visuals never automatically become collision.
- An offline triangle BVH performs nearest ray intersections with normals and
  surface IDs, including slopes, banks, vertical barriers and stacked surfaces.
  Spawn checks ray downward from the proposed origin, compute an orthonormal
  road-aligned frame, and require 0.1–3 m clearance. These are point-support
  checks, not full-car clearance/suspension calibration or native spawn setters.
  Friction values are authoring metadata only. No fake car simulation is used.
- The package owns its data and releases it on context exit/close. Debug OBJ
  output contains separate visual/collision objects, spawn axes and up to 10000
  face-normal lines for inspection in Blender. It does not draw a game overlay.
- Metadata-only RPK evidence collection and safe AC layout/model inventory are
  implemented in the companion guides. A native read-only contact probe records
  existing simulation results in a diagnostic Windows build. It uses the
  existing FFB hook and does not change contacts, tyre forces or vehicle poses.

## Architecture

```mermaid
flowchart TD
  AC[Private AC layout and KN5 assets] --> Inventory[AC inventory / missing-dependency report]
  AC --> Decoder[User-supplied compatible KN5 importer]
  Decoder --> Blender[Blender scene]
  GLTF[GLB / glTF plus local images and buffers] --> Preflight[Dependency validation]
  Preflight --> Blender
  Blender --> Bake[Hierarchy / instance / reflected-transform baking]
  Bake --> Mesh[Validated local GLB tiles]
  Mesh --> V1[V1 explicit donor-slot visual bridge]
  V1 --> RPK[Isolated RPK buffers / loose-file override]
  RPK --> Render[Existing game renderer: awaiting in-game validation]
  Mesh --> V2[V2 authoring package: explicit visuals, colliders, surfaces and spawns]
  V2 --> BVH[Offline BVH / spawn frame validation / debug OBJ]
  V2 -. missing backend .-> Native[Native road collider and scene resource compiler or adapter]
  Native -. missing ABI/schema .-> Physics[DriveClub native tyre / body simulation]
  Native -. missing ABI/schema .-> Spawn[Native grid / respawn / lifecycle]
  Probe[Bounded native contact diagnostics] --> Evidence[Resource inventories and Windows traces]
  Evidence --> Native
```

V2 is currently an authoring/diagnostic loader; it does not install into the game
or supersede the V1 `stage` command. The native backend is deliberately absent
until its resource formats or registration ABI are established. Loading an OBJ
in Blender, or getting a positive BVH hit, does not fill that gap.

## Feature status matrix

| Feature | Status | Practical limit |
|---|---|---|
| Original flat-loop asset and V1 staging | IMPLEMENTED / TESTED | Synthetic RPK round trip; no game rendering validation |
| Buffer isolation, normals, malformed-data handling | IMPLEMENTED / TESTED | Native material/scene dependencies inherited |
| glTF input, dependency checks, hierarchy and instances | IMPLEMENTED / TESTED | Blender 4.3.2; flattened one-primitive output, 65535 vertices per tile |
| V2 explicit collision tiles and surface metadata | IMPLEMENTED / TESTED | Offline; no guest collision-resource output |
| BVH slopes, barriers, nearest support, spawn frames | IMPLEMENTED / TESTED | Point-support authoring checks; no vehicle simulation |
| Package repeated load/close and 30 km tile origin | IMPLEMENTED / TESTED | Python-owned offline memory only |
| Native contact probe helper | IMPLEMENTED / TESTED | Synthetic memory, ASan/UBSan; release builds compile out |
| Native probe Windows integration | IMPLEMENTED / NOT TESTED | Requires diagnostic Windows build and existing FFB callback |
| Original geometry visible in DriveClub | NOT TESTED | Needs user's dump, selected visible slot and capture |
| Native custom road contact / wall collision | BLOCKED | Missing identified native schema/query-registration ABI/lifetime |
| Native spawn/control on imported road | BLOCKED | Native collider plus grid/spawn orientation/body origin unresolved |
| Lap completion/reset/checkpoints | BLOCKED | New route/progress resources not compiled |
| Native PBR/material/texture creation | BLOCKED | Existing mesh/material compatibility constraints |
| KN5/layout discovery and conversion scaffold | IMPLEMENTED / TESTED | Does not decode KN5 or identify road from arbitrary names |
| Full TC2000 import | BLOCKED | Private model not supplied; flat-loop runtime gate incomplete |
| Windows 13900K/4090 performance | NOT TESTED | No profiling measurements or performance promise |
| Nordschleife streaming | NOT TESTED | Tile origins and local limits provide an extension point; no streaming added |

## Use the new authoring tools

From the repository root (PowerShell uses `py -3` in place of `python3`):

```bash
python3 tools/track_import/track_package.py tools/track_import/assets/flat_loop/package.json --debug-obj work/flat-debug.obj
blender --background --python-exit-code 1 --python tools/track_import/blender_export_road.py -- --input private/scene.glb --objects ROAD_A ROAD_B --output private/road.glb
```

Choose new output filenames. Import `work/flat-debug.obj` into Blender; objects
are labelled visual, collision, spawn and collision_face_normals. Inspect a
collider separately from the visual mesh. V2 origins may be far from world zero
while each GLB stays local; a 30 km origin test avoids storing kilometre positions
in half-float vertex buffers. This does not update native scene transforms or
half-float precision automatically during V1 staging.

V2 tiles support an explicit yaw and positive uniform scale, not arbitrary
hierarchy matrices. Bake general GLB hierarchy transforms through Blender first.
For a large circuit, export individually named road tiles and explicit collision
layers; automatic partitioning, multi-slot RPK staging, paging, Vulkan upload
changes and native resource lifetime integration are not implemented. BVH tests
show spatial pruning on 2500 separated triangles; that is not a 20.8 km game
performance benchmark. No premature streaming system was introduced.

## Verified build/test evidence

See `work/phase2/` logs: `full-tests.log` (dcmod build, Python integration tests,
portable probe and Blender), `modkit-tests.log` (existing self-tests and ATRAC9),
`probe-tests.log` (ASan/UBSan helper), `runtime-linux-syntax.log` (Linux branch
only), and `package-report.json`. No game or Windows success is claimed by these
logs. The CI workflow now exercises the new portable checks.

The previous validation record describes the earlier seven-test snapshot. The
new integrated run contains 29 Python tests, including the real synthetic-RPK
import/evidence tools; Blender independently tests translated parent transforms,
shared mesh instances and reflection/winding. The standalone C probe exercises
bounds, bad pointers, no writes and diagnostic lifecycle. Full Windows runtime
compilation/execution, real-data round trips and KN5 decoding remain untested.

## Next actions in priority order

1. Follow `external-track-runtime-probe.md` on the user's Windows PC: stock
   baseline, read-only resource inventory, then a separate staged-visual run.
   Capture the actual original loop in-game and preserve the import report/log.
2. Trace the writers of wheel contact points/surface pointers to the native road
   query, static-world owner and lifetime. Establish both road and barrier paths.
   Decode the corresponding resource format or confirm a safe registration ABI.
3. Implement that native backend for one original plane and a slope/barrier,
   with donor contact excluded from the test region. Establish grid/spawn body
   transform and native reset. Only a normal car resting/driving there passes.
4. Add a new loop route and a single valid lap before AI, menus or visual polish.
5. Inventory the privately supplied TC2000 layout; verify approximately 2.045 km
   against the actual model/layout, scale and direction. Use a compatible local
   KN5 importer, author explicit road/collision/barrier selections and spawns,
   then run the proven native backend. AC AI/physics files remain reference data.

## Preservation and transfer

Existing `ca8f4cd` and both earlier handoff files were preserved under
`work/phase2/preserved/`. Updated bundles/patches are in `work/phase2/handoff/`.
The bundle is incremental against modkit
`2a7108906b6d44d3179138da1fe04cc266cc5897` and includes the original foundation
plus continuation commits. The `continuation.patch` applies after `ca8f4cd`;
`all-development.patch` applies after the modkit base.

The GitHub connector is authenticated; no DriveClub fork was found among the
account's accessible owned repositories, and only the upstream remote is
configured locally. No upstream push, branch overwrite or new remote was made.
Create a fork in GitHub, then from your Windows clone:

```powershell
git fetch 'D:\handoff\external-track-foundation.bundle' feat/external-track-foundation:refs/remotes/handoff/external-track-foundation
git switch -c external-track-review refs/remotes/handoff/external-track-foundation
git remote add myfork https://github.com/YOUR_ACCOUNT/driveclub-recomp.git
git push --dry-run myfork HEAD:refs/heads/external-track-review
git push myfork HEAD:refs/heads/external-track-review
```

Use a fresh branch name if it already exists. Do not use `--force` and do not
push to `origin` when it points to OverkillLabs3. If starting from scratch, clone
the public repository first so the bundle's modkit prerequisite exists. The
previous Windows guide contains exact modkit build steps; the runtime-probe
guide adds the diagnostic build and a reversible isolated-profile experiment.
