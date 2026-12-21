# SPDX-License-Identifier: GPL-2.0-or-later
"""Original star and two rings for the exact, verified Ferrari body draw."""
import json
import math
import mmap
import struct

import track_import as glb
from track_import import require
from vehicle_marker import check_roundtrip, native_winding

SHARED = 'buffer_mentions_missing_or_shared_with_previous_slot'
INCONSISTENT = 'inconsistent_stream_bindings_across_records'


def audit_geometry_only(slot, peers):
    """Restrict the two-span plan to the reported full-detail Ferrari layout."""
    pos, ib = slot['position_buffer'], slot['index_buffer']
    lo, hi = slot['vertex_first'], slot['vertex_last']
    first, count = slot['index_first'], slot['index_count']
    streams = [v for v in slot['vertex_streams'] if v['vertices'] == 37433]
    xyz = [v for v in streams if v['id'] == pos]
    require(set(slot['blockers']) == {SHARED, INCONSISTENT} and
            slot['target'] == '0008a48ef19c8161_4_BODYShape' and
            not slot['independent_buffer_mentions'] and not slot['skinned'] and
            (pos, ib) == ('000358697e5a4690', '0004ba5ff2875f1a') and
            (lo, hi, first, count) == (706, 10053, 9282, 42456) and
            slot['mesh_record_offsets'] == [190, 725, 1272, 2065] and
            slot['draw_record_offsets'] == [2957] and slot['draw_table_found'] and
            slot['position_resource_vertices'] == 37433 and slot['position_stride'] == 12 and
            not slot['position_half_float'] and len(xyz) == 1 and
            xyz[0]['format_id'] == '0002ea626d3b6d17' and xyz[0]['stride'] == 12 and
            xyz[0]['decoder_stride_matches'] and not xyz[0]['format_problem'] and
            [(f['kind'], f['type'], f['index']) for f in xyz[0]['fields']] == [(1, 9, 0)] and
            slot['attribute_buffer'] == '0003bb8ab8d7f798' and
            sorted((v['id'], v['stride']) for v in streams) == sorted([(pos,12),(slot['attribute_buffer'],44)]),
            f'unsafe body binding: {slot["blockers"]}')

    # Check peers by actual buffer identity, including the index-only peers.
    positions = {p['target'] for p in peers if p['position_buffer'] == pos}
    indices = {p['target'] for p in peers if p['index_buffer'] == ib}
    require(positions and indices and len(positions | indices) == len(peers) and
            positions == set(slot['shared_buffer_slots']) and
            indices == set(slot['shared_index_buffer_slots']), 'incomplete geometry sharing audit')
    capacity = (slot['source_file_spans'][2]['size']-28)//2
    for p in peers:
        if p['position_buffer'] == pos or pos in p['relocation_buffers']:
            a, b = p['vertex_first'], p['vertex_last']
            require(p['position_buffer'] == pos and 0 <= a <= b < 37433 and
                    (b < lo or hi < a), f'unsafe position peer {p["target"]}')
        if p['index_buffer'] == ib:
            a, n = p['index_first'], p['index_count']
            require(0 <= a < a+n <= capacity and n % 3 == 0 and
                    (a+n <= first or first+count <= a), f'unsafe index peer {p["target"]}')


def check_records(source, out, slot, peers):
    """Confirm the grouped ranges and log the individual mention windows."""
    span = slot['source_file_spans'][0]
    require(span['size'] == 3309, 'unexpected BODYShape resource size')
    with source.open('rb') as f:
        f.seek(span['offset'])
        data = f.read(span['size'])
    require(len(data) == span['size'], 'short BODYShape resource')
    offsets = [r for p in [slot, *peers] if p['mesh_resource'] == slot['mesh_resource']
               for r in p['mesh_record_offsets']]
    records = []
    for at in slot['mesh_record_offsets']:
        require(struct.unpack_from('<BBIIII', data, at) == (2,3,706,10053,9282,42456),
                f'body range record mismatch at {at}')
        begin = max((r+18 for r in offsets if r < at), default=0)
        mentions = {}
        for key in ('position_buffer', 'index_buffer', 'attribute_buffer'):
            offset = data.rfind(struct.pack('<Q', int(slot[key],16)), 0, at)
            mentions[key] = dict(last_offset=offset, explicit_in_block=offset >= begin)
        records.append(dict(record=at, begin=begin, mentions=mentions))
    require(struct.unpack_from('<5I', data, 2957) == (3,706,0,9282,42456),
            'body draw table mismatch')
    (out/'binding-records.json').write_text(json.dumps(records, indent=2)+'\n', encoding='utf-8')
    require({r['mentions']['attribute_buffer']['explicit_in_block'] for r in records} == {True,False},
            'attribute mentions do not explain reported inconsistency')


def sculpture():
    """Tube surfaces in vehicle-local XY. U and V patches duplicate seam rows."""
    mesh = dict(positions=[], normals=[], uvs=[], indices=[])

    def tube(cx, cy, radius, wave, nu, nv, patches_u, patches_v):
        # Radius oscillates five times on the centre tube. Differentiate the
        # radial surface to keep normals smooth even at the star's valleys.
        for su in range(patches_u):
            i0, i1 = su*nu//patches_u, (su+1)*nu//patches_u
            for sv in range(patches_v):
                j0, j1 = sv*nv//patches_v, (sv+1)*nv//patches_v
                pitch = j1-j0+1
                for i in range(i0, i1+1):
                    a = math.pi/2 + math.tau*(i % nu)/nu
                    x, y = math.cos(a), math.sin(a)
                    center = radius + wave*math.sin(5*a)
                    slope = 5*wave*math.cos(5*a)
                    for j in range(j0, j1+1):
                        b = math.tau*(j % nv)/nv
                        c, s = math.cos(b), math.sin(b)
                        r = center + .056*c
                        normal = (c*(r*x+slope*y), c*(r*y-slope*x), r*s)
                        length = math.hypot(*normal)
                        k = len(mesh['positions'])
                        mesh['positions'].append([cx+r*x, cy+r*y, -1.42+.056*s])
                        mesh['normals'].append([v/length for v in normal])
                        mesh['uvs'].append([i/nu, j/nv])
                        if i < i1 and j < j1:
                            mesh['indices'].extend((k,k+pitch,k+pitch+1, k,k+pitch+1,k+1))

    # (125+25)*(20+2) + 2*(104+8)*(22+5) vertices.
    # 2*(125*20 + 2*104*22) triangles. No discarded or degenerate filler.
    tube(0, 1.21, .244, .070, 125, 20, 25, 2)
    for side in (-1, 1):
        tube(side*.625, 1.15, .19, 0, 104, 22, 8, 5)
    return mesh


def attribute_start(source, slot, run):
    """Cross-check the missing attribute span with dcmod's parsed TOC."""
    attr = slot['attribute_buffer']
    require(attr == slot['normal_buffer'] == slot['uv_buffer'] and slot['normal_decoded']
            and slot['uv_decoded'] and attr != slot['position_buffer']
            and set(slot['relocation_buffers']) == {attr, slot['position_buffer']},
            'expected one separate normal/UV stream')
    streams = [v for v in slot['vertex_streams'] if v['id'] == attr]
    require(len(streams) == 1 and not streams[0]['format_problem'], 'invalid attribute descriptor')
    row = streams[0]
    stride, count = row['stride'], row['vertices']
    normal, uv = row['normal_offset'], row['uv_offset']
    limit = row.get('opaque_suffix_offset', stride)
    require(count == slot['position_resource_vertices'] and 0 < limit <= stride <= 4096 and
            0 <= normal <= limit-4 and 0 <= uv <= limit-8 and
            (normal+4 <= uv or uv+8 <= normal), 'unsafe attribute fields')
    header = b'EVOSLITL'+struct.pack('<Q', int(attr,16))
    with source.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
        at = data.find(header)
        require(at >= 0 and data.find(header, at+1) < 0, 'missing or ambiguous attribute header')
        span = json.loads(run('rpk','locate',source,at))['resource']
        require(span and span['type'] == 'vertex_buffer' and span['id'] == attr and
                span['offset'] == at and span['payload_id_matches_toc'] and
                span['size'] == 28+stride*count and struct.unpack_from('<HI', data, at+22) == (stride,count),
                'attribute span disagrees with TOC')
    return at+28+stride*slot['vertex_first'], stride, normal, uv


def plan(source, out, slot, peers, start, run):
    lo, hi = slot['vertex_first'], slot['vertex_last']
    first, count = slot['index_first'], slot['index_count']
    # No ID is redirected. The independent-mention gate applies only to
    # relocation. Every write below requires its own exclusive range.
    geometry_only = INCONSISTENT in slot['blockers']
    if geometry_only:
        audit_geometry_only(slot, peers)
        require(start == slot['source_file_spans'][1]['offset'] + 28 + lo*12,
                'unexpected body position offset')
        check_records(source, out, slot, peers)
    else:
        require(hi <= 65535 and set(slot['blockers']) <= {SHARED},
                f'unsafe body binding: {slot["blockers"]}')
        for p in peers:
            if slot['attribute_buffer'] in p['relocation_buffers']:
                require(hi < p['vertex_first'] or lo > p['vertex_last'],
                        f'attribute span shared with {p["target"]}')
            if p['index_buffer'] == slot['index_buffer']:
                require(first+count <= p['index_first'] or p['index_first']+p['index_count'] <= first,
                        f'index span shared with {p["target"]}')
    path = out/'star.glb'
    path.write_bytes(glb.make_glb(sculpture(), slot['target']))
    mesh = native_winding(glb.read_glb(path))
    require(len(mesh['positions']) == slot['vertices'] and len(mesh['indices']) == count and
            set(mesh['indices']) == set(range(slot['vertices'])), 'geometry does not fill the original draw')

    def rows(at, size):
        with source.open('rb') as f:
            f.seek(at)
            data = bytearray(f.read(size))
        require(len(data) == size, 'short stream')
        return data

    step = slot['position_stride']
    positions = rows(start, step*slot['vertices'])
    edits = [(start, positions)]
    xyz = struct.Struct('<3e' if slot['position_half_float'] else '<3f')
    for i, point in enumerate(mesh['positions']):
        xyz.pack_into(positions, i*step, *point)
    if not geometry_only:
        attr, stride, no, uv = attribute_start(source, slot, run)
        attributes = rows(attr, stride*slot['vertices'])
        # Preserve the upper two bits and every field past the known prefix.
        for i, normal in enumerate(mesh['normals']):
            packed, = struct.unpack_from('<I', attributes, i*stride+no)
            enc = sum((round(v*511) & 1023) << (10*j) for j,v in enumerate(normal))
            struct.pack_into('<I', attributes, i*stride+no, (packed & 0xc0000000) | enc)
            u,v = mesh['uvs'][i]
            struct.pack_into('<ff', attributes, i*stride+uv, u, 1-v)
        edits.append((attr, attributes))
    indices = struct.pack(f'<{count}H', *(lo+i for i in mesh['indices']))
    ib = slot['source_file_spans'][2]['offset'] + 28 + first*2
    edits.append((ib, indices))
    return edits, mesh, geometry_only


def verify(out, marker, slot, mesh, run, geometry_only):
    path = out/'readback.glb'
    run('mesh','export',marker,slot['target'],'-o',path)
    if not geometry_only:
        check_roundtrip(mesh, glb.read_glb(path), slot['position_half_float'])
        return
    # Decode from the rescanned native ranges independently of the edit buffers.
    # The GLB exporter includes heuristic stock attributes on this layout.
    vb, ib = slot['source_file_spans'][1:]
    with marker.open('rb') as f:
        f.seek(vb['offset']+28+slot['vertex_first']*12)
        positions = f.read(slot['vertices']*12)
        f.seek(ib['offset']+28+slot['index_first']*2)
        indices = f.read(slot['index_count']*2)
    require([list(p) for p in struct.iter_unpack('<3f', positions)] == mesh['positions'],
            'native XYZ readback mismatch')
    require([i-slot['vertex_first'] for i, in struct.iter_unpack('<H', indices)] == mesh['indices'],
            'native topology readback mismatch')
