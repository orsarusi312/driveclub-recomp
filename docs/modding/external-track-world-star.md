# A stationary star on the Fraser Valley approach

The [Ferrari comparison](external-track-body-star.md) established visible original
geometry on the player's moving vehicle. The [model notes](models.md) report a
different test in which raising world vertices 60 m moved scenery including
barns and trees while the road stayed put. Neither test identifies a particular
scenery draw at the start line. The [track notes](tracks.md) distinguish the
main world from the patch, country-common and level-data packs. This experiment
edits one small part of one draw in a private copy of the main world only.

## Confirmed Windows baseline — one overhead span at the crest

The W passed in gameplay at `d672fb1`. Keep this procedure for regression
only. Continue with the [TC2000 GLB sign and physics evidence](external-track-progress.md).

The Windows diamond run at `9e85dbb` passed staging, the pack override,
benchmark and path checks. The driver reported no identifiable diamond
in 13 captures. The four full frames in the evidence archive (004, 005,
006 and 008) show the approach and departure without a clear diamond.
The separate full frame ZIP exceeded the review environment's 32 MiB limit.
The trigger poses for 004–006 were 54.3, 36.6 and 17.6 m before the
planned plane. At 006 the centre was already 9.7 m to the side. At 008
the car was 23.3 m beyond it. Trigger time can differ from presentation.

The edit replaced 16 triangles and eight XYZ rows of part 0 of
`00088eebd7d478c2_0_polySurfaceShape394`. Part 1 remained stock. Seven
of the eight new vertices were above the stock Y maximum of 61.1542 m,
with the top at 65.7577 m. These are stored vertex extrema. The native
frustum volumes, scene matrix, occlusion and streaming choices remain
unknown. Even with opposite winding, inherited UVs, normals, alpha tests
and shader displacement could affect what is visible.

`ScanMeshes` in `tools/modkit/src/cmd_mesh.cpp` reverses local dependency
IDs. The scene object `00149435813843cd` (the route name) occurs for
113 of 134 tested slots. This establishes a dependency only. The nearby
`polySurface556_LOD1/2/3` bounds overlap the area but that does not establish
an LOD relationship with 394. Full scenery settings do not select a known
instance or force that part into a draw.

### Why wire 628

Overhead lines are visible against the sky. Three parallel wire meshes in
the measured corridor have matching extents and similar elevations. Only
the middle span, `000824a03d712ed9_0_wirePoly628Shape`, is edited. It
references position buffer `0003bf1dbfe31c28` and has the distinct direct
scene consumer `00143af50f47b66c` (route suffix `_notground3`). The screen
association is a testable hypothesis. This run starts from stock, leaving
394 and wires 627 and 629 unchanged.

Use the replay command below **with** `--wire` and append
`--launch-marker 'H:\ws-c68eb0ceaa\out\DriveClubGame.diagnostics.exe'`
for a single drive. No new control or rebuild is needed. The runner uses
the original archive paths in the validated launcher for a read-only check
of the Forward patch inventory. A second provider of the target mesh,
positions or indices blocks the test. The selection report lists direct
references, similarly named meshes, and nearest preceding local material ID
hints following dcmod's heuristic. Missing hints may mean external materials.
These checks cannot decode the active shader or predict patch precedence.

The runner groups the referenced rows into cable cross sections along X,
checks connectivity between successive sections and spreads them over 19 m
along Z in a thick W profile. It rejects unexpected layouts, shared XYZ rows,
escape from the original referenced XYZ box and insufficient projected
triangle area in either winding. Projected sums may overlap. Native indices,
other vertex bytes, scene metadata, materials and file layout remain intact.
The existing whole-file check, RPK verification and fresh decode must pass.
Normals still describe the original cable, so expect unusual shading.

The planned W centre is (1468, 70.2, 804.5) in stored XYZ. At X=1468 the
original control and diamond trajectories interpolate to Z=800.54 and
803.28 respectively, about 8.9 m below the centre at 579.3 and 574.1 m
travelled. The capture anchor uses the road elevation. The new
`crossing_confirmed` is an interpolated path test in these coordinates.
The first capture request arms the existing MeshProbe for the changed
XYZ prefix and stock index prefix only (4096 equal-count candidates per
lane at most). A paired binding in `marker/wire-probe.txt` would associate
the modified bytes with a recorded direct draw. Indirect draws, repacking,
other LODs and the time window limit a negative result.

Drive through the uphill section past the fence and utility lines. Look
for a large overhead W growing relative to the poles and passing above
the car in successive images. Return both `evidence.zip` and
`comparison.zip` from the new directory. The latter pairs small previews
by nearest trigger position. It looks for the previous diamond evidence
by SHA256 under `work/world-replay-*`, using its frame directory or a
`world-frames.zip` in that experiment, work or repository root matching
all four embedded images. The diamond drive is a reference for unedited
wires, not a stock control of all scenery. Missing previews are recorded.
On a failed gate, keep the reports and stop. The previous 256 weighted
contacts all reported kind 0 and raw grips 1 and 0. They do not identify
a native collision provider. No physics data changes here.

## Earlier diamond replay (without --wire)

The original `world-star-jc13fmch` control at `a3093ea` is complete. Use
[replay_world_star.py](../../tools/track_import/replay_world_star.py) from this
revision. No rebuild, WinDbg or new control drive is required. The replay
defaults to offline planning and verification.

```powershell
python .\tools\track_import\replay_world_star.py --data-root 'H:\DC-Track-Test' --control 'H:\DC-Track-Test\work\world-star-jc13fmch\evidence.zip'
```

For a single combined operation, append
`--launch-marker 'H:\ws-c68eb0ceaa\out\DriveClubGame.diagnostics.exe'` to that
command. This authorizes one marker run after offline verification. Each
invocation creates a fresh `work/world-replay-*` directory. The runner pins
the original ZIP SHA256 before reading its JSON, checks the pack, both format
providers and dcmod against its recorded hashes, and verifies the stock RPK.
The full dependency-aware scan supplies triangle and sharing information
absent from the ZIP. The optional drive also checks the original executable,
graphics stamp and graphics pack, and uses a private save clone. No pack
is installed. The vehicle stays stock.

### What the archived control shows

All 64 centres agree with the means of the 256 wheel positions. There were
1,668 local player callbacks during racing and zero FFB callbacks. The
recorded chord lengths total 1,342.99 m. Samples 5–10 supplied only six
longitudinal trials in the old window, from 78.94 to 222.80 m. The 38
shortlisted draws had 261 box/aim intersections. Thirteen draws hit the
eight-aim cap, dropping 51 intersections. The original counters show no
cross-slot sharing rejection. The original planner reached no geometric
plan to send to that check. Replaying the pack records the actual limiting
condition per old trial under `tested[].previous` in `selection.json`.

The 38 boxes are all at least 92 m along their largest dimension. Twenty-one
names contain LOD, three refer to wires, and three to DEM chunks. The
screenshots at requests 3 and 9 show a white fence, poles and overhead
wires, a concrete barrier and small signs. They do not link those objects
to particular draw IDs. dcmod measures every XYZ row between the first
and last vertices. A box can include unused rows or empty space between
props. Replay reports bounds of referenced vertices, direct resource
consumers and examples of named landmarks including excluded draws.
An owner is a pack dependency. Scene matrices, active instance transforms,
patch layers, streaming and culling remain unresolved. No inferred inverse
transform or global scale adjustment is applied.

### Selection and visual evidence

[world_replay.py](../../tools/track_import/world_replay.py) subdivides
moving segments into chords of at most 4 m, retaining 65 m of run-in and
45 m of follow-through. This gives 341 stations and 682 shoulder trials.
Interpolated coordinates only guide placement. The test for passing the
coordinate uses measured samples. Replays with a skipped sample, epoch
change, timing discontinuity or jump beyond 55 m stop. A grid of indexed
vertices bounds each neighbourhood search. Terrain and DEM chunks are
excluded from edits. A passing location still needs the original shoulder,
distance, vertical relief, format and exclusivity checks.

The smaller marker uses exactly eight original XYZ rows. All triangles
using each chosen row must fit inside the patch. The planner greedily
minimizes added incident faces among the nearest 64 free rows. This can
miss viable subsets. It uses two stacked solid diamonds (8 triangles) or
a hollow diamond (16), both double sided. A whole draw can be used when
all its triangles fit one layout. Maximum edit budget is 96 XYZ bytes plus
96 index bytes. Original counts, allocation IDs, scene data, UVs, normals
and collision remain unchanged. The existing expected-file hash, RPK
verification, rescan, peer exclusion and exact geometry readback still apply.

If verified, drive Forward from the start in chase view until automatic exit.
The runner prints the shape and distance. It reserves frame requests for
the planned neighbourhood, including locations beyond the old 290 m window.
Only the first 283 m have control frame requests. A later marker may have
no corresponding control image. Review successive views against fixed
landmarks before making a visibility claim. Send the new `evidence.zip`
even on a failed selection. It includes `replay.json`, the selection audit
and any available preparation, passage, telemetry and frame evidence.

### Wheel contacts

All 256 positive-weight records have weight 1. Kind 0 occurs 250 times,
including six zero-load wheels. At sample 17 (410.49 m) wheels 0 and 2
report kind 4. At sample 50 (1,029.24 m) wheels 0 and 2 report kind 2
and wheels 1 and 3 report kind 4. Raw field +0x28 is 1 throughout.
Field +0x30 is 0, 0.65 and 2.15 for kinds 0, 2 and 4 respectively.
These are useful coordinates for locating a surface boundary. Weight alone
does not establish a load-bearing contact, material semantics or the native
collision owner.

## Historical two-drive procedure for a new control

Close the game. Reserve space for a clean build plus at least 5 GiB on H for
captures and private game files, more for 4K or frame generation. Use a separate
worktree so the local path workaround, earlier binaries and experiments stay intact.
From PowerShell with Git and Windows Python on PATH, use the reviewed commit
on the development branch. The example builds the fetched tip.

```powershell
$ErrorActionPreference = 'Stop'
$data = 'H:\DC-Track-Test'
Set-Location -LiteralPath $data
git fetch https://github.com/orsarusi312/driveclub-recomp.git refs/heads/feat/external-track-foundation
if ($LASTEXITCODE -ne 0) { throw 'Fetch failed' }
$name = 'ws-' + [guid]::NewGuid().ToString('N').Substring(0,10)
$build = "H:\$name"
git -c core.autocrlf=false worktree add --detach $build FETCH_HEAD
if ($LASTEXITCODE -ne 0) { throw 'Worktree failed' }
$oldSystem = $env:MSYSTEM
try {
    $env:MSYSTEM = 'CLANG64'
    & 'H:\MSYS2\usr\bin\bash.exe' -lc "cd /h/$name && MSYS2_ROOT=/h/MSYS2 BB_DIAGNOSTICS=ON bash build.sh"
    if ($LASTEXITCODE -ne 0) { throw "See $build\out\gpu-diagnostics-build.log" }
} finally { $env:MSYSTEM = $oldSystem }
$hash = (Get-FileHash -Algorithm SHA256 -LiteralPath "$build\out\DriveClubGame.diagnostics.exe").Hash
python "$build\tools\track_import\run_world_star.py" --data-root $data --exe-sha256 $hash
if ($LASTEXITCODE -ne 0) { throw 'Keep the printed experiment directory and error' }
```

The [runner](../../tools/track_import/run_world_star.py) verifies the player
probe and frame-trigger build markers, records the fresh executable hash and
checks both private copies against it. The earlier Ferrari executable stays
pinned for the vehicle tests. The world test uses the original data directory's
dcmod, prepared inputs, CLANG64 bin directory, 8056 MiB setting, chase
camera, time trial, weather and per-process save clones as the earlier vehicle
comparison. The Ferrari pack stays stock. Both drives use the same newly
built graphics pack with own-car full detail and scenery level 2. The runner builds
the small settings helper. It checks the cached world against the archive
and uses the two explicit read-only format providers under
`work/visual-recovery` (`global.rpk` and `worlds/canada_common.rpk`).

1. Drive the stock Forward run from the start. Follow the road normally for
   at least 300 metres, staying near the centre without resetting or reversing.
   Continue until automatic exit. Leave the game focused.
2. Wait for preparation. The runner prints the exact selected slot and distance
   along the measured path if the safety checks pass. A failed gate ends the
   test without launching a modified world.
3. Repeat the same drive if the marker run opens. Look on either shoulder for
   one large hollow five-point star. Keep the chase view. Frame collection is
   automatic. No WinDbg, signature probing or screenshot key is required.

The runner writes only to a fresh `work/world-star-*` experiment directory for
its packs, graphics settings, runtime copies, private profiles and evidence.
Launch normally without these mod directories to return to the previous setup.

## What failed in the first Windows control

At `d8d5093` the Windows hash keys needed forward slashes to match canonical
app0 paths. With the local workaround the benchmark loaded Forward, opened
standard and special pads and completed 1,800 frames at 60 fps. The FFB hook
installed. Neither log contained TrackProbe output. The old enable message
required entry from the expected caller, even on a release. No historical
counter distinguishes missing calls, other callers or missing child activation.
The control stopped with zero poses before scenery selection or editing.

World-star now uses `BB_TRACK_PROBE=1` and `BB_TRACK_PROBE_SOURCE=player`.
Check `control/telemetry.json` in the ZIP for the status, racing counter deltas
and independent FFB coverage. A positive `ready` count means the player lookup
supplied pointers. Only validated wheel samples qualify for placement.

## Why the control comes first

The existing [track probe](external-track-runtime-probe.md) observes the four
wheel points, wheel loads and available contact material fields synchronously
in the [local player path](lua.md) used by `dcmod.car()`. The interpretation follows `runtime_mod_car_state` in
`src/runtime_pad.c`. A valid racing epoch supplies the wheel-centre path.
Measured travel in XZ defines the star's horizontal axis perpendicular to
travel. Y is up. Test positions are 65–230 m along this approach, 8 m to
either side and 3.5 m above the wheel centre. The runner favours 140 m.
A discontinuity, insufficient travel or absent hook blocks staging.

The key hypothesis is that some scenery positions are already baked in the
same metre frame as the wheel path. The scanner's bounds describe the stored
vertices only. A match in coordinates does not decode a scene transform.
The [planner](../../tools/track_import/world_star.py) uses one fresh dependency-aware
dcmod report to check all 2,641 recognized slots for sharing. It inspects
at most 48 nearby candidate draws and eight approach locations per draw.
It prefers landmark names and avoids road hints, skinned parts, impostors,
half precision, unsafe bindings and ambiguous formats. Names alone never qualify
a draw. The active scene layer, actual instance and visibility are unknown.

The planner selects 40 nearby triangles on the shoulder with measurable
vertical extent. All their original vertices must be within 9 m of the trial
centre and 4–16 m from the local travel line on the selected side. At least
20 XYZ rows must be free of retained triangles. Other recognized draws cannot
use the changed XYZ or index intervals. A batch can contain multiple props,
so the change may also leave a small gap at the original location.
The new 4.7 m outer diameter star uses 20 float32 XYZ positions and 40
triangles with opposite windings for two-sided visibility. The edit budget
is 240 position bytes plus 240 index bytes. All other bytes, including packed
normals, UVs, IDs, material choices and native draw counts, stay unchanged.
Inherited attributes may give odd shading or transparency. A full-file
expected hash, pack verification, fresh target scan and independent XYZ and
index readback must agree before the second launch.

The launcher's scenery option uses photo-mode quality values for static
objects and ground (LOD bias −4 and cull threshold 0.001). It does not force
a particular draw. Bounds, native transforms, patch overrides and streaming
are unchanged. Record sudden popping or a disappearing star. These observations
would justify testing LOD or culling and do not uniquely identify the cause.

## What counts as success

The diagnostic presenter's existing `BB_FRAME_DUMP_TRIGGER` records up to 18
presented frames per run. The runner converts the RGBA outputs to PNG, following
`SaveScreenshot` in `vk_presenter.cpp`. The wheel position at the trigger is
an approximation to the frame's pose. Rendering and file writes can lag.
The passage report checks a continuous trip from behind to beyond the
planned coordinate. It cannot determine what the GPU displayed.

Require the star in multiple modified approach images only, fixed relative to
a roadside landmark, growing and moving out of view with parallax as the car
passes. Compare similar positions in the control. One missing prop, a pack
mount or a positive passage report alone is insufficient.

Return `evidence.zip` in the printed directory. It includes selected approach
frames, diagnostic lines and available reports. The full raw captures, logs,
saves and proprietary packs stay private. On a failed gate keep the console
message and the ZIP. If the near-field test finds no eligible patch, review
`selection.json` against the measured path before attempting another edit.
Local-origin or instanced models require their native scene placement.

## Physics boundary

`run.json` records counts of relevant world resource types using dcmod.
`approach.json` joins wheel positions and load with positive-weight surface
slots by sample and wheel. Kind and the two raw grip fields can be compared
near the same route location. No association between a surface and a specific
road resource is implied. This does not alter Havok, road, DEM, trigger, grid
or vehicle physics resources. Identifying the native road contact provider
and its coordinates is required before adding physical custom road support.
