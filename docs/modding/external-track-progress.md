# External-track continuation: implementation and status

## Forward patch rendering confirmed — contact assignment test pending

Keep the Windows run at `5e070fd285246f1beb007feb78376c80c2cb9bad`
as the four-draw regression baseline. Its 70-entry evidence ZIP has SHA256
`348878d3884c882cf7f0c8f7536090df9700622d93db8d84b13301204c5c1534`.
The Forward **update** override supplied all four raised signatures on
recorded draws (5625, 2166, 1059 and 552 indices, attempts 1, 1, 1 and
701). All four distinguished the raised samples from stock at delta zero.
This establishes command inputs, leaving visible pixels and LOD timing open.

The 160 mm profile yielded 46 wheel pairs and 16 high-rise pairs with
0.217 mm median grade-corrected delta. That supports separate wheel support.
There were 16 approach pairs and zero exit pairs on the original visual
grade. The remaining eligible exit samples differed by more than 3 m/s.
All four wheel loads were zero at stock samples 72–75 and visual samples
73–75, near +21 to +28 m. Those frames cannot establish loaded support. Keep the original measurement unchanged. On the same two
archived AI trajectories a separate pose-only replay yields 54 potential
pairs at -50..-16 m, 16 within ±7 m and 24 at +31..50 m. Require unique
serialized projections for actual candidate-grade comparisons. The stock
projection ends on body 50 near +19 m and resumes on 225 around +31 m.
Never bridge the gap or infer the next grade by extrapolation.

The update read covered vertices, indices32, materialIndices, weldingInfo
and MOPP code for `000a8fafc3a5c9e7`. The chain is physics data 3 → system
4 → body 50 → tree 51 → shape 52 → storage 53, with tree code 54.
The main and patch versions agree on these five arrays. Of 36 decoded
route bodies, 33 have equal array sets. None of the 530 unambiguous joint
projections distinguished providers by local index or >2 mm grade. Neither
byte coverage nor projection identifies a runtime body. The player hook
observes downstream weighted surface kinds without a query or shape key.

### Contact preflight corrected after zero-load split

Windows run `road-contact-motpeu69` at `00d5677a9b270b4bf78432aacf019f3db3ca1fbd`
stopped before staging or gameplay. The seven-file archive SHA256 is
`78bb257acd11f4cf7d744b4c03c8797fa0904a1dffbba26082e47a48776fb196`.
The loaded-only route map correctly omitted wheels 0 and 2 at visual
sample 121. The selector incorrectly required both entries and raised
`KeyError('121/0')`. Replaying the archived observation rows reproduces
the baseline exactly with 54 approach, 16 crest and 24 exit pairs.
The crest has four pairs per wheel, the exit six per wheel.

| Capture | Wheels 0 and 2 | Wheels 1 and 3 | Role |
|---|---|---|---|
| Stock 120 | 1008.372 and 2105.218 N, kind 4 | 4691.984 and 5207.029 N, kind 0 | Loaded split on body 35, faces 1894/1897 versus 4770/5566 |
| Patch visual 121 | Both 0 N, reported kind 4 at weight 1 | 3909.257 and 5280.813 N, kind 0 | Left positions available for geometry only. Right wheels project to body 35 faces 4774/4766 |

An earlier AI capture (`d3d021fd…`) also reports kind 4 on wheel 2
under 2159.761 N at XZ distance 0.193 m from stock 120/2. This is
corroborating telemetry only. It supplies no runtime shape key.

The loaded stock split nominates body 35, material 2. The new
`materials.json` evidence shows that storage 38 and storage 53 each
have exactly one key 63593, both at index 2 with filter -1. Their tables
have different orders. Body 50's original crest index 3 maps to 63505.
The table join supports testing 3 → 2. It cannot establish active
provider ownership. The 37 selected faces are unchanged.

The corrected selector verifies raw loads and weighted reports. Only
the two zero-load visual positions get separate `geometry_only` records.
They contribute nothing to loaded counts, contact votes or wheel pairs.
The old archive lacks their projections. Require each to have one
consistent geometric intersection on body 35 material 2 on the local
patch. Missing, conflicting or ambiguous projections stop preflight.
Review `materials.json` (including `split_telemetry` and `geometry_only`)
and `failure.json` for the sample, wheel, stage and reason on failure.

### Exact next step — one automatic AI contact test

Run `tools/track_import/road_compare.ps1 -Contact` from a fresh checkout.
It finds the four-draw archive under `H:\DC-Track-Test\work\road-compare-*`
by digest and uses its sibling `private` patch, `graphics` and
`visual/runtime/DriveClubGame.diagnostics.exe`. Keep the stock archive
`road-compare-6nv_t5y4/evidence.zip` and TC2000 reference in place.
The original saves, game packs and earlier work folders remain read-only.
One AI pass runs with a fresh user clone, 40 ms crest telemetry, no frame
readbacks and no draw probes. No diagnostics build is required.

1. Decode the original v4 payload, verify the TOC span and stored hashes,
   and check both storage tables and shape references. Require the
   loaded stock split, visual spatial checks, a unique shared material
   key, unchanged filter -1, distinct target index and no contrary
   loaded observations. Revalidate both tables from the pinned RPK.
2. The archived body-50 projections give 37 distinct faces in the
   ±7 m window. Recompute on the local data with unique route hits.
   Reject non-asphalt control observations, large triangles outside
   the guard, insufficient pairs or alternate material arrays. Change
   only those one-byte indices in a new loose copy, max 80. Verify the
   full pack, re-decode the payload and check every byte against the
   plan. Preserve vertices, topology, MOPP, bounds, filters, material
   tables and welding. A different surface may affect grip and the AI line.
3. Return the printed `road-contact-*/evidence.zip` even on failure.
   Check `materials.json`, `projection.json`, `baseline.json`,
   `plan.json`, `patch-read.json`, `contact/approach.json` and
   `measurement.json` or `failure.json`. Original projected face labels
   and staged indices are separate. Require header and entire material
   array read coverage. Compare separately to both archived runs using
   the same one-to-one wheel, speed, heading and spatial gates. Require
   two pairs per wheel per band. No interpolation across unloaded samples.
4. `localized_material_response` requires repeated kind 4 per wheel over
   edited faces and clean kind 0 flanks against both controls. This would
   link the patch assignments to downstream tyre selection. Registration,
   the vertical query owner and shape keys remain independent questions.
   `no_observed_switch` leaves conversion, competing providers and a
   separate support path open. Other results require inspecting coverage
   or mixed contacts. Never infer physical lift from this material test.

Before a height test, establish the wheel hit body and shape key, then
use compatible shape cooking or registration with fresh bounds, MOPP and
welding. The 192-vertex preview alone cannot certify the 432 affected
faces. Translating this entire body would break joins across 4,535 faces.
No road elevation, vehicle forces or suspension writes in the contact test.

## Historical Forward crest — same-draw comparison and update ownership

**Last Windows result.** The AI-realigned trial at
`780262b0ec26fa78c5ad12f18bf4dc826d149af6` completed. Preserve its evidence
(SHA256 `d3d021fdf67ba3bd02cabea78838deeae7ff54d150f8df139c99adb0cbe54703`)
and the earlier stock AI reference described below. The realigned trial
changed 409 Y values in the main pack. It produced 92 paired observations,
30 with at least 8 cm planned rise in both passes. The latter had a median
planned rise of 137.49 mm at the modified wheel positions, a median
grade-corrected wheel delta of 0.158 mm and a maximum absolute delta of
2.33 mm. No modified draw matched. This leaves visual consumption open.

| Slot | Count | Stock matching offset | Realigned offset | Latest attempts / index matches |
|---|---:|---:|---:|---:|
| 0 | 5625 | 2448 | 4095 | 1024 / 0 |
| 1 | 2166 | 372 | 342 | 256 / 256 |
| 2 | 1059 | 423 | 72 | 256 / 256 |
| 3 | 552 | 336 | 516 | 1024 / 131 |

Offsets are in index elements. Counts for slots 1 and 2 are power-of-two
snapshots. The earlier probe only printed a binding address and base on
success. Zero in those fields cannot diagnose an absent binding. The stock
windows had constant index deltas -420, -458, -458 and -458. Slot 0's
new window never passed the full 24-index gate. The other slots reached
that gate but produced no exact XYZ matches. The logs cannot distinguish
other coordinates from unsupported bindings, bounds or read failures.

**Run once.** From a fresh short H: worktree use
`tools/track_import/road_compare.ps1 -ProviderCheck`. The runner builds
new diagnostics with the comparison introduced in `bb957b1`. Keep
`work/road-compare-6nv_t5y4/evidence.zip`, `work/road-trial-b99fdu63`
and previous inputs intact. It replays the same stock AI trajectory and
launches at most one new AI drive. No manual steering. Return the printed
`evidence.zip` even on preflight failure.

1. The update contains 652 mesh resources, a separate scene/solids
   dependency and a distinct Havok resource. A different ID can contain
   the same triangles. Inspect `update-check.json` for both windows per
   candidate. The previous failed windows have independent stock hashes.
   Check in particular whether the update predicts a nonconstant shift
   at 4095 and preserves rebasing at the other three windows.
2. Only four unique stock controls with matching draw counts, 24 recorded
   indices including their observed shifts and three exact stock XYZ rows
   qualify the update for further checks. Validate common scene, storage,
   layout, exclusivity, bounds, measured coverage and readback. If selected,
   stage only the update pack. If the anchors do not uniquely identify all
   four, compare the hash-pinned main variant with the new probe. A failed
   safety check stops the test. No collision edits or automatic second race.
3. In `visual-draws.json` inspect `comparison` by lane and slot. Each
   sampled primary triangle is read once per binding and compared to both
   XYZ expectations. A full 24-index match is required for either positive
   count. The independent old XZ control can pass with a changed Y.
   `mismatch=-1` means the new index window agreed up to constant rebase.
   Masks of 7 mean all three corners. An XZ-only agreement can quantify
   unexpected vertical offsets. Counts remain snapshots. A direct draw
   match does not establish presentation, exclusive ownership or collision.
4. Review `position-read.json` and `patch-read.json` or `main-read.json`.
   Only the staged loose pack is traced. The 64-event cap covers both
   resources. A span overlap is file-read evidence only. Preserve
   `measurement.json`, the frame pairs and actual probe results separately.

### Physics handoff

Both tagfiles verified tree 51's link to MOPP code 54. The five measured
array hashes agree, including the 39,370-byte code. The main trace saw
only the first 28,142 bytes of the resource. Both stock and realigned drives
projected onto material index 3 in all 92 measured wheel positions per pass
in both providers. The wheel telemetry supplies blended surface fields,
not the query hit key. The simulated lift affects 192 vertices and 432
faces with 623 shared edges and no local nonmanifold edge. Two stored
vertices were outside the decoded AABB before and after. Neither result
validates the acceleration structure.

Use `providers.json` → `route` and the two body reports to check the
archived drive against supported triangle arrays in the same two physics
systems. Unique projected differences over 2 mm or different material
indices are leads for a natural control elsewhere on the route. Inspect
skipped bodies, edge ties and coordinate transforms. Agreement alone
cannot identify the active provider. Even distinct material indices may
refer to equivalent properties. A definitive physical test still needs
the registered body and shape key from a real wheel query. The recomp
host exposes post-query surface blends, not a verified registration API.
Do not change wheel positions, grip or FFB to simulate support.

Only advance to a physical variant after identifying that owner. Use
compatible cooking of the local collision shape with fresh MOPP, welding,
bounds and material mapping, or a verified native construction/registration
path with correct broad-phase and streaming lifetime. Translating body 50
would move 4,535 faces and disrupt seams. Retain this visual-only trial
and the unchanged AI stock archive as separate controls.

## Historical setup — realigned main-pack trial (completed)

The Windows capture at `a581755104db812319ec103fb13c332c74977a35` is the
stock reference. Keep `work/road-compare-6nv_t5y4/evidence.zip` unchanged
(SHA256 `8866731d1caa66409752068402b2b5d34a379a0472793b8f756923fc34c9a5bb`).
The stock AI race exited 0 with 139 poses, 556 wheel observations and 556
weighted contacts. All four **stock** ground signatures matched during draw
recording. The coverage stop prevented the modified launch. At the old
peak, the car centre was roughly 4.82 m to one side of a 2.5 m half-width.
A local straight-line fit to 20 consecutive poses within 20 m gives a
signed offset of -4.813 m, slope 0.01586 and maximum residual 0.049 m.
This supports relocation within the same four draws. The previous 16 cm
pack remains a separate baseline.

### Single next experiment

Use `tools/track_import/road_compare.ps1 -Realign` from a clean detached
worktree. Keep the existing `H:\ws-0132fcc403\out\DriveClubGame.diagnostics.exe`,
original extractions, TC2000 evidence, crest evidence, cloned-save source and
`work/road-trial-b99fdu63`. No build, manual steering, or second stock pass.
Dependencies are checked against pinned hashes before extraction. A fresh
`work/road-compare-*/evidence.zip` is the return artifact even on rejection.

* Fit geometry to the archived drive before launch. Measure the actual
  wheel XYZ without moving observations. Keep the 32 m length, 5 m core
  and cosine shoulder blend. Try heights 16, 14, 12, 10 cm in that order,
  lateral biases 0, +0.5, -0.5, +1, -1 m and shifts 0, -2, -4, -6 m in
  the original station convention (-4 is the previous peak station).
* Reject missing or ambiguous heights, shared position rows, changed
  identities, raised Y beyond stored draw bounds, failed 99-point checks
  or profile/inter-draw errors over 40 mm. Require a high triangle per
  draw, two loaded samples per wheel at or above 8 cm predicted lift on
  every draw and outside references on both sides. Only a validated
  private copy with Y-only differences and complete readback can launch.
* Inspect `alignment.json`, `lift.json`, `visual-draws.json`, previews,
  `measurement.json` and per-pass reports independently. A recorded
  modified triangle does not imply visible pixels. Matching still requires
  the same wheel, at most 4 m longitudinal, 0.6 m lateral, 3 m/s speed
  and 0.08 rad heading difference, minimum 5 m/s and one-to-one pairs.
  Stock frames are archived previews. Wheel Y and load are observables,
  not suspension travel or native hit coordinates.

### Serialized collision and the physical trial gate

Both complete v4 reports (hk_2013.1.0-r1) trace physics data 3 → system 4
→ body 50 → MOPP tree 51 → extended mesh 52 → triangle storage 53.
These are tagfile object numbers. The main resource is `000a8d7dfa09480a`
and the patch resource is `000a8fafc3a5c9e7`. Storage 53 contains 2,323
three-component vertices, 18,140 packed integers consistent with 4,535
four-word records and 4,535 material index bytes. The fourth word remains
uninterpreted. Mesh 52 has 4,535 welding entries. In each report the
candidate has 1,174 grade faces, 1,727 shared edges, zero nonmanifold edges
in the selection, five matching anchor faces and one connected component
covering 66/66 original probes within 0.258 mm. These probes precede the
AI relocation. No inference of registration follows from the fit.

The new read-only audit requires the direct 51.code → 54 link to the
39,370-byte MOPP program, which the old mesh link filter omitted.
Compare `world-body.json`, `patch-body.json` and `providers.json` for
field values and hashes of coordinates, indices, material indices, welding
and code. The wheel reports predict candidate triangle ordinals and
material indices at recorded XZ in storage coordinates. Preserve ambiguity
at edges. Neither the triangle ordinal nor a material byte is a verified
contact key. The proposal reports simulate displaced vertices only in
memory. Check actual transform fields, bounds, grade agreement, connectivity
and overlaps before considering a cooked shape. `main-read.json` covers
the loose main payload only, with a 64-event limit. It cannot determine
registration or exclude the packed patch provider.

The six tyre-field groups include bulk loads at `0x8007c09d0`. No group
demonstrates the contact producer. The next physics requirement is a
specific registered body/shape and hit key in the wheel query linked to
one provider. If serialized meshes are identical, coordinates alone cannot
choose one. Preserve the registration and unload lifetime, material mapping
and collision filters. A physical variant requires rebuilt acceleration,
welding and bounds or a verified native shape construction/registration
interface. Moving the entire body also moves unrelated faces. Editing only
vertex Y under stale MOPP code could miss contacts. Keep this visual-only
pass as the separate control for a future physical variant.

## Historical setup — first stock AI capture

From a **fresh** short H: worktree with a name of the form `ws-0123456789`,
run `tools\track_import\road_compare.ps1 -AiCrest`. This builds private
CLANG64 diagnostics, pins the hash for both launches and uses the existing
validated stock and trial packs. Leave game controls alone. No manual line
matching or recorded input is needed. The existing benchmark calls
`DriveClubTestHelpers:SwitchToAI()` at Racing and periodically clears
UnderPlayerControl. This is a repeatable configuration without a guarantee
of deterministic trajectories. Check the actual coverage. The stock
pass must collect valid player poses, frames and loaded observations
in the crest before starting the visual pass.

* `BB_TRACK_PROBE_CREST=1` selects a 40 ms minimum interval after a valid
  pose inside the local box, reverting to 500 ms outside. The 600-sample
  process cap remains. Inspect observed near-crest cadence and callback
  counts. Keep all existing position, speed, heading and coverage gates.
* `BB_ROAD_DRAW` uses four read-back draw counts and a frame capture trigger
  on approach. Each draw checks 24 indices at a specific internal offset
  allowing a constant rebase, then the exact three XYZ values in index order
  with signed base vertex applied. Each tested corner differs by at least
  8 cm between packs. The existing rasterizer callback only observes direct
  indexed recording. Up to eight lanes can check 1,024 attempts per target,
  stopping independently on the first match per lane and target.
  `road-signatures.json` maps slots 0 through 3 to the main draw and LOD1–3.
  Check `stock-draws.json` and `visual-draws.json` with the frames. A positive
  record proves sampled backing bytes at recording time. It cannot establish
  a visible pixel, exclusive LOD, GPU completion or wheel support.
* Offline replay of the 515fd30 reports gave a minimum same-wheel lateral
  separation of 2.10658 m within 4 m longitudinally. Compare each wheel's
  median height above stock at predicted rise ≥8 cm against that same
  wheel outside ±16 m with rise ≤1 cm. Visual-run differences were
  −3.09, −0.04, +0.05, +1.14 mm in wheel order. Only 1–2 observations
  qualified per wheel in each region. This suggests the original grade
  but cannot resolve suspension, alternate surfaces or cross-run differences.
  These independent checks never promote an insufficient paired result.

### Collision review in the same run

Keep `work\road-trial-b99fdu63` as the input. Return the **new** printed
`work\road-compare-*\evidence.zip` even on insufficient coverage. Check
`world-indices.json` (000a8d7dfa09480a) and `patch-indices.json`
(000a8fafc3a5c9e7) separately. Require `tagfile.complete` before tracing
references. Check SDK, stop layout if incomplete, class and subpart fields,
trailing bytes, physics-to-mesh paths and `serialized_crest`. The latter counts
coordinates after the end tag and distinguishes opaque data from aligned
three- or four-component vectors. It tests named byte/packed integer index
fields only for a unique, direct vector origin on that same remembered
object. The two tested list strides are hypotheses. Reject out-of-range
corners. Inspect connected coverage of the 66 reference positions,
shared edges, nonmanifold edges and the parent chain independently of the
legacy heuristic `crest` results. A graph walk or a nearby surface alone
cannot establish the collision provider selected at runtime.

The tyre check keeps the original guarded 128 KiB code region and separates
immediate clears, vector stores, possible scalar pairs and indexed writes
to a single array. It also tests constant displacement multiples of the
four wheels' 0x5d0 spacing without joining different multiples. These are
static leads. To justify a physics experiment, identify a positive contact
producer and connect its query result to a registered body, shape and subpart.
Do not patch material weights or move coordinates under an unchanged MOPP.

Validation here covers synthetic v4 streams, a serialized body/shape link,
packed indices, wrong corners, partial input and the bounded draw callback.
The archived reports do not contain the raw tagfiles or prepared guest image.
Actual tag decoding, AI player callback availability, paired coverage, edited
draw matches and visible elevation still require Windows evidence.

## Forward crest follow-up — Windows archive from 515fd30

Preserve evidence SHA256 `a1290597907a50d614ccf767fbacefff0c9d0ac688f396286180189a32f93854`.
Both manual runs exited 0. No matched frames or same-wheel pairs qualified.
The Capstone self-test passed and the guarded 128 KiB tyre window skipped zero bytes.

* At 0x8007cc380 and 0x8007cc820 the six explicit assignments to +2e0 through
  +300 clear the pointers and weights. At 0x8007c5a40 the pointer reads and
  weight multiplies are consistent with downstream surface blending. At
  0x8007b8360 and 0x8007b7740 aligned vector stores span the offsets.
  Capstone 5.0.6 can mislabel these loads/stores. Object identity, the producer
  of positive contacts, the query and the support height remain unknown.
* Both legacy streams stopped after reading version 4 at offset 34.
  For v4, read the pooled SDK string before metadata, respect columnar
  struct members, integer prefixes and packed vector component counts.
  Format references are MeitouClient `docs/formats/havok-tagfile.md` and
  py-creation-lib `native/havok/src/hkx/tagfile2014.rs`. Tests exercise synthetic
  streams. Require a complete walk and inspect trailing bytes, actual object
  links, subpart sizes, coordinate array starts and separate index coverage
  in both pinned resources. Even a valid serialized path cannot identify
  runtime registration. Keep physics data unchanged.

## Historical checkpoint — Forward road, stock versus visual rise

The Windows offline trial at `36d1c73` passed. Preserve
`H:\DC-Track-Test\work\road-trial-b99fdu63` and its original ZIP (SHA256
`1ccb84392090434ec32bccde0c85dcb03fd5b77fabd3c65bda43de1a4a3318e6`).
The private pack has SHA256
`1f27dac4d8446f16ee1d218859bdf41a948d3168a64e48d584e5bf937f03ca28`.
It changes 119, 178, 119 and 73 rows respectively in the four candidate
draws below. The common profile is 16 cm high with a 32 m length and 5 m
core width, shifted −4 m to fit the stored bounds. Stock centre at the peak
is (1479.1157, 60.5872, 796.6328). The largest inter-draw difference was
29.027 mm. The largest main-draw profile error was 1.319 mm. The 0.826 mm
maximum lattice discrepancy is between the two offline GLB representations.
No drive, physics edit or active LOD identification occurred in this trial.

### Collision evidence and missing link

* Both pinned Havok payloads start a legacy binary tag signature at offset
  24. Strings include hkpExtendedMeshShapeTrianglesSubpart, hkpRigidBody,
  hkpPhysicsSystem and hkpMoppBvTreeShape. The two regions have pairwise
  equal ordered XYZ bytes despite the differing payloads. Of 734 distinct
  crest coordinates, 319 project within one metre of Shape2117, and **all
  319** are within 0.337 mm vertically. This is strong agreement with the
  stored grade in the measured region. It does not determine transforms,
  topology, registration or which layer supplies wheel contact.
* None of the reported crest layouts of successive XYZ triples shared an
  edge. The best component covered 1/66 at −4 m. No edit to either Havok
  resource is justified. The ten observed level road_data positions share
  a byte phase at 88-byte spacing or multiples thereof, consistent with a
  separate series of records. The fields and purpose are still unknown.
* `road_tags.py` checks a bounded subset of the legacy v3/v4 format
  ([format reference](https://github.com/redstrate/Physis/blob/HEAD/src/havok/binary_tag_file_reader.rs)).
  Check version, stop position, class members, coordinate-containing array
  spans and object references. Unsupported data produces a partial report.
  Even a complete path is a serialized reference, never evidence of a live
  registered shape. `road_indices.py` independently tests 12-byte vertex
  origins from tag fields, long metric runs, and unique 1 mm visual face
  anchors. It tests 16/32-bit little-endian lists and decoded packed integer
  arrays at steps 3 and 4. Reordered vertices and alternate triangulations
  are allowed. Check voting limits, shared edges, nonmanifold counts,
  loaded wheels from both drives and 66-point coverage. A miss does not
  rule out compressed indices, strips, separate subparts or another query.
* The known tyre code at +0x7c5a40 consumes up to three material pointers
  and weights. The writer and the geometric hit producing them remain
  unknown. The host telemetry observes their downstream state. The trial
  had no Capstone, so there was no native code result. The new runner
  decodes only the bounded tyre neighborhood, skips guarded fragments,
  includes short pre-store context and handles vector stores spanning both
  fields. Capstone 5.0.6 and 5.0.7 misclassified the tested MOVUPS memory
  destination. The regression checks both directions. Follow a candidate
  writer back to the actual query and compare its returned shape/subpart
  with the serialized graph before considering any native change.

### Previous manual comparison (completed at 515fd30)

Run `tools\track_import\road_compare.ps1` from the verified development
revision. Defaults use the above archive and private pack, existing game
inputs in `H:\DC-Track-Test`, the original full-detail settings, fresh clones
of the previously verified save and the diagnostics build in
`H:\ws-c68eb0ceaa\out`. The script records host Python compatibility, then
uses a private SHA256-pinned embedded CPython 3.12.10 x64, packaging 25.0
and Capstone 5.0.6. PyPI has a py3-none-win_amd64 wheel. The prior pip error
alone cannot distinguish an incompatible tag from package-index problems.
There is no global installation, pip resolver or game rebuild. The isolated
decoder must load and pass its x86-64 self-test. Use `-Offline` only to
suppress gameplay. Do not regenerate the successful trial.

The two automatic launches use the stock copy first and the exact staged
visual-only pack second, with the same vehicle, chase camera and daylight
configuration. Drive manually along the same line, clear the crest and keep
moving until automatic exit. TrackProbe samples about twice a second. Aim
for the same steady speed through the crest and avoid braking there. The
stock gate requires loaded observations inside the raised area. If it
fails, there is no second launch. Return the printed `evidence.zip` even
on failure. Private game files, images of the executable, full logs and
saves stay local. Setup errors have a separate ZIP in the new tools folder.

Review the closest frame pairs and previews manually. Coordinates are
trigger poses, with possible presentation lag. Compare `measurement.json`
and the per-pass reports. Observations match one-to-one by wheel within
4 m longitudinally, 0.6 m laterally, 3 m/s in estimated forward speed and
0.08 rad heading. The height residual subtracts the stock grade at each
wheel's own XZ. The high-rise summary requires all four wheels represented
where both predicted lifts are at least 8 cm. Check approach/departure
offsets, loads and sampling separately. These are observational comparisons.
Neither a screenshot nor a changed wheel height proves the road collider.
If the comparison is inconclusive, preserve it and resolve the native
query or obtain denser local measurements before attempting a collider.

Latest local validation passed 219 Python tests with Capstone 5.0.6, the
native modkit self-test and TrackProbe tests. Archived telemetry replay
covered the 8 sign-drive wheel rows. PowerShell syntax, dependency extraction,
hashes and setup failure packaging were checked on Linux. The private
Windows interpreter, real tyre sites, subpart decode and game passes still
require the Windows installation.

## Previous checkpoint — Forward crest investigation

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

The completed `road_trial.py` followed `inspect_crest.py`. Keep its original
outputs intact. The following describes the historical trial checks.

### Decision gates used for the road trial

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
