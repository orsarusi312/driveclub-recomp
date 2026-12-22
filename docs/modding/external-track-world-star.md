# A stationary star on the Fraser Valley approach

The [Ferrari comparison](external-track-body-star.md) established visible original
geometry on the player's moving vehicle. The [model notes](models.md) report a
different test in which raising world vertices 60 m moved scenery including
barns and trees while the road stayed put. Neither test identifies a particular
scenery draw at the start line. The [track notes](tracks.md) distinguish the
main world from the patch, country-common and level-data packs. This experiment
edits one small part of one draw in a private copy of the main world only.

## Run once on the existing Windows installation

Close the game. Reserve at least 5 GiB on H, more for 4K or frame generation.
Use the existing diagnostics executable and dcmod. From the updated branch run

```powershell
Set-Location -LiteralPath 'H:\DC-Track-Test'
python .\tools\track_import\run_world_star.py
if ($LASTEXITCODE -ne 0) { throw 'Keep the printed experiment directory and error' }
```

The [runner](../../tools/track_import/run_world_star.py) uses the same verified
executable, prepared inputs, CLANG64 bin directory, 8056 MiB setting, chase
camera, time trial, weather and per-process save clones as the earlier vehicle
comparison. The Ferrari pack stays stock. Both drives use the same newly
built graphics pack with own-car full detail and scenery level 2. It builds
only the small settings helper. It checks the cached world against the archive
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

## Why the control comes first

The existing [track probe](external-track-runtime-probe.md) observes the four
wheel points, wheel loads and available contact material fields at the game's
FFB callback. The interpretation follows `runtime_mod_car_state` in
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
