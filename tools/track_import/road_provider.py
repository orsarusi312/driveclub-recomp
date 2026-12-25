# SPDX-License-Identifier: GPL-2.0-or-later
"""Identify the Forward update's ground draws using the recorded AI controls."""
import hashlib
import json
import math
import struct
import zipfile

import crest_ai
import crest_lift
import road_resources
import world_star as world
from prepare_resource_trace import digest
from track_import import require

PATCH_PACK = 'worlds/canada_road_circuit_02_n_patch.rpk'
PATCH_SOLIDS = '0018c34dbeb345be'


# Stock counterparts to the failed raised windows in evidence d3d021fd.
FAILED = (
    (4095,'9e61dc0749112cbaa1835aa6d452bde594e74eb01d7dcbf1b984c40d13677414'),
    (342,'e796653119035d5270ca2c206e79effefa1f69cf35abe643333de09b33f8809f'),
    (72,'f38a492b032d05a9eac67243991bd074b98a0bc25eca247d1142669d5e001be5'),
    (516,'1fc2c6d65897d71006b1ec95b907bba3bffb38f0f263d1e1557f2971267c285b'))


def failed_window(draw,offset,sha,delta):
    points,faces = draw
    j = offset//3
    require(offset==3*j and j+8<=len(faces),'invalid previous offset')
    xyz = b''.join(world.XYZ.pack(*points[v]) for v in faces[j])
    indices = b''.join(world.TRI.pack(*face) for face in faces[j:j+8])
    stock = f'v1:16:12:3:{len(faces)*3}:{offset}:{xyz.hex()}:{indices.hex()}'
    require(hashlib.sha256(stock.encode()).hexdigest()==sha,'failed-window stock reference changed')
    return dict(index_offset=offset,stock=stock,count=3*len(faces),delta=delta)


def controls(path):
    require(digest(path)==crest_ai.CONTROL_SHA,'stock draw evidence changed')
    with zipfile.ZipFile(path) as z:
        specs = json.loads(z.read('road-signatures.json'))
        matches = json.loads(z.read('stock-draws.json'))['matched_draws']
    for i,t in enumerate(crest_lift.TARGETS):
        d, = [m['record'] for m in matches if m['target']==t]
        s = specs[i]
        require(s['target']==t and int(d['count'])==s['count'] and int(d['slot'])==i
                and int(d['offset'])==s['index_offset'] and d['matched']=='1' and d['base']=='0',
                'unexpected control draw')
        s['delta'] = int(d['delta'])
        s['failed'] = FAILED[i]
    return specs


def window(draw,spec):
    points,faces = draw
    j = spec['index_offset']//3
    require(3*len(faces)==spec['count'] and spec['index_offset']==3*j and j+8<=len(faces),
            'anchor window out of range')
    actual = [v for f in faces[j:j+8] for v in f]
    xyz,indices = spec['stock'].split(':')[-2:]
    ref = struct.unpack('<24H',bytes.fromhex(indices))
    deltas = [v-i for v,i in zip(actual,ref)]
    mismatch = next((i for i,x in enumerate(deltas) if x!=deltas[0]),None)
    positions = b''.join(world.XYZ.pack(*points[v]) for v in actual[:3])
    return dict(delta=deltas[0],first_mismatch=mismatch,xyz=positions==bytes.fromhex(xyz),
                recorded_delta=spec['delta'],exact_recorded_indices=mismatch is None and deltas[0]==spec['delta'])


def select(pack,report,inventory,controls,main_draws,audit):
    """All four anchors must independently select unique draws in the same patch scene."""
    rows = report['slots']
    require(report['reported_slots']==report['scanned_slots']==len(rows)==len({r['target'] for r in rows}),
            'incomplete update sharing report')
    graph = {r['id']:r for r in inventory}
    root = graph[road_resources.PATCH]
    require(root['type']=='world' and road_resources.PATCH_HK in root['deps'],
            'unexpected update root')
    scenes = {r['id'] for r in inventory if r['type']=='scene_object' and PATCH_SOLIDS in r['deps']}
    audit.update(scene_candidates=sorted(scenes),candidates=[],selected=False)
    bindings,draws = {},{}
    for spec in controls:
        key = spec['target']
        main = window(main_draws[key],spec)
        require(main['xyz'] and main['delta']==0 and main['first_mismatch'] is None,
                'main stock anchor changed')
        previous = failed_window(main_draws[key],*spec['failed'],spec['delta']) if 'failed' in spec else None
        found = []
        for r in rows:
            if r['index_count']!=spec['count'] or r['position_stride']!=16 or r['position_half_float']:
                continue
            row = dict(role=key,target=r['target'],vb=r['position_buffer'],ib=r['index_buffer'],
                       owners=[x['id'] for x in r['local_resource_consumers']])
            audit['candidates'].append(row)
            try:
                draw = world.decode(pack,r)
                check = window(draw,spec)
                row.update(check)
                if previous:
                    row['previous_window'] = window(draw,previous)
                    row['previous_window']['offset'] = previous['index_offset']
                if check['xyz'] and check['exact_recorded_indices']:
                    found.append((r,draw))
            except ValueError as exc:
                row['rejected'] = str(exc)
        if len(found)==1:
            bindings[key],draws[key] = found[0]
    audit['unique_anchors'] = len(bindings)
    if len(bindings)!=4:
        return None
    scene, = scenes
    for r in bindings.values():
        require(r['target'][:16]==r['mesh_resource'] and not r['skinned'] and not r['blockers']
                and r['draw_table_found'] and r['position_buffer']!=crest_lift.VB
                and [x['id'] for x in r['local_resource_consumers']]==[scene]
                and r['mesh_resource'] in graph[scene]['deps'],'unexpected update mesh ownership')
        crest_lift.layout(r,rows,r['position_buffer'],r['position_resource_vertices'])
    require(len({r['position_buffer'] for r in bindings.values()})==1,'split update position buffers')
    roles = {k:r['target'] for k,r in bindings.items()}
    audit.update(selected=True,roles=roles,scene=scene,scene_direct_root_dependency=scene in root['deps'])
    return roles,draws


def paired_report(lines,specs):
    """Counts are per lane snapshots. No inference of unreported final attempts."""
    snapshots = {}
    samples = []
    for line in lines:
        if not line.startswith(('RoadPair: lane=','RoadCounts: lane=')):
            continue
        row = dict(item.split('=',1) for item in line.split()[1:])
        slot = int(row['slot'])
        require(0<=slot<len(specs) and 0<=int(row['lane'])<8,'invalid comparison lane or slot')
        spec = specs[slot]
        if line.startswith('RoadCounts:'):
            snapshots[(row['lane'],slot)] = {k:int(v) for k,v in row.items()}
            continue
        detail = dict(record=row,target=spec['target'])
        if row['sampled']=='1':
            xyz = struct.unpack('<9f',struct.pack('<9I',*(int(v,16) for v in row['xyz_bits'].split(','))))
            if row['xz_mask']=='7' and all(math.isfinite(v) for v in xyz):
                before = struct.unpack('<9f',bytes.fromhex(spec['stock'].split(':')[-2]))
                detail['y_minus_stock_m'] = [xyz[j]-before[j] for j in (1,4,7)]
        samples.append(detail)
    return dict(snapshots=list(snapshots.values()),samples=samples,
                configured='RoadPair: enabled same-draw comparison' in lines,visible_pixels_verified=False)
