# Two-donor budget exhaustion: evidence and bounded sampling correction

## Recovery and evidence provenance

The fork and recovered checkout were both at
`f74270cd036b23470d71c333add2671ecdf8946f`. The earlier execution had implemented
spread admission, native tests and summary validation but had not committed them.
Its native sanitizer tests and 123 Python tests had passed. The resumed Cloud
environment did not retain that checkout or its artifacts. This change recovers
the implementation from the retained execution record, finishes the report and
instructions, and validates it again on a fresh clone. No stashes or local edits
were discarded. Only the development branch is changed.

The preceding execution extracted and read all five files in
`driveclub_pair_evidence.zip`. The old attachment could not be downloaded again
after environment replacement. The findings below preserve that completed review;
they are not a claim of a second inspection of inaccessible files. Keep the user's
original ZIP and Windows experiment directory as the primary evidence:

`H:\DC-Track-Test\work\pair-draw-c84b4c0c50da4fa887e7ed6307439472`

| Evidence | Cross-check completed before interruption |
|---|---|
| `pair-result.json` | Exactly equalled a fresh summary of the supplied stderr |
| `stderr.log` | Both configured counts, gameplay arming, one closed lane, 4096 sampled occurrences, zero index/paired matches |
| `stdout.log` | Both prepared signatures and the same experiment trigger/user paths; expected RPK override; normal process termination |
| `preparation.json` | Both signatures and source/dependency hashes; donor report hash matched the earlier real `donor-pair.json` attachment |
| `hashes.txt` | Same experiment executable path; source RPK, image and patch hashes agreed with preparation and the established inputs |

The ZIP timestamps are consistent with preparation, launch and summary order.
The source RPK SHA256 is
`1d7822ef18458025a83bd733d429fa630bf70953c41298cbb722f6c104cdb564`;
the donor-pair report SHA256 is
`654dffbbcf7d322cb0d7d5282257e5a823f298b9bbfbee32a99c1889a53e5b33`.
The hashes file records experiment executable SHA256
`4d6e82c964bd06bd866ad8e38da0b5eb2ab9503749bde1bfe8ee69101fe7b2cf`.
The complete refreshed mesh report hash is
`7b60293087c23753133530cb69fd813f265d46f0b2e9a3caeb3eee439f205e62`.

These checks support one mutually consistent experiment, with no contradictory
identity evidence. They are not cryptographic process identity. The ZIP contains
no executable, RPK, commit file or separate hash measurement of the mounted copy.
Preparation reports a byte-identical stock copy; stdout confirms the override
path was used. It does not independently hash the bytes delivered by each read.
The runtime's normal-termination message is present; a numeric exit-code file is
not included. The summarizer's empty error list concerns probe-log consistency,
not the absence of all runtime warnings.

## What the run establishes

| Count | Attempts | Readable index samples | Index matches | Paired matches |
|---|---:|---:|---:|---:|
| 96 | 3527 | 3527 | 0 | 0 |
| 186 | 569 | 569 | 0 | 0 |

The budget counted occurrences, not unique resources. All admitted draws failed
the first 24 indices under exact or constant-delta comparison. None reached a
paired signature match. The 96-count donor consumed about 86% of the shared
budget, leaving about 14% for the 186-count donor.

The arming line was followed by a progress sample at 3200 attempts and then the
4096-attempt terminal sample. Progress checks use a five-second threshold:
the budget was spent by the next two nominal reporting intervals, not across
the intended 90-second observation. This suggests roughly ten seconds or less
of sampling, but probe lines lack timestamps and callbacks can be delayed;
it is not a measured wall-clock bound. The first terminal progress sample had
3,690,012 direct observations and 148,619 unchecked indirect observations.
By the last sample those totals were 19,356,479 and 613,173 respectively, while
offline matching counters remained frozen. Later draws were not sampled.
These are observation counters, not unique mesh counts or completed GPU draws.

Only six index-detail examples were logged, all for count 96:

| Index address | First three indices | VS / PS |
|---|---|---|
| `0x508b1ab38c` | 337,338,339 | `25d64865 / 8d9dd0a2` |
| `0x508c821c3a` | 1202,1203,1204 | `b38d0404 / 8d9dd0a2` |
| `0x50fa69f642` | 7180,7181,7182 | `1dbe4d8 / 83986f97` |
| `0x50fa6887e2` | 6639,6640,6641 | `1dbe4d8 / 83986f97` |
| `0x50fa69c2c4` | 4581,4582,4583 | `19000152 / c6c425e2` |
| `0x508d6f0f80` | 60,61,62 | `3c30981 / c65dc84` |

All six used readable 16-bit indices and element offset zero. Their first triples
could each be constant shifts of the expected 0,1,2, but some later index in the
24-index sample disagreed. The old `delta=0` on a failed match is a sentinel, not
evidence of a zero attempted delta. No 186-count example survived the shared
detail-log cap. Six distinct addresses do not demonstrate repeated identical
draws; repetitions among all 4096 occurrences were not measured.

The terminal progress snapshot includes 14,617 stride rejections, 894 format/rate
rejections and 1314 position-prefix mismatches. These count **binding checks**,
not distinct draws, and must not be used as a per-draw percentage. Examples
include stride 8 half positions and stride 12 float positions, neither of which
can satisfy the existing stride 12 / six-byte half-position signature. There
were also stride-12 half bindings with different bytes. No read, range or
base-vertex error establishes a fault in address sampling here.

Forty `replaced by mods folder` messages name
`/app0/worlds/canada_road_circuit_02_n.rpk`, with successful opens. The runtime
caps those messages at forty. This establishes archive override use, not scene
instance selection, LOD, visibility or either mesh's draw identity. Forward is
the user's observed route; the resource names do not prove their scene role.

## Renderer and matcher review

`bbport_mesh_probe.h` samples up to 24 indices and eight XYZ records from the
same recorded direct draw. `IndexDelta` permits one signed constant difference
across every sampled index. `Positions` then applies that delta and signed
base vertex to the signature's vertex start. The renderer's index resolution
already adds the draw element offset multiplied by index width; both 16-bit and
32-bit runtime indices are supported. A format/stride or base-vertex failure
can prevent a paired match, but cannot explain zero **index** matches.

The record callbacks and captured bindings run on their recording lane, including
the async recording paths. Indirect draws remain unchecked: their GPU-consumed
arguments are not a validated CPU draw signature. Shader-side fetching, reordered
indices, batching, repacking, changed scene selection and unobserved paths remain
possible. No one of those is established as the cause.

BufferPath proved acquisition/upload behavior for another shader-filtered sample,
not RPK ownership. The positive control proved a real draw can replay-match its
own bytes. Neither supplies a better donor already linked to visible pixels.
Existing frame diagnostics expose bindings and render targets, not pixel-level
resource attribution. Changing arbitrary geometry would therefore bypass the
missing association rather than establish it.

## Implemented decision

Finish the interrupted **existing-probe admission change**, not a new scanner:

- `BB_MESH_PROBE_SPREAD=1` is opt-in and requires the existing valid triggered pair.
- Keep the same 4096 maximum per lane and 90-second deadline. Divide time into
  32 windows, admitting at most 64 samples **per donor per window**. No carry:
  at most 2048 samples per donor, and the full budget cannot disappear early.
- Before spending quota, require one captured per-vertex binding with the
  signature's stride and XYZ width. These are already necessary matcher
  conditions. No size/shape, resource name, address uniqueness or ownership
  assumption is added. Rejected candidates read no guest bytes.
- Report considered occurrences, metadata rejections, quota skips, admitted
  samples and sampled-window bitmask separately for each count and lane.
- Report the first inconsistent index ordinal and values and the attempted
  first-index delta, with six index details per donor/lane. No extra memory reads
  are needed; the existing local sample supplies these details.
- Preserve exact/constant-delta and same-draw position requirements, default/OFF
  behavior, legacy eager mode, positive control, lane ownership and all memory
  validation. No address deduplication could hide a reused buffer's new contents.

This is bounded sampling, not exhaustive coverage or a claim of uniform random
sampling: eligible bursts can still occupy a window's quota. No guest writes,
GPU synchronization, resource replacement, shader changes or save changes occur.

## One next Windows action

Follow the updated [pair runtime guide](external-track-pair-runtime.md), which
contains the exact MSYS2 rebuild and complete PowerShell preparation/launch
commands. It uses a fresh `pair-spread-*` directory, the hash-validated prior
donor report, stock-copy RPK, known-good cloned save and both unchanged signatures.
No mesh scan, dcmod rebuild, WinDbg or parser breakpoint is needed. Arm when
driving is available on Forward, keep the game active for 100 seconds, then exit
normally. Do not modify geometry in this run.

Expect `spread admission`, `offline armed`, per-count `pair-admission` and two
`pair-result` records per armed lane. A missing terminal lane is **INCOMPLETE**.
Zero attempts can mean all observed bindings failed metadata admission: inspect
`considered` and `metadata-rejected` before calling it absent count coverage.
Fewer than 4096 attempts at the deadline is not budget exhaustion. A positive
result still requires agreeing recorded-draw and paired-binding lines.

Return the guide's listed logs, summary, preparation, signatures, hashes, commit,
arming time and exit code. The central new measurement is coverage over time
and per donor among bindings that the existing matcher can actually accept.
It cannot by itself prove why an unmatched resource is missing.

Only after a paired match should the corresponding exact mesh slot be considered
for the isolated bounds-preserving inset marker described in the guide. Even a
positive byte match is not proof of visible pixels or exclusive ownership.
If this bounded run has adequate coverage and no match, do not increase budgets
or repeat parser experiments: the remaining blocker is the lack of a verified
source-to-recorded-draw representation. No rendering, collision, persistent
Road742 allocation or drivable custom track has been established.

## Validation of this completed change

- `tools/track_import/test.sh` passed: dcmod build, native probe/resource tests,
  **123 Python tests, no skips**, standalone track probe and Blender 4.3.2 smoke,
  hierarchy, instances and reflected-winding checks. The prepared synthetic RPK
  fixture was supplied to the Python suite; no proprietary archive was needed.
- `SANITIZE=1 bash tools/test_mesh_probe.sh` passed with diagnostics ON and OFF,
  including legacy single/control/half modes and twelve paired scenarios.
  New scenarios cover wrong stride/format/rate without guest reads, independent
  per-count quotas, later-window admission, 32-window exhaustion, no eligible
  coverage at the deadline, malformed policy, index mismatch ordinal/delta,
  lane independence, unchanged input bytes and no post-terminal sample reads.
- `SANITIZE=1 bash tools/test_resource_trace.sh` passed, including BufferPath's
  separate-translation-unit and thread-local-state checks. Both sanitizer suites
  used AddressSanitizer and UndefinedBehaviorSanitizer.
- `tools/modkit/test.sh` passed its synthetic modkit and ATRAC9 tests.
- The Python summarizer accepted actual synthetic native-harness output in
  spread, spread-budget and spread-no-coverage cases, with agreeing admission and
  terminal counters. Per-parent-lane results were MATCHED, BUDGET_EXHAUSTED and
  NO_COVERAGE respectively; the worker lane independently demonstrated a match.
- `git diff --check` passed. Test logs and synthetic artifacts are retained in
  local `work/pair-spread-validation/`, excluded from the source commit.

These are Linux synthetic checks. The resumed environment did not rebuild or run
the full Windows game, execute PowerShell, or re-download the earlier evidence
ZIP. The new Windows integration and gameplay outcome require the single run
above. The earlier run's conclusion remains BUDGET_EXHAUSTED, not a rendering fix.
