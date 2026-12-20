# One visible mesh test using a known vehicle part

**Decision at 3133ab7.** The two-donor spread probe remains available for
investigating the world pack. It is unnecessary for this visual test. Use an
existing rigid part that the player can put in view on demand. The test changes
only the local copy of that part. The new geometry is three hollow octagons on
a horizontal base. The center one is taller.

## Why this slot

- [The model guide](models.md) reports previous in-game results for a lifted
  Ferrari 458 boot lid with copied buffers and a custom ellipsoid replacing the
  body. The same guide reports that lifting Fraser Valley scenery left the road
  in place. These are historical findings from the project. We have no new
  gameplay capture for this marker yet.
- [The real-data script](../../tools/modkit/tests/realdata.sh) doubles
  `0008dd44e0ac42c5_0_BOOTShape` from the Ferrari 458 Italia pack using
  `--own-buffers` and checks for 610 vertices and 1032 triangles. Its
  [GLB edit](../../tools/modkit/tests/glbedit.py) duplicates all of both lists.
  That gives an expected stock slot of 305 vertices and 516 triangles. The
  boot is preferable to the main body because the body shares buffer mentions.
  Our tool checks the actual local pack and refuses a different layout.
- [The existing benchmark](../../src/runtime_benchmark.c) selects `fe_458`,
  a single-car Fraser Valley Forward time trial, noon, clear weather and the
  chase camera. `drive=none` leaves the player in control. Keeping the car still
  gives a repeatable rear view. The runtime checks loose files under `--mods`
  before archive fallback in [runtime_file.c](../../src/runtime_file.c).
- Blender's [add-on](../../tools/blender/driveclub_modkit.py) uses the same
  named-slot dcmod interface. The normal track exporter bakes transforms and
  can prepare authored data. Neither registers a new native scene node. For
  this first proof the generator supplies one original GLB with explicit
  positions, normals, UVs and indices, using the existing GLB writer and checks.
- [MeshProbe](../../gpu/shim/bbport_mesh_probe.h) tests sampled CPU backing
  bytes at direct draw recording. The [previous run](external-track-pair-coverage.md)
  exhausted its budget. Neither candidate had a matching index prefix.
  [BufferPath](external-track-buffer-path.md) exposes addresses, upload paths
  and shader bindings without a native scene identifier. Neither is required to
  see a distinct shape appear in a controlled comparison. No probe is armed here.
- A host overlay could display an image independently of the native scene.
  A [depth-aware post-effect](postfx.md) could position a procedural shape
  using camera data. Neither tests native indexed mesh import or the game's
  inherited material. A custom Vulkan pass would add camera, depth, render-pass
  and lifetime work before the first comparison. This test changes no renderer
  or guest code.

## One Windows comparison

Use the existing Windows checkout and the preserved pair-draw directory.
Close the game. In PowerShell run the following commands. No game build,
archive-wide extraction, world scan, Blender install or debugger is needed.
The existing `out\dcmod.exe` from donor validation already supports these flags.

```powershell
Set-Location -LiteralPath 'H:\DC-Track-Test'
if ((git branch --show-current) -cne 'feat/external-track-foundation') { throw 'Check the current branch' }
git pull --ff-only https://github.com/orsarusi312/driveclub-recomp.git feat/external-track-foundation
if ($LASTEXITCODE -ne 0) { throw 'Update failed. Preserve local changes.' }
python .\tools\track_import\run_vehicle_marker.py
if ($LASTEXITCODE -ne 0) { throw 'Stop at the failed check. Keep the new experiment folder.' }
```

Only if dcmod is missing, build just that tool in MSYS2 CLANG64 before running
the Python command.

```bash
cd /h/DC-Track-Test
bash tools/modkit/build.sh
```

The [runner](../../tools/track_import/run_vehicle_marker.py) reads the literal
image, content, patch and two game directory paths from the earlier
`work\pair-draw-c84b4c0c50da4fa887e7ed6307439472\launch.cmd`. It never runs
that batch file. It checks the recorded image, patch and executable hashes
and uses private copies of the executable and DLLs. It checks and separately
clones `work\road742-reader-consumer-123c703077484a289814451bdea22d5e\user`
for each run. It clears inherited BB variables in each child, sets
`BB_DMEM_MB=8056`, disables implicit Vulkan layers as in the prior run, and
uses a single private mods folder. Inputs and runtime settings are recorded
under a fresh `work\vehicle-marker-*` directory.

1. The tool extracts only `vehicles/ferrari_458_italia.rpk` with archive
   verification. It validates the control and replacement packs before launch.
2. **Control.** Wait until racing starts and the chase camera shows the car.
   Keep the game focused, leave the controls alone and press **Print Screen**
   about five seconds into gameplay. Take another a few seconds later if needed.
   The [presenter](../../gpu/shadps4/video_core/renderer_vulkan/vk_presenter.cpp)
   handles this key when the game is in front. Let the benchmark finish
   automatically after the three-second warmup and 30 measured seconds.
3. **Marker.** The second run starts after the control passes the checks. Repeat
   the same screenshot procedure. The expected difference is three open
   octagons, a taller center ring and a base above the rear deck. The boot
   submesh itself is replaced. The existing car material determines the color.
   A missing panel, lighting change or different camera alone does not count.
4. Compare the two PNGs side by side. Both must show the same vehicle and
   comparable gameplay view. A fresh PNG can still depict a menu or the wrong
   camera. The runner cannot judge this. It never reports visual success.

Return the new directory's `run.json`, `comparison/preparation.json`, both
`comparison/*-slots.json` files and, from each of `comparison/control` and
`comparison/marker`, the gameplay PNGs, `stdout.log`, `stderr.log`,
`exit-code.txt` and `result.txt`. If a check fails, keep the printed error
and available files and stop. Do not share packs, executable files, DLLs,
prepared images or user folders. A normal launch outside this runner never
uses these mods. Keep the evidence directory for comparison.

## What the checks establish

[vehicle_marker.py](../../tools/track_import/vehicle_marker.py) restricts the
report to the exact boot mesh ID and checks its sibling slots. dcmod still
parses the pack to resolve sharing. The code verifies payload IDs, compatible
static bindings, independent buffer mentions, draw records, counts and local
bounds. The original geometry has 408 vertices and 204 triangles. Its X/Z
footprint fits inside the donor and it extends 0.48 m above the donor maximum
Y. This deliberate lift is comparable to the project's earlier 0.5 m test.
Native culling bounds, actual material appearance and camera visibility
remain unverified.

The authoring GLB uses outward CCW triangles. A Blender preview exposed dark
faces when the native winding was used directly. The private mapped GLB
reverses triangle order to follow the negative edge cross used by
[ImportSub](../../tools/modkit/src/cmd_mesh.cpp). This convention is a
source-based choice pending the visual check. `--isolate-buffers` creates
fresh streams and appends indices. The tool checks old index bytes, new
ranges, sibling signatures, recorded offsets and a complete target re-export
including position quantization, normals, UVs and triangle order. The control
must be byte-identical to the extracted pack. Both runs must log the vehicle
override, race start, matching benchmark result, exit and a new screenshot.
The hashes and logs cannot prove individual pixel ownership.

The automated checks use synthetic RPKs, including a second part sharing
the original streams. Windows process tests simulate the launcher and its
outputs. They cover stale screenshots, missing override, failed benchmark,
changed inputs and separate save copies. Blender 4.3.2 imported and rendered
the generated marker locally with a preview material. The real pack and
Windows race were unavailable in the development environment.

## Decision after the comparison

A clear marker-only silhouette establishes an original mesh through the native
vehicle rendering path. It follows the vehicle. The next distinct problem is
placing an authored object at a fixed world location with a known transform,
active scene or patch resource, bounds and material. The documented scenery
lift is relevant to that step. Keep the [spread run](external-track-pair-runtime.md)
available for the separate world-resource question. A failure here should
first be classified by staging, mount, race/camera, or visible result.

This experiment creates no track entry, road surface, collider, spawn,
checkpoints or AI route. A visible car part cannot establish native road
physics or make Tsukuba drivable.
