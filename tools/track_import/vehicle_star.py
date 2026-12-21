# SPDX-License-Identifier: GPL-2.0-or-later
"""Original star and two rings for the exact, verified Ferrari body draw."""
import json
import math
import mmap
import struct

import track_import as glb
from track_import import require
from vehicle_marker import check_roundtrip, native_winding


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
    require(hi <= 65535 and set(slot['blockers']) <=
            {'buffer_mentions_missing_or_shared_with_previous_slot'},
            f'unsafe body binding: {slot["blockers"]}')
    for p in peers:
        if slot['attribute_buffer'] in p['relocation_buffers']:
            require(hi < p['vertex_first'] or lo > p['vertex_last'],
                    f'attribute span shared with {p["target"]}')
        if p['index_buffer'] == slot['index_buffer']:
            require(first+count <= p['index_first'] or p['index_first']+p['index_count'] <= first,
                    f'index span shared with {p["target"]}')
    attr, stride, no, uv = attribute_start(source, slot, run)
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
    attributes = rows(attr, stride*slot['vertices'])
    xyz = struct.Struct('<3e' if slot['position_half_float'] else '<3f')
    for i, point in enumerate(mesh['positions']):
        xyz.pack_into(positions, i*step, *point)
        # Preserve the upper two bits and every field past the known prefix.
        packed, = struct.unpack_from('<I', attributes, i*stride+no)
        enc = sum((round(v*511) & 1023) << (10*j) for j,v in enumerate(mesh['normals'][i]))
        struct.pack_into('<I', attributes, i*stride+no, (packed & 0xc0000000) | enc)
        u,v = mesh['uvs'][i]
        struct.pack_into('<ff', attributes, i*stride+uv, u, 1-v)
    indices = struct.pack(f'<{count}H', *(lo+i for i in mesh['indices']))
    ib = slot['source_file_spans'][2]['offset'] + 28 + first*2
    return [(start, positions), (attr, attributes), (ib, indices)], mesh


def verify(out, marker, slot, mesh, run):
    path = out/'readback.glb'
    run('mesh','export',marker,slot['target'],'-o',path)
    check_roundtrip(mesh, glb.read_glb(path), slot['position_half_float'])
