#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""One original three-hoop mesh in the documented Ferrari boot slot. Local files only."""
import argparse
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys

import track_import as glb
from prepare_resource_trace import digest, manifest

PACK = 'vehicles/ferrari_458_italia.rpk'
TARGET = '0008dd44e0ac42c5_0_BOOTShape'
# tools/modkit/tests/realdata.sh doubles this exact part to 610 vertices / 1032 triangles.
STOCK = (305, 516)


def hoops(bounds):
    """Closed, flat-shaded octagonal frames facing +/-Z. Metres, Y up."""
    lo, hi = [glb.vector(v, 3, 'boot bounds') for v in bounds]
    dx, dy, dz = [b-a for a, b in zip(lo, hi)]
    glb.require(0.45 <= dx <= 2.5 and 0 <= dy <= 2 and 0.1 <= dz <= 4 and
                max(map(abs, lo+hi)) <= 6, 'unexpected vehicle-local bounds')
    cx, top, cz = (lo[0]+hi[0])/2, hi[1], (lo[2]+hi[2])/2
    width, depth = min(1.45, dx*0.92), min(0.16, dz*0.75)
    mesh = dict(positions=[], normals=[], uvs=[], indices=[])

    def face(a, b, c, d):
        ab, ac = ([q[i]-a[i] for i in range(3)] for q in (b, c))
        cross = [ab[i-2]*ac[i-1]-ab[i-1]*ac[i-2] for i in range(3)]
        length = math.hypot(*cross)
        base = len(mesh['positions'])
        mesh['positions'].extend([a, b, c, d])
        mesh['normals'].extend([[v/length for v in cross]]*4)
        mesh['uvs'].extend([[0, 0], [1, 0], [1, 1], [0, 1]])
        mesh['indices'].extend(base+i for i in (0, 1, 2, 0, 2, 3))

    def extrude(loop, hole=None):
        front, back = ([[x, y, cz+side*depth/2] for x, y in loop] for side in (1, -1))
        if hole:
            inside, rear = ([[x, y, cz+side*depth/2] for x, y in hole] for side in (1, -1))
        else:
            face(*front)
            face(*reversed(back))
        for i in range(len(loop)):
            j = (i+1) % len(loop)
            face(back[i], back[j], front[j], front[i])
            if hole:
                face(front[i], front[j], inside[j], inside[i])
                face(back[j], back[i], rear[i], rear[j])
                face(rear[j], rear[i], inside[i], inside[j])

    # Stay inside the boot footprint. The raised silhouette is deliberate and
    # capped below the +0.5 m lift used by the modkit's real-data experiment.
    extrude([(cx+x*width, top+y) for x, y in
             [(-0.5, -0.04), (0.5, -0.04), (0.5, 0.04), (-0.5, 0.04)]])
    for center, radius, height in [(-0.33, 0.14, 0.31), (0, 0.17, 0.44), (0.33, 0.14, 0.31)]:
        def ring(scale):
            return [(cx+width*(center+radius*x*scale), top+0.04+height*(1+y*scale)/2)
                    for x, y in [(1, .45), (.65, 1), (-.65, 1), (-1, .45),
                                 (-1, -.45), (-.65, -1), (.65, -1), (1, -.45)]]
        extrude(ring(1), ring(0.54))
    return mesh


def native_winding(mesh):
    # Keep the authoring GLB CCW for Blender. ImportSub's computed native
    # normal is the negative edge cross, and it copies supplied indices verbatim.
    indices = mesh['indices'].copy()
    indices[1::3], indices[2::3] = indices[2::3], indices[1::3]
    return dict(mesh, indices=indices)


def check_roundtrip(expected, actual, half):
    glb.require(actual['indices'] == expected['indices'], 'marker topology changed')
    for key, tolerance in [('positions', 0), ('normals', .005), ('uvs', 1e-5)]:
        rows = actual[key]
        glb.require(rows and len(rows) == len(expected[key]), f'{key} count changed')
        for values, reference in zip(rows, expected[key]):
            for value, original in zip(values, reference):
                if half and key == 'positions':
                    original = struct.unpack('<e', struct.pack('<e', original))[0]
                glb.require(abs(value-original) <= tolerance, f'{key} readback mismatch')


def prepare(dcmod, source, out):
    """Fail closed on a different pack version, ambiguous slot or failed readback."""
    source = Path(source).resolve(strict=True)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    original = digest(source)

    def run(*args):
        result = subprocess.run([str(dcmod), *map(str, args)], capture_output=True,
                                encoding='utf-8', errors='replace')
        glb.require(result.returncode == 0, result.stderr or result.stdout)
        return result.stdout

    def inspect(pack, label):
        verify = run('rpk', 'verify', pack)
        glb.require('1 packs checked, 0 failed; resources whose payload names another identifier: 0'
                    in verify.splitlines(), f'{label} pack verification failed: {verify}')
        scan = json.loads(run('mesh', 'scan', pack, '--target', TARGET[:16]+'_*'))
        (out/f'{label}-slots.json').write_text(json.dumps(scan, indent=2), encoding='utf-8')
        rows = {s['target']: s for s in scan['slots']}
        glb.require(len(rows) == len(scan['slots']) and TARGET in rows, 'unexpected boot slot identity')
        slot = rows.pop(TARGET)
        glb.require(slot['compatible'] and slot['independent_buffer_mentions'] and
                    slot['draw_table_found'] and not slot['skinned'] and slot['normal_decoded']
                    and slot['uv_decoded'], f'{label} slot rejected: {slot["blockers"]}')
        manifest(slot, pack, PACK)  # Cross-check TOC spans, embedded IDs and raw position prefix.
        return slot, rows

    before, neighbors = inspect(source, 'stock')
    glb.require((before['vertices'], before['triangles']) == STOCK, 'unexpected stock slot counts')
    shape = out/'three-hoops.glb'
    shape.write_bytes(glb.make_glb(hoops(before['vertex_bounds']), TARGET))
    expected = native_winding(glb.read_glb(shape))
    mapped = out/'native.glb'
    mapped.write_bytes(glb.make_glb(expected, TARGET))
    candidate = out/'candidate.rpk'
    run('mesh', 'import', source, mapped, '--isolate-buffers', '-o', candidate)
    after, others = inspect(candidate, 'marker')
    glb.require(others.keys() == neighbors.keys(), 'boot sibling set changed')
    for key in neighbors:
        for field in ('draw_probe_signature', 'vertex_bounds', 'index_first', 'index_count',
                      'vertex_first', 'vertex_last', 'relocation_buffers', 'index_buffer',
                      'mesh_record_offsets', 'draw_record_offsets'):
            glb.require(neighbors[key][field] == others[key][field], f'{key} changed {field}')
    glb.require(after['vertex_first'] == 0 and after['vertices'] == len(expected['positions'])
                and after['index_count'] == len(expected['indices'])
                and after['index_buffer'] == before['index_buffer']
                and after['mesh_record_offsets'] == before['mesh_record_offsets']
                and after['draw_record_offsets'] == before['draw_record_offsets']
                and not set(after['relocation_buffers']).intersection(before['relocation_buffers']),
                'unexpected stream or draw record changes')
    old, new = (row['source_file_spans'][2] for row in (before, after))
    with source.open('rb') as a, candidate.open('rb') as b:
        a.seek(old['offset']+28)
        b.seek(new['offset']+28)
        glb.require(28+2*after['index_first'] == old['size'] and
                    new['size'] == old['size']+2*after['index_count'] and
                    a.read(old['size']-28) == b.read(old['size']-28), 'index append was not isolated')
    exported = out/'readback.glb'
    run('mesh', 'export', candidate, TARGET, '-o', exported)
    check_roundtrip(expected, glb.read_glb(exported), after['position_half_float'])
    control, marker = (out/label/'mods'/PACK for label in ('control', 'marker'))
    for path in (control, marker):
        path.parent.mkdir(parents=True)
    shutil.copyfile(source, control)
    candidate.rename(marker)
    glb.require(digest(source) == digest(control) == original != digest(marker), 'pack hash check failed')
    report = dict(target=TARGET, control_sha256=original, marker_sha256=digest(marker),
                  geometry_sha256=digest(shape), donor_bounds=before['vertex_bounds'],
                  marker_bounds=after['vertex_bounds'], vertices=after['vertices'], triangles=after['triangles'],
                  sibling_slots_checked=len(others), runtime_verified=False)
    (out/'preparation.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dcmod', required=True, type=Path)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    options = parser.parse_args()
    try:
        print(json.dumps(prepare(options.dcmod, options.source, options.output), indent=2))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(f'vehicle-marker: {error}')
