# SPDX-License-Identifier: GPL-2.0-or-later
"""Shared Ferrari body staging and the verified Y-only regression baseline."""
import hashlib
import json
import math
import re
import shutil
import struct
import subprocess

import vehicle_star
from prepare_resource_trace import digest, manifest
from track_import import require
from vehicle_marker import PACK, TARGET as BOOT, check_loader

BODY = '0008a48ef19c8161_4_BODYShape'
LIFT = 0.5
# PositionKind in cmd_mesh.cpp, restricted to the known XYZ encodings.
FORMATS = {'0002ea626d3b6d17': (12, False), '00021bb5417fb6e5': (16, False),
           '000234fef1a20d63': (8, True), '0002874b47ba4c22': (12, True)}


def dc(cmd, env, *args):
    result = subprocess.run([str(cmd), *map(str, args)], capture_output=True, env=env,
                            encoding='utf-8', errors='replace')
    check_loader(result.returncode, cmd)
    require(result.returncode == 0, result.stderr or result.stdout or f'dcmod exited {result.returncode}')
    return result.stdout


def vehicle_files(dcmod, env, inputs):
    text = dc(dcmod, env, 'car', 'files', 'fe_458', '--update', inputs[3], '--base', inputs[4])
    paths = [s.strip().lower().replace('\\', '/') for s in text.splitlines()
             if s.startswith('  ') and s.strip().lower().endswith('.rpk')]
    require(PACK in paths, 'fe_458 asset list does not contain the expected Ferrari pack')
    return paths


def read_at(path, start, size):
    with path.open('rb') as stream:
        stream.seek(start)
        data = stream.read(size)
    require(len(data) == size, 'truncated body data')
    return data


def material_hints(source, slot, listing):
    """Mirror dcmod's nearest preceding material ID heuristic for each mesh record."""
    names = dict(re.findall(r'^([0-9a-fA-F]{16})  ([^\r\n]*)', listing, re.M))
    span = slot['source_file_spans'][0]
    data = read_at(source, span['offset'], span['size'])
    hints = []
    for rec in slot['mesh_record_offsets']:
        at, mid = max(((data.rfind(struct.pack('<Q', int(k,16)), 0, rec), k)
                       for k in names), default=(-1, None))
        hints.append(dict(record=rec, offset=at, id=mid if at >= 0 else None,
                          name=names[mid] if at >= 0 else None))
    return hints


def validate_body(source, slot, peers):
    """Independence here means disjoint rows. No buffer ID is being rebound."""
    require(slot['target'] == BODY and slot['mesh_resource'] == BODY[:16] and
            slot['vertices'] == 9348 and slot['triangles'] == 14152 and
            slot['index_count'] == 42456 and slot['draw_table_found'] and
            not slot['skinned'], 'unexpected Ferrari body identity or draw')
    require(slot['vertex_bounds'] and all(math.isfinite(c) and abs(c) < 5
            for xyz in slot['vertex_bounds'] for c in xyz), 'unexpected local body coordinates')
    manifest(slot, source, PACK)
    pos = slot['position_buffer']
    formats = [s for s in slot['vertex_streams'] if s['id'] == pos]
    stride, half = slot['position_stride'], slot['position_half_float']
    require(len(formats) == 1 and not formats[0]['format_problem'] and
            FORMATS.get(formats[0]['format_id']) == (stride, half),
            'unsupported or conflicting body position encoding')
    lo, hi = slot['vertex_first'], slot['vertex_last']
    vb, ib = slot['source_file_spans'][1:]
    total = slot['position_resource_vertices']
    require(0 <= lo <= hi < total and hi-lo+1 == 9348 and vb['size'] == 28+total*stride and
            struct.unpack('<HI', read_at(source, vb['offset']+22, 6)) == (stride, total),
            'bad body vertex range')
    require(len(peers) == len(slot['shared_buffer_slots']) and
            {p['target'] for p in peers} == set(slot['shared_buffer_slots']), 'incomplete sharing audit')
    for p in peers:
        if pos in p['relocation_buffers']:
            require(p['position_buffer'] == pos and (hi < p['vertex_first'] or lo > p['vertex_last']),
                    f'body position span shared with {p["target"]}')
    first, count = slot['index_first'], slot['index_count']
    # dcmod uses fixed uint16 indices. Only vertex streams use the +22 stride.
    length, = struct.unpack('<I', read_at(source, ib['offset']+24, 4))
    require(0 <= first and first+count <= length and ib['size'] == 28+2*length,
            'bad body index range')
    indices = struct.unpack(f'<{count}H', read_at(source, ib['offset']+28+2*first, count*2))
    require(min(indices) >= lo and max(indices) <= hi, 'index outside body span')
    return vb['offset'] + 28 + lo*stride


def lift_rows(source, start, slot):
    stride, half = slot['position_stride'], slot['position_half_float']
    rows = bytearray(read_at(source, start, 9348*stride))
    coord = struct.Struct('<e' if half else '<f')
    for at in range(0, len(rows), stride):
        y = at + coord.size
        value, = coord.unpack_from(rows, y)
        require(math.isfinite(value) and abs(value) < 5, 'unexpected local Y')
        coord.pack_into(rows, y, value+LIFT)
    return rows


def check_bytes(control, marker, edits):
    # Compute the whole expected file hash independently of the staged write.
    expected = hashlib.sha256()
    with control.open('rb') as f:
        for start, rows in sorted(edits):
            require(f.tell() <= start and start+len(rows) <= control.stat().st_size,
                    'overlapping or invalid body edits')
            while f.tell() < start:
                part = f.read(min(start-f.tell(), 1024*1024))
                require(part, 'short control pack')
                expected.update(part)
            expected.update(rows)
            f.seek(start+len(rows))
        for block in iter(lambda: f.read(1024*1024), b''):
            expected.update(block)
    require(expected.hexdigest() == digest(marker), 'unexpected changes outside planned body edit')


def prepare(dcmod, source, out, *, env, star=False):
    out.mkdir(parents=True, exist_ok=False)
    original = digest(source)
    materials = {}

    def inspect(pack, label):
        verify = dc(dcmod, env, 'rpk', 'verify', pack)
        require('1 packs checked, 0 failed; resources whose payload names another identifier: 0'
                in verify.splitlines(), f'{label} pack verification failed: {verify}')
        filters = ['--target', BOOT] if label == 'stock' else []
        if star and label == 'stock':
            filters.extend(['--target', '*_BOOT_LOD*'])
        report = dc(dcmod, env, 'mesh', 'scan', pack, '--target', BODY, *filters)
        (out/f'{label}-body.json').write_text(report, encoding='utf-8')
        rows = json.loads(report)['slots']
        targets = [r for r in rows if r['target'] == BODY]
        require(len(targets) == 1, 'missing or ambiguous main body')
        if label == 'stock':
            for row in rows:
                if row['target'] not in (BODY, BOOT):
                    continue
                listing = dc(dcmod, env, 'mesh', 'materials', pack, row['target'])
                materials[row['target']] = material_hints(pack, row, listing)
        return targets[0]

    before = inspect(source, 'stock')
    names = sorted(set(before['shared_buffer_slots']) |
                   (set(before['shared_index_buffer_slots']) if star else set()))
    require(len(names) <= 1024 and all(re.fullmatch(r'[0-9a-f]{16}_\d+_[^*?]{1,128}', n) for n in names),
            'unexpected body sharing list')
    peers = []
    for offset in range(0, len(names), 64):
        filters = [arg for name in names[offset:offset+64] for arg in ('--target', name)]
        peers.extend(json.loads(dc(dcmod, env, 'mesh', 'scan', source, *filters))['slots'])
    require(sorted(p['target'] for p in peers) == names, 'missing or duplicate sharing peers')
    audit = [{k:p[k] for k in ('target','position_buffer','vertex_first','vertex_last',
                              'relocation_buffers','index_buffer','index_first','index_count')} for p in peers]
    (out/'sharing.json').write_text(json.dumps(audit, indent=2), encoding='utf-8')
    start = validate_body(source, before, [p for p in peers if p['target'] in before['shared_buffer_slots']])

    def run(*args):
        return dc(dcmod, env, *args)

    if star:
        edits, mesh, geometry_only = vehicle_star.plan(source, out, before, peers, start, run)
    else:
        edits = [(start, lift_rows(source, start, before))]
    control, marker = (out/label/'mods'/PACK for label in ('control','marker'))
    for path in (control, marker):
        path.parent.mkdir(parents=True)
        shutil.copyfile(source, path)
    with marker.open('r+b') as f:
        for offset, data in edits:
            f.seek(offset)
            f.write(data)
    after = inspect(marker, 'marker')
    require(digest(source) == digest(control) == original != digest(marker), 'control hash changed')
    check_bytes(control, marker, edits)
    require(before['draw_probe_signature'] != after['draw_probe_signature'], 'unchanged position prefix')
    for field in ('target','mesh_record_offsets','draw_record_offsets','source_file_spans',
                  'vertex_first','vertex_last','index_first','index_count','relocation_buffers'):
        require(before[field] == after[field], f'unexpected {field} change')
    if star:
        for field in ('blockers', 'position_stride', 'position_half_float',
                      'shared_buffer_slots', 'shared_index_buffer_slots'):
            require(before[field] == after[field], f'body {field} changed')
        vehicle_star.verify(out, marker, after, mesh, run, geometry_only)
    else:
        for a,b in zip(before['vertex_bounds'], after['vertex_bounds']):
            require(a[0] == b[0] and a[2] == b[2] and abs(b[1]-a[1]-LIFT) < .003,
                    'unexpected body bounds after lift')
    for label, path, slot in (('control', control, before), ('marker', marker, after)):
        (out/label/'trace.txt').write_bytes(manifest(slot, path, PACK).encode('ascii'))
    report = dict(target=BODY, position_buffer=before['position_buffer'],
                  nearest_material_hints=materials,
                  control_sha256=original, marker_sha256=digest(marker), stock_bounds=before['vertex_bounds'],
                  peers_checked=len(peers),
                  body_lod_neighbors=sorted({s.split('_',1)[0] for s in before['shared_index_buffer_slots']
                                             if '_BODY_LOD' in s}), runtime_verified=False)
    if star:
        stock = json.loads((out/'stock-body.json').read_text(encoding='utf-8'))
        report.update(experiment='body-star', geometry_sha256=digest(out/'star.glb'),
                      write_mode='xyz-indices' if geometry_only else 'xyz-normals-uv-indices',
                      attributes_preserved=geometry_only,
                      readback_fields=['positions','indices'] if geometry_only else
                                      ['positions','indices','normals','uvs'],
                      readback_verified=True, marker_bounds=after['vertex_bounds'],
                      named_boot_lod_slots=[r['target'] for r in stock['slots'] if '_BOOT_LOD' in r['target']],
                      edit_spans=[[start, len(data)] for start,data in edits],
                      vertices=after['vertices'], triangles=after['triangles'])
    else:
        report.update(lift_metres=LIFT, lifted_bounds=after['vertex_bounds'])
    (out/'preparation.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    return report
