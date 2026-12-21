# Ferrari full-detail exterior comparison

**Verified Windows baseline at `a54c93c5acc5d88c6d85a5e8bcb7da788b01ffb3`.**
The user-supplied control at 128 km/h (0:05.100) has continuous bodywork.
At 127 km/h (0:05.166) the lifted roof frame and rear quarters are visibly
separated from the glass, lights and bumper. This establishes a visible
position edit under full detail. Preserve the original captures and run
directory privately. The next test is [original geometry](external-track-body-star.md).

The five supplied chase screenshots show no unambiguous three-hoop silhouette.
Speed, vehicle pose, camera distance, lighting and damage vary. They cannot be
subtracted as aligned frames. The reported Ferrari override proves file
selection. Neither that message nor an apparent glimpse identifies a drawn part.

## What changed in the experiment

[The launcher](../../launcher/graphics.cpp) documents a race minimum LOD of 1
and a minimum of 0 in HQ, photo and car selection. Its **Your car full detail**
option edits the default `viewed_vehicle` settings in `viewportquality.xml`
inside a private `global.rpk`. It sets `minimumLod=0`, `cullThreshold=0.0`
and the default CabCharacter bias to zero. The separate opponents option
changes `vehiclelodgroupdata.xml`. Leave that option off. In
[the launcher launch path](../../launcher/driveclub_launcher.cpp),
`BuildGraphics` supplies another `--mods` directory. The earlier direct
hoop runner supplied only its Ferrari pack. This gives a concrete reason a
high-detail part might be skipped. It does not establish the active LOD,
part visibility, or a cause for any of the five frames.

The previous Ferrari stock report lists BODYShape and separate BODY_LOD1Shape
through BODY_LOD6Shape entries sharing the index resource. BOOTShape part 3
also reports the main body part among its stream peers. The sharing list alone
cannot tell which vertices overlap. The new test checks this on the actual
pack before staging. It leaves every alternate mesh alone.

[dcmod car files](../../tools/modkit/src/cmd_car.cpp) resolves `fe_458` through
the vehicle table and lists files named for its asset. The runner records the
RPKs in run.json and requires the Ferrari model pack. The top mips pack carries
texture levels. Other names, including merged data, do not identify a second
active exterior model. The [benchmark](../../src/runtime_benchmark.c)
requests the car and chase view through game automation. [File lookup](../../src/runtime_file.c)
prefers loose overrides. The guest selects scene parts. The
[Vulkan rasterizer](../../gpu/shadps4/video_core/renderer_vulkan/vk_rasterizer.cpp)
receives bindings and direct or indirect commands without a decoded Ferrari
scene-node identifier. A prefix seen during a file read only establishes
that those bytes reached the read destination.

| Evidence | Geometry and binding difference |
|---|---|
| [Real-data test](../../tools/modkit/tests/realdata.sh) and [model notes](models.md) | BODYShape part 4 had half its triangles removed and part 5 was duplicated. Other reported in-game checks include a raised duplicate of the main body with computed normals and a custom ellipsoid. The real-data script checks counts offline. The repository does not establish the exact graphics settings of those captures. |
| [Boot experiment](external-track-three-hoops.md) | The historical own-buffer script targets boot part 0. That part failed current independent-reference checks. Our hoops used part 4 of the boot with new stream IDs, new triangle data, inherited material and partially decoded attributes. A validated pack and GLB readback cannot establish native use of those new bindings. |
| This test | Only the 9,348 position rows of `0008a48ef19c8161_4_BODYShape` move up 0.50 m in local Y. No duplication, reindexing, reference redirection, material reassignment or topology change. This rigid translation preserves the normal frame. The local-to-world matrix and native culling bounds are unchanged and remain undecoded. |

Both runs request full detail with the same launcher-generated graphics pack.
Only the marker copy gets the position edit. The entire control Ferrari RPK
must equal the verified archive bytes. The [stager](../../tools/track_import/vehicle_body_lift.py)
validates the embedded IDs, stock draw, vertex encoding, index range and all
recognized sharing peers. A shared ID mention is acceptable for this operation
because it never writes the ID. Overlapping position spans stop staging.
The whole modified file must match the expected hash with only the planned
Y edits. dcmod verifies and rescans it. Per-record nearest material IDs in
preparation.json follow the dcmod material lookup heuristic. They are hints
about the body and boot, not proof of shader execution.

## Archived regression command

Close the game. In PowerShell run the following block.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    Set-Location -LiteralPath 'H:\DC-Track-Test'
    if ((git branch --show-current) -cne 'feat/external-track-foundation') { throw 'Wrong branch' }
    git pull --ff-only https://github.com/orsarusi312/driveclub-recomp.git feat/external-track-foundation
    if ($LASTEXITCODE -ne 0) { throw 'Update failed' }
    python .\tools\track_import\run_vehicle_marker.py --experiment lift --dll-dir 'H:\MSYS2\clang64\bin'
    if ($LASTEXITCODE -ne 0) { throw 'Stop and keep the new experiment directory' }
}
```

The [runner](../../tools/track_import/run_vehicle_marker.py) keeps the
previous verified launch inputs and cloned-save workflow. It uses the
hash-pinned diagnostic executable from the pair run or out, the existing
dcmod and CLANG64. No cached DLL folder is required. The runner copies
only the executable and prepends the configured bin directory to the
child PATH. It compiles a [small helper](../../tools/track_import/vehicle_detail.cpp)
against launcher/graphics.cpp and launcher/datx.cpp in a fresh
`work/body-lift-*` directory. No game rebuild or launcher settings change.
The helper refuses an existing output directory. The only mods are the
private Ferrari and common full-detail graphics copies.

Keep the car stationary. Press **Print Screen** with the game focused about
five seconds into each race. Wait for automatic exit. The second run starts
once the control passes. Compare the roof, rear quarters and gaps against
the glass, wheels and lights. Look for vertical displacement rather than a
change of color. There are no hoops in this test.

The runner requires both override messages and `car_detail=1`. The latter
records the launcher's graphics stamp, not which LOD actually drew.
The existing 64-message RpkTrace uses a separate manifest per run.
`position-prefix=verified` means the corresponding stock or lifted samples
were read. Missing coverage is inconclusive. A mismatch stops the experiment.
A clearly raised panel supports use of that existing position span. The next
step would be authored geometry in the proven binding. If both views are
unchanged despite verified lifted bytes, the missing evidence is selection
of that body range in the active draw. Do not infer that all overrides fail.

Return run.json, graphics/stamp.txt, comparison/preparation.json, the two
*-body.json reports and each run's gameplay PNG, reads.txt, result.txt,
stdout.log and stderr.log. On failure include the error and detail.log.
Keep game assets, executable files and saves private.
