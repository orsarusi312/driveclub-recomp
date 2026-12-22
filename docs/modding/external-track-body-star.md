# Original geometry in the full-detail Ferrari draw

**Windows visual baseline, commit `6ca805777c9278aa4007ac5c1b8632e044bd50ad`.**
The supplied modified chase frame at 0:05.048 shows the hollow star and both
rings. The control at 0:05.091 shows the standard body. Both show 128 km/h.
This confirms original XYZ and topology on a moving vehicle with the inherited
material and attributes. The mottled shading is visible. Keep the original
comparison directory and screenshots privately. The next experiment targets
[stationary scenery](external-track-world-star.md) and leaves the car stock.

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

## Why the first preparation stopped

The Windows stock report for `0008a48ef19c8161_4_BODYShape` shows four
records at mesh offsets 190, 725, 1272 and 2065 and a draw at 2957.
[`FindSubs`](../../tools/modkit/src/cmd_mesh.cpp) groups records by inferred
position ID, index ID and both ranges. It then compares explicit mentions of
other vertex streams between consecutive recognized records. Only that second
comparison emits `inconsistent_stream_bindings_across_records`. Of the 12
listed vertex streams only one other stream has 37,433 rows. It is
`0003bb8ab8d7f798`, stride 44, with decoded normal and UV offsets 24 and 28
and an opaque suffix at 36. Its explicit mentions vary. The aggregate report
does not say which block omits the mention or whether the game inherits it.
`IndependentMentions` also rejects relocating missing or reused references.
Both general importer restrictions remain active.

The reported layout permits a narrower edit. The Windows reports identify
28 position peers and 236 index peers, including 27 common to both lists.
None of the 237 recognized peers overlaps either proposed edit on the same
resource. The limits below are exclusive. File offsets describe this particular
extraction only and are recalculated from the verified pack on every run.

| Resource | Elements | File bytes | Length |
|---|---|---|---:|
| `000358697e5a4690` float32 XYZ | [706, 10054) | [975529, 1087705) | 112176 |
| `0004ba5ff2875f1a` uint16 indices | [9282, 51738) | [3082002, 3166914) | 84912 |

Parts 5 and 3 meet the lower and upper position boundaries respectively.
Parts 3 and 5 meet the lower and upper index boundaries. The stager checks
each interval against peers using that resource, including index-only peers.
The audit covers recognized draws. Other native references remain unknown.

For this exact layout and blocker pair, `xyz-indices` checks the four raw
range records and draw table, records the preceding ID offsets in
`binding-records.json` and checks for mixed attribute mentions before staging.
The offsets are evidence of serialized mentions only. The plan writes only
XYZ and indices in the marker copy. The entire attribute stream stays stock.
Expect possible odd shading or texture coordinates. No IDs, dependencies,
materials, draw records, LOD tables, transforms or buffer sizes change.
Other layouts with inconsistent bindings remain blocked. Coherent layouts
retain the prior three-span plan with its separate normal/UV checks.

The stager verifies both packs and checks the entire marker hash against
stock plus the planned edits. It rescans the result, compares every native
XYZ and rebased index to the authored design and exports `readback.glb`.
The export may contain inherited normals and UVs. The generated `star.glb`
has the authored ones. A passing native readback proves serialization only.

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
For the reported pack expect `Star verified locally: xyz-indices, 237 peers checked`.
Leave the car stationary with the game focused. Press Print Screen around
five seconds into each race. The control exits automatically before the
marker run. Keep the same chase view in both. The lift is available explicitly
as a regression mode and is never part of this sequence.

Return the two gameplay PNGs, run.json, graphics/stamp.txt,
comparison/preparation.json, comparison/binding-records.json,
comparison/sharing.json, comparison/*-body.json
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
