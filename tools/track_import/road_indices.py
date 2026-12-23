# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent index hypotheses for the two pinned Forward legacy tagfiles."""
from collections import Counter, defaultdict
from itertools import permutations
import math
import struct

import contact_geometry as cg
import road_tags
from road_resources import coordinates
from track_import import require


def anchors(points,draw):
    """Reuse only visual triangles whose three corners have unique sub-mm matches."""
    visual,faces = draw
    nearby = defaultdict(list)
    for v in {v for f in faces for v in f}:
        p = visual[v]
        for off,q in points.items():
            if math.dist(p,q)<=.001:
                nearby[v].append(off)
    keys = defaultdict(list)
    seen = set()
    for f in faces:
        if not all(len(nearby[v])==1 for v in f):
            continue
        offsets = tuple(sorted(nearby[v][0] for v in f))
        if len(set(offsets))<3 or offsets in seen:
            continue
        if offsets[-1]-offsets[0]>65535*12 or len({p%12 for p in offsets})>1:
            continue
        seen.add(offsets)
        for a,b,c in permutations(offsets):
            keys[(b-a)//12,(c-a)//12].append(a)
    return keys,len(seen)


def streams(data,reader):
    # Unaligned because the tagfile has packed headers. Offsets in each stream
    # are element numbers; never equate a packed integer with a fixed byte width.
    for width,code in ((2,'H'),(4,'I')):
        for offset in range(width):
            n = (len(data)-offset)//width
            yield code,offset,struct.unpack_from('<%d%s'%(n,code),data,offset)
    for start,count,name in reader.integers:
        reader.pos = start
        yield 'packed',start,[reader.number() for _ in range(count)]


def find(data,reader,pts,draw,wheels,probes):
    keys,n = anchors(pts,draw)
    report = dict(visual_anchor_faces=n,eligible_offsets=len(pts),candidates=[],
                  registered=False,scope='XYZ12, LE16/32 or decoded INT, list stride 3/4')
    if not n:
        return report
    # A visual face (a,b,c) and independent indices (i,j,k) must imply
    # a-12*i == b-12*j == c-12*k. Vote with distinct anchored faces only.
    leads = []
    budget = 100000
    for code,start,values in streams(data,reader):
        groups = defaultdict(dict)
        for i in range(len(values)-2):
            a,b,c = values[i],values[i+1],values[i+2]
            if min(a,b,c)<0 or max(a,b,c)>len(data)//12:
                continue
            matches = keys.get((b-a,c-a))
            if not matches or len(matches)>64:
                continue
            for off in matches:
                base = off-12*a
                if base<32:
                    continue
                budget -= 1
                if budget<0:
                    report['truncated'] = True
                    break
                face = tuple(sorted((a,b,c)))
                for step in (3,4):
                    groups[base,step,i%step].setdefault(face,i)
            if budget<0:
                break
        # Repeated small neighbour deltas alone are weak evidence. Keep
        # candidates only when several distinct triangles agree on a base.
        ranked = sorted((k for k,v in groups.items() if len(v)>=3),
                        key=lambda k:-len(groups[k]))[:8]
        for base,step,phase in ranked:
            seed = groups[base,step,phase]
            # Only evaluate records near anchors, keeping the same phase and
            # implied vertex origin. Do not infer a subpart extent or edit it.
            lo,hi = min(seed.values()),max(seed.values())
            if hi-lo>100000:
                continue
            faces,used = {},set()
            for i in range(max(phase,lo-256*step),min(len(values)-2,hi+257*step),step):
                f = tuple(base+12*v for v in values[i:i+3])
                if not all(o in pts for o in f) or len(set(f))<3:
                    continue
                a,b,c = (pts[v] for v in f)
                normal = cg.cross(cg.sub(b,a),cg.sub(c,a))
                if abs(normal[1])<max(.001,.85*math.hypot(*normal)) or max(
                        math.dist(a,b),math.dist(b,c),math.dist(a,c))>25:
                    continue
                used.add(tuple(sorted(f)))
                faces[i]=f
            if len(used)<3 or len(used)!=len(faces):
                continue
            if code!='packed':
                width = 2 if code=='H' else 4
                if start+width*(max(faces)+3)>base and start+width*min(faces)<max(max(f) for f in faces.values())+12:
                    continue
            labels,edges = cg.components(faces,pts)
            if edges[2]<2:
                continue
            support = defaultdict(Counter)
            for run,w in wheels:
                hits = list(cg.vertical_gaps(pts,list(faces.values()),w['position']))
                if len(hits)==1 and .18<=hits[0]['wheel_minus_visual_y']<=.55:
                    support[labels[list(faces)[hits[0]['face']]]][run]+=1
            span = cg.coverage(pts,faces,labels,probes)
            span['loaded_by_run'] = support.get(span['best_component_offset'],{})
            leads.append(dict(encoding=code,array_origin=start,element_stride=step,
                              vertex_origin=base,first_element=min(faces),last_element=max(faces),
                              matched_visual_faces=len(seed),grade_faces=len(faces),
                              shared_edges=edges[2],nonmanifold=sum(x for k,x in edges.items() if k>2),
                              coverage=span))
        if budget<0:
            break
    report['candidates'] = sorted(leads,key=lambda r:(-r['coverage']['best_component_points'],
                                                   -r['matched_visual_faces']))[:6]
    return report


def analyze(data,draws,prior,samples):
    require(len(data)<=2000000,'unexpected resource size')
    groups = dict(crest={},mixed={})
    for region,off,p in coordinates(data):
        groups[region][off] = p
    reader = road_tags.Tags(data, [o for group in groups.values() for o in group])
    tags = reader.parse()
    probes = [(d,p) for d,p in cg.corridor(samples,draws['crest']) if abs(d+4)<=16]
    # Use the mixed transition as an independent vertex-alignment test, not
    # as another search for a crest. Never infer an array from a type string.
    return dict(tagfile=tags,crest=find(data,reader,groups['crest'],draws['crest'],
                cg.wheel_groups(prior,'crest'),probes),
                mixed_anchor_faces=anchors(groups['mixed'],draws['mixed'])[1])
