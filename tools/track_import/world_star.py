# SPDX-License-Identifier: GPL-2.0-or-later
"""One fixed-size visual edit near the measured Fraser Valley approach."""
from collections import Counter
import heapq
import json
import math
import re
import shutil
import struct

from prepare_resource_trace import digest, manifest
from track_import import require, Invalid
from vehicle_body_lift import FORMATS, check_bytes, read_at
from vehicle_star import SHARED, INCONSISTENT

PACK = 'worlds/canada_road_circuit_02_n.rpk'
XYZ = struct.Struct('<3f')
TRI = struct.Struct('<3H')
# Keep every attribute byte. Never redirect a reference or interpret an opaque suffix.
ALLOWED = {SHARED, INCONSISTENT, 'no_decoded_uv_for_flat_loop',
           'no_normal_semantic_in_selected_descriptor', 'no_attribute_stream_with_matching_vertex_count'}
EXCLUDE = re.compile(r'road|asphalt|traffic|crowd|spectator|vehicle|collision|shadow|occlu|proxy|'
                     r'water|sky|decal|particle|trigger|invisible|glass|billboard|impost[oe]r', re.I)
LANDMARK = re.compile(r'barn|building|house|shed|fence|rail|pole|tower|barrier|sign|rock|wall|tree', re.I)


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def star(center, across):
    """One hollow 5-point silhouette. Opposite winding for both approach directions."""
    vertices, faces = [], []
    for i in range(10):
        a = math.pi*i/5
        for scale in (1., .54):
            r = (2.35 if i%2 == 0 else 1.16)*scale
            x = math.sin(a)*r
            vertices.append((center[0]+across[0]*x, center[1]+math.cos(a)*r, center[2]+across[1]*x))
        p, q = 2*i, (2*i+2)%20
        for tri in ((p,q,q+1), (p,q+1,p+1)):
            faces.extend([tri, tri[::-1]])
    return vertices, faces


def diamonds(center, across):
    """Two separated solid diamonds, 8 XYZ rows and 8 two-sided triangle slots."""
    vertices, faces = [], []
    for height in (-1.25,1.25):
        base = len(vertices)
        for dx,dy in ((0,1.05),(1.25,0),(0,-1.05),(-1.25,0)):
            vertices.append((center[0]+dx*across[0],center[1]+height+dy,center[2]+dx*across[1]))
        for t in ((base,base+1,base+2),(base,base+2,base+3)):
            faces.extend([t,t[::-1]])
    return vertices,faces


def hollow(center, across):
    """A ring with a diamond silhouette for draws with shared triangle corners."""
    vertices,faces = [],[]
    for i,(x,y) in enumerate(((0,1),(1,0),(0,-1),(-1,0))):
        for radius in (2.35,1.12):
            vertices.append((center[0]+x*radius*across[0],center[1]+y*radius,
                             center[2]+x*radius*across[1]))
        a,b = i*2,(i*2+2)%8
        for t in ((a,b,b+1),(a,b+1,a+1)):
            faces.extend([t,t[::-1]])
    return vertices,faces


SHAPES = {'star':(20,40,star), 'diamonds':(8,8,diamonds), 'hollow':(8,16,hollow)}


def eligible(row, shape='star'):
    if EXCLUDE.search(row['target'].split('_',2)[-1]) or row['road_name_hint']:
        return 'excluded purpose'
    if (row['skinned'] or not row['draw_table_found'] or not row['mesh_record_offsets']
            or set(row['blockers'])-ALLOWED):
        return 'unresolved binding or draw'
    nv,nt,_ = SHAPES[shape]
    if not (nv <= row['vertices'] <= 65536 and nt <= row['triangles'] <= 131072):
        return 'draw size'
    streams = [s for s in row['vertex_streams'] if s['id'] == row['position_buffer']]
    if len(streams) != 1 or row['position_half_float']:
        return 'not unique float XYZ'
    s = streams[0]
    if (s['format_problem'] or FORMATS.get(s['format_id']) != (row['position_stride'],False)
            or not s['fields'] or s['fields'][0]['kind'] != 1 or s['fields'][0]['type'] != 9
            or s['vertices'] != row['position_resource_vertices'] or s['stride'] != row['position_stride']):
        return 'unsupported position format'
    return None


def decode(pack, row):
    """Revalidate native headers, ranges and every draw duplicate on the actual file."""
    manifest(row, pack, PACK)
    mesh, vb, ib = row['source_file_spans']
    lo, hi, first, count = (row[k] for k in ('vertex_first','vertex_last','index_first','index_count'))
    stride, total = row['position_stride'], row['position_resource_vertices']
    require(0 <= lo <= hi < total and hi <= 65535 and hi-lo+1 == row['vertices']
            and vb['size'] == 28+stride*total and
            struct.unpack('<HI', read_at(pack,vb['offset']+22,6)) == (stride,total), 'bad XYZ span')
    length, = struct.unpack('<I',read_at(pack,ib['offset']+24,4))
    require(0 <= first and first+count <= length and count == row['triangles']*3
            and ib['size'] == 28+2*length, 'bad index span')
    for offsets, expected in ((row['mesh_record_offsets'],struct.pack('<BB4I',2,3,lo,hi,first,count)),
                              (row['draw_record_offsets'],struct.pack('<5I',3,lo,0,first,count))):
        require(0 < len(offsets) <= 128 and all(0 <= at <= mesh['size']-len(expected)
                and read_at(pack,mesh['offset']+at,len(expected)) == expected for at in offsets),
                'unconfirmed native draw range')
    raw = read_at(pack, vb['offset']+28+lo*stride, row['vertices']*stride)
    points = {lo+i: XYZ.unpack_from(raw,i*stride) for i in range(row['vertices'])}
    require(all(math.isfinite(v) and abs(v) < 100000 for p in points.values() for v in p), 'unsafe XYZ')
    faces = list(TRI.iter_unpack(read_at(pack, ib['offset']+28+first*2, count*2)))
    require(all(lo <= v <= hi for f in faces for v in f), 'index outside native range')
    return points, faces


def approaches(samples):
    # Reject stationary menus, resets and disconnected paths. Derive direction
    # from travel, not from a presumed sign on the car's heading angle.
    require(len(samples) >= 6, 'insufficient valid wheel positions')
    route = [samples[0]]
    distance = 0.
    for sample in samples[1:]:
        a,b = route[-1],sample
        step = math.dist(a['center'], b['center'])
        require(a['epoch'] == b['epoch'] and 0 < b['us']-a['us'] <= 1500000 and step <= 55,
                'discontinuous control approach')
        distance += step
        route.append(b)
        if distance >= 290:
            break
    require(distance >= 110, 'control must travel at least 110 m')
    distance = 0.
    for a,b,c in zip(route,route[1:],route[2:]):
        x,y,z = b['center']
        distance += math.dist(a['center'],b['center'])
        dx,dz = c['center'][0]-a['center'][0],c['center'][2]-a['center'][2]
        size = math.hypot(dx,dz)
        if not 65 <= distance <= 230 or size < 6 or math.dist(b['center'],route[-1]['center']) < 30:
            continue
        across = (dz/size,-dx/size)
        for side in (-1,1):
            yield dict(sample=b['sample'], distance_m=distance, across=across, side=side,
                       center=(x+side*8*across[0],y+3.5,z+side*8*across[1]))


def patch(points, faces, aim, audit=None):
    """Free exactly 20 rows without moving any vertex of a retained triangle."""
    center = aim['center']
    dist = {i:math.dist(p,center) for i,p in points.items()}
    ax,az = aim['across']
    side = aim['side']
    # Keep the cut on the shoulder. A long terrain triangle spanning the
    # measured driving line cannot qualify just because one corner is near.
    usable = {i for i,(x,y,z) in points.items() if dist[i] <= 9 and
              4 <= 8+side*((x-center[0])*ax+(z-center[2])*az) <= 16}
    near = [j for j,f in enumerate(faces) if all(i in usable for i in f)]
    if audit is not None:
        audit.update(near_vertices=len(usable),near_triangles=len(near),nearest_xyz_m=min(dist.values()),
                     reason='fewer than 40 shoulder triangles')
    if len(near) < 40:
        return None
    nearest = heapq.nsmallest(40,near,key=lambda j:max(dist[i] for i in faces[j]))
    selected = {i for j in nearest for i in faces[j]}
    gap = min(dist[i] for i in selected)
    height = max(points[i][1] for i in selected)-min(points[i][1] for i in selected)
    if audit is not None:
        audit.update(gap_m=gap,height_m=height,reason='too far' if gap>4.5 else 'insufficient height')
    if gap > 4.5 or height < .65:
        return None
    free = selected.copy()
    group = set(nearest)
    for j,f in enumerate(faces):
        if j not in group:
            free.difference_update(f)
    if audit is not None:
        audit.update(free_rows=len(free),reason='fewer than 20 free rows' if len(free)<20 else 'plan')
    if len(free) < 20:
        return None
    rows = sorted(sorted(free, key=lambda i:(dist[i],i))[:20])
    # Prefer a compact vertical face cluster close to the intended marker.
    score = sum(dist[i] for i in rows)/20 + abs(aim['distance_m']-140)/65
    return score, rows, sorted(nearest)


def exclusive(row, peers, vertices, faces, shape='star'):
    nv,nt,_ = SHAPES[shape]
    require(len(set(vertices)) == len(vertices) == nv and len(set(faces)) == len(faces) == nt
            and all(row['vertex_first'] <= v <= row['vertex_last'] for v in vertices)
            and all(0 <= f < row['triangles'] for f in faces), 'invalid patch ranges')
    vb, ib = row['position_buffer'], row['index_buffer']
    for p in peers:
        if p['target'] == row['target']:
            continue
        if p['position_buffer'] == vb or vb in p['relocation_buffers']:
            require(p['position_buffer'] == vb and
                    all(not p['vertex_first'] <= v <= p['vertex_last'] for v in vertices),
                    'shared XYZ rows')
        if p['index_buffer'] == ib:
            a, b = p['index_first'], p['index_first']+p['index_count']
            require(all(row['index_first']+3*f+3 <= a or b <= row['index_first']+3*f for f in faces),
                    'shared index rows')


def choose(pack, rows, samples, report):
    aims = list(approaches(samples))
    require(aims, 'no moving approach with enough follow-through')
    rejected = Counter()
    ranked = []
    for row in rows:
        reason = eligible(row)
        if reason:
            rejected[reason] += 1
            continue
        low,high = row['vertex_bounds']
        def gap(aim):
            return math.hypot(*(max(l-v,v-h,0.) for v,l,h in zip(aim['center'],low,high)))
        nearby = sorted((g,i) for i,a in enumerate(aims) if (g:=gap(a)) <= 4.5)
        if not nearby:
            rejected['outside measured corridor'] += 1
            continue
        name = row['target']
        bias = (1 if re.search(r'LOD[1-9]',name,re.I) else 0) - (1 if LANDMARK.search(name) else 0)
        ranked.append((nearby[0][0]+bias,name,row,nearby,bias))
    best = None
    shortlist = []
    # Bound the actual vertex inspection to the closest eligible slots.
    for _,name,row,nearby,bias in sorted(ranked)[:48]:
        points,faces = decode(pack,row)
        choices = []
        for gap,i in sorted(nearby,key=lambda t:t[0]+abs(aims[t[1]]['distance_m']-140)/80)[:8]:
            result = patch(points,faces,aims[i])
            if not result:
                continue
            score, vertices, changed = result
            try:
                exclusive(row,rows,vertices,changed)
            except Invalid as error:
                rejected[str(error)] += 1
                continue
            choices.append((score+gap+bias,i,vertices,changed))
        shortlist.append(dict(target=name,bounds=row['vertex_bounds'],plans=len(choices),
                              nearest_box_m=nearby[0][0],position_buffer=row['position_buffer']))
        if choices:
            score,i,vertices,changed = min(choices)
            if best is None or score < best[0]:
                best = score,row,aims[i],vertices,changed
    write_json(report,dict(eligible_nearby=len(ranked),tested=shortlist,rejections=rejected,
                           approach_samples=len(aims)//2,world_transform_verified=False))
    require(best, 'no exclusive compact roadside patch in measured coordinates; inspect selection.json')
    return best[1:]


def stage(stock, marker, row, aim, vertices, changed, peers):
    shape = aim.get('shape','star')
    require(shape in SHAPES and eligible(row,shape) is None,'unsupported scenery draw')
    required = set(row['shared_buffer_slots']) | set(row['shared_index_buffer_slots'])
    require(required <= {p['target'] for p in peers},'missing sharing peers')
    exclusive(row,peers,vertices,changed,shape)
    points, faces = decode(stock,row)
    require(not any(set(f).intersection(vertices) for j,f in enumerate(faces) if j not in changed),
            'a retained triangle uses a moved vertex')
    authored, triangles = SHAPES[shape][2](aim['center'],aim['across'])
    _,vb,ib = row['source_file_spans']
    edits = []
    for i,p in zip(vertices,authored):
        points[i] = XYZ.unpack(XYZ.pack(*p))
        edits.append((vb['offset']+28+i*row['position_stride'],XYZ.pack(*p)))
    for j,tri in zip(changed,triangles):
        faces[j] = tuple(vertices[k] for k in tri)
        edits.append((ib['offset']+28+2*row['index_first']+6*j,TRI.pack(*faces[j])))
    write_edits(stock,marker,edits)
    return points,faces


def write_edits(stock, marker, edits):
    require(not marker.exists(), 'marker already exists')
    marker.parent.mkdir(parents=True,exist_ok=True)
    with stock.open('rb') as src, marker.open('xb') as dst:
        shutil.copyfileobj(src,dst)
    with marker.open('r+b') as stream:
        for at,data in edits:
            stream.seek(at)
            stream.write(data)
    check_bytes(stock,marker,edits)
