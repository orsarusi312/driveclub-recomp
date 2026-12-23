# SPDX-License-Identifier: GPL-2.0-or-later
"""An original GLB in the confirmed stationary cable allocation. Visual only."""
from collections import Counter
import json
import math
from pathlib import Path

import track_import as glb
from prepare_resource_trace import digest
from track_import import require
from vehicle_marker import native_winding
import world_star as world
import world_wire as wire
import world_support

INDEX = '000463610eb30ccd'
ROWS, TRIANGLES = 152, 222


def normal(a,b,c):
    x,y,z = (v-u for u,v in zip(a,b))
    i,j,k = (v-u for u,v in zip(a,c))
    return (y*k-z*j,z*i-x*k,x*j-y*i)


def lettering():
    """Extrude planar glyphs with open counters. Local +Z faces the approaching car."""
    points, faces = [], []
    def solid(left, contour, quads):
        n = len(contour)
        start = len(points)
        for depth in (.26,-.26):
            points.extend(((left+x-20)*.47,(y-3)*.4,depth) for x,y in contour)
        edges = set()
        for a,b,c,d in quads:
            for tri in ((a,b,c),(a,c,d)):
                front = tuple(start+k for k in tri)
                require(normal(*(points[k] for k in front))[2]>0,'bad glyph winding')
                faces.extend((front,tuple(k+n for k in reversed(front))))
                for u,v in zip(front,front[1:]+front[:1]):
                    if (v,u) in edges:
                        edges.remove((v,u))
                    else:
                        edges.add((u,v))
        for u,v in sorted(edges):
            faces.extend(((v,u,u+n),(v,u+n,v+n)))

    # Two angled end bars, T, C, 2, and three hollow zeros.
    for left in (0,38):
        solid(left,[(0,0),(1,0),(2,6),(1,6)],[(0,1,2,3)])
    solid(3,[(2,0),(3,0),(3,5),(5,5),(5,6),(0,6),(0,5),(2,5)],
          [(0,1,2,7),(2,3,4,5),(5,6,7,2)])
    solid(9,[(0,0),(4,0),(4,1),(1,1),(1,5),(4,5),(4,6),(0,6)],
          [(0,1,2,3),(0,3,4,7),(4,5,6,7)])
    solid(15,[(0,0),(5,0),(5,1),(1,1),(1,2.5),(5,2.5),(5,6),(0,6),
              (0,5),(4,5),(4,3.5),(0,3.5)],
          [(0,1,2,3),(0,3,4,11),(4,5,10,11),(5,6,9,10),(6,7,8,9)])
    for left in (21,26.5,32):
        solid(left,[(0,0),(4.5,0),(4.5,6),(0,6),(1,1),(3.5,1),(3.5,5),(1,5)],
              [(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)])
    sums = [[0.,0.,0.] for p in points]
    for f in faces:
        direction = normal(*(points[i] for i in f))
        for i in f:
            for k in range(3):
                sums[i][k] += direction[k]
    return dict(positions=points,indices=[i for f in faces for i in f],
                normals=[[x/math.hypot(*n) for x in n] for n in sums])


def fit(mesh):
    """Fill a fixed draw with real faces. Retain surface, winding and open holes."""
    points = list(mesh['positions'])
    indices = native_winding(mesh)['indices']
    faces = [tuple(indices[i:i+3]) for i in range(0,len(indices),3)]
    require(len(points)<=ROWS and len(faces)<=TRIANGLES,'outside cable capacity')
    require(set(indices)==set(range(len(points))),'unreferenced GLB vertex')
    require(all(abs(x)<=9.6 and abs(y)<=1.25 and abs(z)<=.45 for x,y,z in points),
            'centre and size the GLB within 19.2 x 2.5 x 0.9 metres')
    # A centroid split adds two triangles. A closed triangle mesh has even parity.
    extra = TRIANGLES-len(faces)
    require(extra%2==0 and len(points)+extra//2<=ROWS,'cannot fill fixed triangle budget')
    def area(f):
        return math.hypot(*normal(*(points[i] for i in f)))
    for _ in range(extra//2):
        j = max(range(len(faces)),key=lambda k:area(faces[k]))
        a,b,c = faces[j]
        v = len(points)
        points.append(tuple(sum(p)/3 for p in zip(points[a],points[b],points[c])))
        faces[j] = (a,b,v)
        faces.extend([(b,c,v),(c,a,v)])
    # Split corners into coincident seam rows to keep the exact original row range.
    uses = Counter(i for f in faces for i in f)
    for j in reversed(range(len(faces))):
        f = faces[j]
        tri = list(f)
        for k,i in enumerate(f):
            if len(points)<ROWS and uses[i]>1:
                uses[i] -= 1
                tri[k] = len(points)
                points.append(points[i])
        faces[j] = tuple(tri)
    # Put vertices in first-use order so MeshProbe's eight sampled rows
    # correspond to geometry referenced by the start of this draw.
    order = dict.fromkeys(i for f in faces for i in f)
    remap = {v:i for i,v in enumerate(order)}
    points = [points[i] for i in order]
    faces = [tuple(remap[i] for i in f) for f in faces]
    # Right front has lower world Z than left front on this westbound approach.
    cx,cy,cz = wire.CENTRE
    points = [world.XYZ.unpack(world.XYZ.pack(cx+z,cy+y,cz-x)) for x,y,z in points]
    require(len(points)==ROWS and len(faces)==TRIANGLES and
            {i for f in faces for i in f}==set(range(ROWS)),'incomplete cable allocation')
    require(all(area(f)>1e-6 for f in faces),'collapsed face after world float32 conversion')
    require(len({tuple(sorted(points[i] for i in f)) for f in faces})==TRIANGLES,
            'duplicate world triangles')
    return points,faces


def load(root, path):
    if path is None:
        path = root/'TC2000.glb'
        with path.open('xb') as out:
            out.write(glb.make_glb(lettering(),'TC2000'))
    path = Path(path)
    require(path.stat().st_size <= 4*1024*1024,'oversized sign GLB')
    mesh = glb.read_glb(path,max_position=10)
    points,faces = fit(mesh)
    return points,faces,dict(glb_sha256=digest(path),source_vertices=len(mesh['positions']),
                            source_triangles=len(mesh['indices'])//3,edited_bounds=wire.bounds(dict(enumerate(points))))


def check_ranges(row, peers):
    wire.validate(row,peers,range(row['vertex_first'],row['vertex_last']+1))
    require((row['vertex_first'],row['vertex_last'],row['position_stride'],row['index_buffer'],
             row['index_count'],row['triangles'])==(7866,8017,12,INDEX,666,222),
            'unexpected wire 628 draw')
    first = row['index_first']
    limit = (row['source_file_spans'][2]['size']-28)//2
    require(0<=first<=limit-666,'bad wire indices')
    shared = {r['target'] for r in peers if r['target']!=wire.TARGET and r['index_buffer']==INDEX}
    require(shared==set(row['shared_index_buffer_slots']),'missing index peers')
    for other in peers:
        if other['target'] in shared:
            begin,n = other['index_first'],other['index_count']
            require(n>0 and n%3==0 and 0<=begin<=limit-n and (begin+n<=first or first+666<=begin),
                    'shared wire index range: '+other['target'])


def choose(pack, rows, samples, report, *, cmd, inputs, model):
    row,aim,_,_ = wire.choose(pack,rows,samples,report,cmd=cmd,inputs=inputs,topology=model[2])
    check_ranges(row,rows)
    world_support.inspect(pack,rows,report.with_name('support.json'),cmd,inputs,
                          json.loads(report.read_text())['patch_pack'])
    aim.update(shape='wire_glb',**model[2])
    return row,aim,list(range(7866,8018)),list(range(TRIANGLES))


def stage(stock, marker, row, aim, vertices, changed, peers, *, model):
    check_ranges(row,peers)
    original,old_faces = world.decode(stock,row)
    require(vertices==list(range(7866,8018)) and changed==list(range(TRIANGLES)) and
            aim['shape']=='wire_glb','unexpected replacement ranges')
    points = dict(zip(vertices,model[0],strict=True))
    low,high = wire.bounds(original)
    require(all(all(lo<=v<=hi for lo,v,hi in zip(low,p,high)) for p in points.values()),
            'outside stock position bounds')
    faces = [tuple(vertices[i] for i in f) for f in model[1]]
    require(len(faces)==TRIANGLES and faces[:8]!=old_faces[:8],'unchanged index prefix')
    _,vb,ib = row['source_file_spans']
    edits = [(vb['offset']+28+12*vertices[0],b''.join(world.XYZ.pack(*p) for p in points.values())),
             (ib['offset']+28+2*row['index_first'],b''.join(world.TRI.pack(*f) for f in faces))]
    world.write_edits(stock,marker,edits)
    return points,faces
