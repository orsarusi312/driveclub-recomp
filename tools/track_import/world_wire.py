# SPDX-License-Identifier: GPL-2.0-or-later
"""One topology-preserving test on the middle of three measured overhead spans."""
import math
import re

import world_star as world
from track_import import require
from vehicle_body_lift import material_hints
from world_replay import trajectory

TARGET = '000824a03d712ed9_0_wirePoly628Shape'
SIBLINGS = ('000866564032623a_0_wirePoly627Shape', '000859587abdfc9e_0_wirePoly629Shape')
PREVIOUS = '00088eebd7d478c2_0_polySurfaceShape394'
POSITION = '0003bf1dbfe31c28'
SCENE = '00143af50f47b66c'
CENTRE = (1468.,70.2,804.5)
EXPECTED = ((1453.76,68.8906,794.578),(1526.30,71.5573,817.919))


def crossing(samples):
    """Interpolate one *road* anchor. Keep the overhead object's height separate."""
    distances = list(trajectory(samples))
    x,y,z = CENTRE
    for i,(a,b) in enumerate(zip(samples,samples[1:])):
        ax,ay,az = a['center']
        bx,by,bz = b['center']
        if ax >= x > bx and ax-bx > 3:
            t = (ax-x)/(ax-bx)
            road = (x,ay+t*(by-ay),az+t*(bz-az))
            distance = distances[i]+t*(distances[i+1]-distances[i])
            if abs(road[2]-z)<8 and 7<y-road[1]<12 and 540<distance<620:
                # passage() uses the normal to the gate, not the heading of the car.
                return dict(sample=a['sample'],next_sample=b['sample'],fraction=t,
                            center=road,across=(0.,1.),distance_m=distance,
                            object_center=CENTRE,shape='wire_w')
    raise ValueError('no measured westbound crossing under wire 628')


def measure(samples):
    try:
        at = crossing(samples)
    except ValueError as e:
        return dict(crossing_error=str(e),crossing_confirmed=False)
    return dict(crossing_confirmed=True,crossing=at,
                height_above_wheel_center_m=CENTRE[1]-at['center'][1],
                z_offset_m=CENTRE[2]-at['center'][2])


def bounds(points):
    return [[fn(p[k] for p in points.values()) for k in range(3)] for fn in (min,max)]


def bend(points, faces, audit=None):
    """Recover longitudinal sections from the actual vertices, including seam duplicates."""
    used = {v for f in faces for v in f}
    require(10 <= len(used) <= 2048 and len(faces)<=4096, 'unexpected wire capacity')
    groups = []
    for v in sorted(used,key=lambda i:points[i][0]):
        if not groups or points[v][0]-points[groups[-1][0]][0] > .5:
            groups.append([])
        groups[-1].append(v)
    if audit is not None:
        audit.update(sections=len(groups),section_sizes=sorted(set(map(len,groups))),
                     first_section_spans=[[round(b-a,6) for a,b in zip(*bounds({v:points[v] for v in g}))]
                                          for g in groups[:5]])
    require(5 <= len(groups) <= 128, 'wire section count')
    station = {v:i for i,g in enumerate(groups) for v in g}
    spans = [sorted(station[v] for v in f) for f in faces]
    require(all(c-a <= 1 for a,b,c in spans) and
            {a for a,b,c in spans if c>a} == set(range(len(groups)-1)),
            'nonlocal or disconnected wire triangles')

    # Rotate +X to +Z and thicken each real cross section. Try a bounded set of
    # rolls so even a flattened section presents a wide face along the X axis.
    offsets = {}
    for g in groups:
        lo,hi = bounds({v:points[v] for v in g})
        require(math.dist(lo,hi) < .6, 'unexpected wire section extent')
        for v in g:
            offsets[v] = tuple(points[v][k]-(lo[k]+hi[k])/2 for k in (1,2))
    def roll(angle):
        return {v:(a*math.cos(angle)-b*math.sin(angle),a*math.sin(angle)+b*math.cos(angle))
                for v,(a,b) in offsets.items()}
    def width(offset):
        return min(max(offset[v][0] for v in g)-min(offset[v][0] for v in g) for g in groups)
    local = max((roll(i*math.pi/12) for i in range(12)),key=width)
    require(width(local) > .0001,'unresolved wire section thickness')
    x,y,z = CENTRE
    result = {}
    for i,g in enumerate(groups):
        # Map by section order so irregular spacing cannot stretch one arm.
        t = i/(len(groups)-1)
        peak = .8*math.cos(4*math.pi*t)
        size = max(abs(local[v][0]) for v in g)
        for v in g:
            up,depth = local[v]
            p = (x-.46*depth/size,y+peak+.46*up/size,z+19*(t-.5))
            result[v] = world.XYZ.unpack(world.XYZ.pack(*p))
    low,high = bounds({v:points[v] for v in used})
    require(all(low[k] <= p[k] <= high[k] for p in result.values() for k in range(3)),
            'wire escaped referenced stock bounds')

    # Signed YZ projection, independent of winding convention. This tests
    # geometry, not opacity, camera projection or fragment coverage.
    areas = []
    for f in faces:
        a,b,c = (result[v] for v in f)
        areas.append(((b[1]-a[1])*(c[2]-a[2])-(b[2]-a[2])*(c[1]-a[1]))/2)
    sums = [sum(max(0,sign*a) for a in areas) for sign in (1,-1)]
    require(min(sums)>5,'insufficient projected area in both windings')
    return result,dict(sections=len(groups),section_sizes=sorted(set(map(len,groups))),
                       projected_triangle_sums_m2=sums,edited_bounds=bounds(result))


def validate(row, peers, vertices):
    require(row['target']==TARGET and row['mesh_resource']==TARGET[:16] and
            row['position_buffer']==POSITION and world.eligible(row,'diamonds') is None and
            [c['id'] for c in row['local_resource_consumers'] if c['type']=='scene_object']==[SCENE],
            'unexpected wire binding')
    require(len(row['vertex_bounds'])==2 and all(math.dist(a,b)<.01 for a,b in zip(row['vertex_bounds'],EXPECTED)),
            'wire extent differs from replay')
    require(set(row['shared_buffer_slots']) <= {r['target'] for r in peers},'missing wire peers')
    for p in peers:
        if p['target'] != TARGET and (POSITION in p['relocation_buffers'] or p['position_buffer']==POSITION):
            require(p['position_buffer']==POSITION and
                    all(not p['vertex_first']<=v<=p['vertex_last'] for v in vertices),
                    'shared wire XYZ rows with '+p['target'])


def choose(pack, rows, samples, report, *, cmd, inputs, topology=None):
    by_name = {r['target']:r for r in rows}
    row = by_name[TARGET]
    audit = dict(target=TARGET,topology_changed=topology is not None,transform_verified=False,draw_verified=False,
                 context={},world_scene_reference_counts={})
    for scene in (SCENE,'00149435813843cd'):
        audit['world_scene_reference_counts'][scene] = sum(
            any(c['id']==scene for c in r['local_resource_consumers']) for r in rows)
    for name in (TARGET,*SIBLINGS,PREVIOUS,PREVIOUS.replace('_0_','_1_')):
        peer = by_name[name]
        audit['context'][name] = {k:peer[k] for k in ('vertex_bounds','position_buffer','index_buffer',
            'vertex_first','vertex_last','triangles','local_resource_consumers','normal_status','uv_decoded')}
    world.write_json(report,audit)
    # Check the installed update layer for competing providers before staging.
    ids = {r['mesh_resource'] for r in (row,by_name[PREVIOUS])} | {POSITION,SCENE,'00149435813843cd',
            row['index_buffer'],by_name[PREVIOUS]['position_buffer'],*row['relocation_buffers']}
    paths = ('--update',inputs[3],'--base',inputs[4])
    track = cmd('track','files','canada_road_circuit_02_n',*paths)
    layers = [s.strip() for s in track.splitlines() if s.strip().startswith('worlds/')
              and s.strip().endswith('.rpk') and s.strip()!=world.PACK]
    require(len(layers)==1,'ambiguous Forward update layer')
    audit['patch_pack'] = layers[0]
    listing = cmd('rpk','list','@'+layers[0],*paths)
    patch = set(re.findall(r'^\s*\S+\s+([0-9a-f]{16})\s',listing,re.M))
    require(patch,'empty update layer inventory')
    audit['patch_ids_also_present'] = sorted(ids & patch)
    audit['named_variants'] = [name for name in by_name if re.search(
        r'wirePoly628(?!\d)|polySurface(?:Shape)?394(?!\d)',name,re.I)]
    for name in (TARGET,PREVIOUS):
        listing = cmd('mesh','materials',pack,name,'--dependency',pack.parent.parent/'global.rpk',
                      '--dependency',pack.parent/'canada_common.rpk')
        audit['context'][name]['local_material_hints'] = material_hints(pack,by_name[name],listing)
    points,faces = world.decode(pack,row)
    audit['vertices'] = len(points)
    audit['referenced_bounds'] = bounds({v:points[v] for f in faces for v in f})
    audit['triangles'] = len(faces)
    world.write_json(report,audit)
    require(not patch.intersection({row['mesh_resource'],POSITION,row['index_buffer']}),
            'competing wire geometry provider in patch')
    try:
        if topology is None:
            moved,stats = bend(points,faces,audit)
            audit.update(stats)
        else:
            moved = points
            audit.update(topology,index_first=row['index_first'],index_count=row['index_count'])
        validate(row,rows,moved)
        aim = crossing(samples)
    finally:
        world.write_json(report,audit)
    return row,aim,sorted(moved),[]


def stage(stock, marker, row, aim, vertices, changed, peers):
    points,faces = world.decode(stock,row)
    moved,_ = bend(points,faces)
    require(not changed and sorted(moved)==vertices and aim['shape']=='wire_w','wire plan mismatch')
    validate(row,peers,moved)
    start = row['source_file_spans'][1]['offset']+28
    edits = [(start+i*row['position_stride'],world.XYZ.pack(*p)) for i,p in moved.items()]
    world.write_edits(stock,marker,edits)
    points.update(moved)
    return points,faces
