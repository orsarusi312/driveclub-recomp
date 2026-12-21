# Original geometry in the full-detail Ferrari draw

[The body lift](external-track-body-lift.md) is the Windows regression baseline.
Keep those files. The new comparison asks whether original topology and positions
appear through the same part. The stock control is unchanged and both runs use
the same launcher full-detail setting, hash-checked executable and cloned saves.

![Blender preview of a hollow star flanked by two rings](../images/body-star-preview.jpg)

This is an offline Blender preview using a preview material. In the game look for
the three separate outlines above the rear deck, especially the hollow five-point
star in the middle. Color, reflections and occlusion can differ.

## What changes

[The generator](../../tools/track_import/vehicle_star.py) creates three closed
tube surfaces without using any original vehicle vertices, UVs or triangles.
Their XY profiles face the rear camera. The star varies its radius five times
per turn. The local envelope in metres is approximately X ±0.871, Y 0.898 to
1.580 and Z −1.476 to −1.364. These coordinates assume the Ferrari's local
axes. They do not set a world transform.

| Surface | Grid | UV patches | Stored vertices | Triangles |
|---|---|---|---:|---:|
| Star | 125 × 20 | 25 × 2 | 3,300 | 5,000 |
| Left ring | 104 × 22 | 8 × 5 | 3,024 | 4,576 |
| Right ring | 104 × 22 | 8 × 5 | 3,024 | 4,576 |
| Total | | | 9,348 | 14,152 |

The patch boundaries duplicate seam vertices. Every row is indexed. No
degenerate triangles or draw-count padding are needed. The generated
`comparison/star.glb` uses outward CCW winding. The loader reverses the
triangles for the native convention and adds the original first vertex to
each local index. The existing index buffer receives exactly 42,456 uint16
indices within the original interval.

The only target is `0008a48ef19c8161_4_BODYShape`. The stager checks all
recognized peers sharing its position, attribute or index streams. Sharing
a resource ID is allowed. Overlapping rows or index ranges stop preparation.
Position and index spans come from dcmod. The attribute header must be unique
and agree with the resource returned by `dcmod rpk locate`. The write uses
the decoded normal and UV offsets. It preserves the upper two normal bits,
undecoded fields and every byte beyond the supported prefix. Material and
opaque tangent behavior remain game-dependent.

No IDs, dependencies, draw records, LOD tables, transforms or buffer sizes
change. The expected file digest includes all bytes outside the three edited
regions. Both packs must pass dcmod verification. The target is exported again
and compared with the original design for indices, positions, normals and UVs.
A passing readback proves serialization only.

## One Windows comparison

Close the game and run this PowerShell block from the existing checkout.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    Set-Location -LiteralPath 'H:\DC-Track-Test'
    if ((git branch --show-current) -cne 'feat/external-track-foundation') { throw 'Wrong branch' }
    git pull --ff-only https://github.com/orsarusi312/driveclub-recomp.git feat/external-track-foundation
    if ($LASTEXITCODE -ne 0) { throw 'Update failed' }
    python .\tools\track_import\run_vehicle_marker.py --experiment star --dll-dir 'H:\MSYS2\clang64\bin'
    if ($LASTEXITCODE -ne 0) { throw 'Stop at this check and preserve the printed directory' }
}
```

The runner creates `work/body-star-*`. It builds the small graphics helper,
reuses verified stock data and stages both runs before starting the game.
Leave the car stationary with the game focused. Press Print Screen around
five seconds into each race. The control exits automatically before the
marker run. Keep the same chase view in both. The lift is available explicitly
as a regression mode and is never part of this sequence.

Return the two gameplay PNGs, run.json, graphics/stamp.txt,
comparison/preparation.json, comparison/sharing.json, comparison/*-body.json
and each run's stdout.log, stderr.log, result.txt and reads.txt. On failure,
keep the console error and any available reports. Keep packs, saves, binaries
and private re-exports local.

## Decision after the comparison

- A star and both rings in the modified view only establish original geometry
  rendered on a moving vehicle binding. Next choose a stationary scenery
  part with a known location, verify its transform and visible changes against
  a control, then try authored geometry there. Collision is a separate native
  resource problem. No physics or course data changes here.
- A hole or missing panel without the new silhouette is insufficient. Check
  the readback and the changed position prefix, then investigate winding,
  placement and inherited material behavior. An RPK read alone cannot prove
  submission or visible geometry.
- The original boot test changed slots and allocated independent buffers
  without the full-detail override. The lift changed all three conditions.
  The stock report records BOOTShape and any named BOOT_LOD alternatives
  alongside the body. Names cannot establish which LOD was selected.
  If attributing the old failure becomes necessary, compare the identical
  preserved boot replacement with only the graphics setting changed.
  A negative result would still leave the boot binding and material in
  question. This is unnecessary for the current body test.
