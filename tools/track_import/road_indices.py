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


def array_leads(data,reader,pts):
    """Propose an origin without requiring visual face reuse.

    A run can stop at a subpart, sentinel or simply the coordinate limits.
    Neither that boundary nor a tag field establishes the indexing convention.
    """
    bases = {}
    limits = {}
    for field in reader.arrays:
        xyz = field['kind']==4 and field.get('components')==3
        if (xyz or field['kind'] in (1,3)) and field['coordinate_starts']>=16:
            bases[field['start']] = 'tag-xyz' if xyz else 'tag-array'
            limits[field['start']] = field['end']
    for start in sorted(pts):
        if start-12 in pts or not all(start+12*i in pts for i in range(16)):
            continue
        first = start
        # Extend at most 64K records, testing for contiguous plausible world
        # positions *outside* the narrow crest filter.
        while first>=44 and start-first<65535*12:
            x,y,z = struct.unpack_from('<3f',data,first-12)
            if not (1<x<5000 and -500<y<1000 and 1<z<5000):
                break
            first -= 12
        bases.setdefault(first,'metric-run')
    candidates = []
    for base,source in bases.items():
        rows = {(o-base)//12 for o in pts if base<=o<=limits.get(base,len(data))-12 and (o-base)%12==0}
        if len(rows)>=16:
            candidates.append((base,source,rows))
    return sorted(candidates,key=lambda b:-len(b[2]))[:3]


def find(data,reader,pts,draw,wheels,probes):
    keys,n = anchors(pts,draw)
    report = dict(visual_anchor_faces=n,eligible_offsets=len(pts),candidates=[],
                  registration_verified=False,anchor_votes_truncated=False,scope='XYZ12, LE16/32 or decoded INT, list stride 3/4')
    arrays = array_leads(data,reader,pts)
    report['independent_origins'] = [dict(offset=b,source=k,rows=len(rows)) for b,k,rows in arrays]
    sources = {b:k for b,k,_ in arrays}
    if not n and not arrays:
        return report
    # A visual face (a,b,c) and independent indices (i,j,k) must imply
    # a-12*i == b-12*j == c-12*k. Vote with distinct anchored faces only.
    leads = []
    for code,start,values in streams(data,reader):
        groups = defaultdict(dict)
        budget = 60000
        for i in range(len(values)-2):
            a,b,c = values[i],values[i+1],values[i+2]
            if min(a,b,c)<0 or max(a,b,c)>len(data)//12:
                continue
            if a==b or a==c or b==c:
                continue
            for base,_,rows in arrays:
                if a in rows and b in rows and c in rows:
                    for step in (3,4):
                        bucket = groups[base,step,i%step]
                        if len(bucket)<8192:
                            bucket.setdefault(tuple(sorted((a,b,c))),i)
            if budget<=0:
                continue
            matches = keys.get((b-a,c-a))
            if not matches or len(matches)>64:
                continue
            for off in matches:
                base = off-12*a
                if base<32:
                    continue
                budget -= 1
                if budget==0:
                    report['anchor_votes_truncated'] = True
                    break
                face = tuple(sorted((a,b,c)))
                for step in (3,4):
                    groups[base,step,i%step].setdefault(face,i)
        # Repeated small neighbour deltas alone are weak evidence. Keep
        # candidates only when several distinct triangles agree on a base.
        # Split large gaps: a stray triplet elsewhere must not veto a
        # coherent local index block or join two unrelated subparts.
        runs = []
        for (base,step,phase),votes in groups.items():
            if len(votes)<3:
                continue
            chunk = []
            for index in sorted(votes.values()):
                if chunk and index-chunk[-1]>1024*step:
                    if len(chunk)>=3:
                        runs.append((len(chunk),base,step,phase,chunk[0],chunk[-1]))
                    chunk = []
                chunk.append(index)
            if len(chunk)>=3:
                runs.append((len(chunk),base,step,phase,chunk[0],chunk[-1]))
        ranked = sorted(runs,key=lambda k:(k[1] not in sources,-k[0]))[:12]
        for _,base,step,phase,lo,hi in ranked:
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
            if len(used)<3 or len(used)!=len(faces) or len(used)>4096:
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
                              origin_lead=sources.get(base,'visual-face-votes'),
                              matched_visual_faces=sum(a in keys.get(((b-a)//12,(c-a)//12),())
                                                      for a,b,c in faces.values()),
                              grade_faces=len(faces),
                              shared_edges=edges[2],nonmanifold=sum(x for k,x in edges.items() if k>2),
                              coverage=span))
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
    if not tags['complete']:
        reader.arrays.clear()
        reader.integers.clear()
    probes = [(d,p) for d,p in cg.corridor(samples,draws['crest']) if abs(d+4)<=16]
    # Use the mixed transition as an independent vertex-alignment test, not
    # as another search for a crest. Never infer an array from a type string.
    return dict(tagfile=tags,crest=find(data,reader,groups['crest'],draws['crest'],
                cg.wheel_groups(prior,'crest'),probes),
                mixed_anchor_faces=anchors(groups['mixed'],draws['mixed'])[1])
