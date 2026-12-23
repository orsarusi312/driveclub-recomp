# SPDX-License-Identifier: GPL-2.0-or-later
"""Test spatial, triangle-list and packed-record hypotheses on three pinned resources."""
from collections import Counter
import hashlib
import math
import re
import struct

from road_resources import coordinates
from track_import import require
from track_package import cross, sub
from world_support import vertical_gaps


def distribution(values):
    values = sorted(values)
    if not values:
        return dict(n=0)
    return dict(n=len(values),lo=values[0],median=values[len(values)//2],
                p90=values[9*len(values)//10],hi=values[-1])


def wheel_groups(report,region):
    samples = (19,) if region=='mixed' else (27,28)
    sign = next(t['sign'] for t in report['sign_draws'] if t['target'].endswith(
        'Shape2115' if region=='mixed' else 'Shape2117'))
    return [(label,w) for label,rows in [('W',report['wire_wheels']),('sign',sign)]
            for w in rows if w['sample'] in samples and w['load_N']>0
            and any(t['weight']>0 for t in w['contacts'])]


def face_tests(data,pts,wheels):
    # Three successive XYZ records are only a proposal. Test alignment against
    # repeated undirected edges and measured wheel positions from BOTH drives.
    starts = [o for o in pts if o+12 in pts and o+24 in pts]
    spacings = Counter(b-a for a,b in zip(starts,starts[1:]) if 36<=b-a<=96)
    results = []
    for size in sorted({36,*[n for n,_ in spacings.most_common(3)]}):
        for phase,num in Counter(o%size for o in starts).most_common(4):
            if num<3:
                continue
            faces,seen,edges = {},set(),Counter()
            for o in starts:
                if o%size!=phase:
                    continue
                a,b,c = tri = (pts[o],pts[o+12],pts[o+24])
                normal = cross(sub(b,a),sub(c,a))
                if (abs(normal[1])<.001 or abs(normal[1])<.85*math.hypot(*normal)
                        or max(math.dist(a,b),math.dist(a,c),math.dist(b,c))>25):
                    continue
                if tuple(sorted(tri)) in seen:
                    continue
                seen.add(tuple(sorted(tri)))
                faces[o]=(o,o+12,o+24)
                edges.update(tuple(sorted(pair)) for pair in ((a,b),(b,c),(c,a)))
            if not faces:
                continue
            hits = []
            offsets = list(faces)
            for run,w in wheels:
                candidates = list(vertical_gaps(pts,list(faces.values()),w['position']))
                for h in candidates[:3]:
                    off = offsets[h['face']]
                    gap = h['wheel_minus_visual_y']
                    hits.append(dict(run=run,sample=w['sample'],wheel=w['wheel'],offset=off,
                                     alternatives=len(candidates),wheel_minus_candidate_m=gap,
                                     surface_kinds=[t['kind'] for t in w['contacts']],
                                     following_u32=struct.unpack_from('<I',data,off+36)[0]
                                     if size>=40 and off+40<=len(data) else None))
            results.append(dict(stride=size,phase=phase,triples=num,distinct_grade_faces=len(faces),
                                shared_edges=sum(v==2 for v in edges.values()),
                                nonmanifold_edges=sum(v>2 for v in edges.values()),
                                covered_wheels=len({(h['run'],h['sample'],h['wheel']) for h in hits}),
                                wheels=hits))
    return sorted(results,key=lambda t:(-t['shared_edges'],-t['covered_wheels']))[:4]


def compare_region(data,pts,wheels,draw):
    points,faces = draw
    used = [points[v] for v in {i for f in faces for i in f}]
    distinct = sorted(set(pts.values()))
    require(len(distinct)<=2048 and len(used)<=1600 and len(faces)<=2048,
            'unexpected road comparison size')
    gaps,distances,translations = [],[],Counter()
    for p in distinct:
        nearest = min(used,key=lambda q:math.dist(p,q))
        distances.append(math.dist(p,nearest))
        translations[tuple(round(x-y,2) for x,y in zip(p,nearest))]+=1
        best = min((h['wheel_minus_visual_y'] for h in vertical_gaps(points,faces,p)),
                   key=abs,default=None)
        if best is not None:
            gaps.append(best)
    offsets = sorted(pts)
    runs = Counter()
    for pos in offsets:
        if pos-12 not in pts:
            n = 1
            while pos+n*12 in pts:
                n+=1
            runs[n]+=1
    ordered = b''.join(data[o:o+12] for o in offsets)
    return dict(hits=len(pts),distinct=len(distinct),loaded_reference_wheels=len(wheels),
                ordered_xyz_sha256=hashlib.sha256(ordered).hexdigest(),
                offset_range=[offsets[0],offsets[-1]] if offsets else [],
                offset_deltas=Counter(b-a for a,b in zip(offsets,offsets[1:])).most_common(16),
                contiguous_12_run_lengths=runs,nearest_visual_vertex_m=distribution(distances),
                dominant_nearest_deltas_m=translations.most_common(4),
                signed_visual_gap_within_1m=distribution(gaps),
                within_5cm_of_surface=sum(abs(g)<.05 for g in gaps),
                face_hypotheses=face_tests(data,pts,wheels))


def analyze(data,draws,report):
    groups = dict(crest={},mixed={})
    for region,pos,p in coordinates(data):
        groups[region][pos]=p
    # Old Havok binary tagfiles do not use the HKX section table or TAG0.
    # Report possible signatures, without treating strings as registered objects.
    markers = {k:data.find(sig) for k,sig in [
        ('binary_tag_le',bytes.fromhex('1e0db0cacefa11d0')),
        ('binary_tag_be',bytes.fromhex('cab00d1ed011face')),
        ('xml',b'<hkpackfile'),('classnames',b'__classnames__')]}
    tokens = re.findall(rb'hk(?:p|np|cd|x)[a-zA-Z0-9_]{3,64}',data)
    names = sorted({x.decode() for x in tokens if re.search(
        rb'Shape|Mopp|Mesh|Material|RigidBody|Physics|Collid|Triangle',x)})[:64]
    materials = {w:data.lower().count(w.encode()) for w in
                 ('asphalt','tarmac','gravel','grass','kerb','concrete','collision','surface')}
    result = dict(markers={k:v for k,v in markers.items() if v!=-1},type_tokens_only=names,
                  surface_word_counts=materials,regions={},owner_verified=False)
    for region,pts in groups.items():
        result['regions'][region]=compare_region(data,pts,wheel_groups(report,region),draws[region])
    if len(data)<16384:
        # Level road_data: sparse samples may be interleaved spline/control
        # records. Expose only their spacing and distances from the two paths.
        sparse = sorted((pos,p) for pts in groups.values() for pos,p in pts.items())
        result['sparse_deltas'] = [dict(start=a,spacing=b-a,distance_m=math.dist(p,q))
                                   for (a,p),(b,q) in list(zip(sparse,sparse[1:]))[:16]]
        result['sparse_wheel_proximity'] = {}
        for region,pts in groups.items():
            wheels = wheel_groups(report,region)
            rows = []
            for pos,(x,y,z) in list(pts.items())[:16]:
                if not wheels:
                    break
                def dist(item):
                    a,_,b = item[1]['position']
                    return math.hypot(x-a,z-b)
                run,w = min(wheels,key=dist)
                rows.append(dict(offset=pos,run=run,sample=w['sample'],wheel=w['wheel'],
                                 distance_xz=dist((run,w)),wheel_minus_y=w['position'][1]-y))
            result['sparse_wheel_proximity'][region] = rows
    return result
