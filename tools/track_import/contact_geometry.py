# SPDX-License-Identifier: GPL-2.0-or-later
"""Test spatial, triangle-list and packed-record hypotheses on three pinned resources."""
from collections import Counter, defaultdict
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


def components(faces,pts):
    """Join by complete exact edges. A shared corner or nonmanifold edge is insufficient."""
    edges = defaultdict(list)
    for off,face in faces.items():
        a,b,c = (pts[v] for v in face)
        for edge in ((a,b),(b,c),(c,a)):
            edges[tuple(sorted(edge))].append(off)
    neighbors = defaultdict(list)
    for pair in edges.values():
        if len(pair)==2:
            a,b = pair
            neighbors[a].append(b)
            neighbors[b].append(a)
    labels = {}
    for off in faces:
        if off in labels:
            continue
        todo = [off]
        while todo:
            item = todo.pop()
            if item in labels:
                continue
            labels[item] = off
            todo.extend(neighbors[item])
    return labels,Counter(len(pair) for pair in edges.values())


def corridor(samples,draw):
    """Reference only. One-metre stations across the union of all four placements."""
    from crest_section import alignment
    at = alignment(samples)
    points,faces = draw
    probes = []
    for d in range(-22,17):
        for lateral in (-.85,.85):
            x,y,z = at(d,lateral)
            p = (x,y-.34+.04*d,z)
            layers = [h['wheel_minus_visual_y'] for h in vertical_gaps(points,faces,p)]
            if layers and max(layers)-min(layers)<.002:
                probes.append((d,(x,p[1]-layers[0],z)))
    return probes


def coverage(pts,faces,labels,probes):
    """Reject height ambiguity, including overlapping surfaces with different owners."""
    counts = Counter()
    gaps = []
    offsets = list(faces)
    values = list(faces.values())
    for d,p in probes:
        hits = list(vertical_gaps(pts,values,p))
        owners = {labels[offsets[h['face']]] for h in hits}
        dy = [h['wheel_minus_visual_y'] for h in hits]
        if len(owners)==1 and max(dy)-min(dy)<.002 and max(map(abs,dy))<=.05:
            counts[owners.pop()]+=1
            gaps.append(dy[0])
    best = counts.most_common(1)
    return dict(expected=66,reference_points=len(probes),near_visual_points=len(gaps),
                best_component_offset=best[0][0] if best else None,
                best_component_points=best[0][1] if best else 0,
                visual_minus_candidate_m=distribution(gaps))


def face_tests(data,pts,wheels,probes=()):
    # Three successive XYZ records are only a proposal. Test alignment against
    # repeated undirected edges and measured wheel positions from BOTH drives.
    starts = [o for o in pts if o+12 in pts and o+24 in pts]
    spacings = Counter(b-a for a,b in zip(starts,starts[1:]) if 36<=b-a<=96)
    results = []
    layouts = []
    for size in sorted({36,*[n for n,_ in spacings.most_common(3)]}):
        for phase,num in Counter(o%size for o in starts).most_common(4):
            if num>=3:
                layouts.append((size,phase,[o for o in starts if o%size==phase]))
    # If a variable-length field separates independent triples, a global
    # stride can split connected surfaces. Do not read trailer words here.
    isolated = [o for o in starts if o-12 not in pts and o+36 not in pts]
    if len(isolated)>=3 and not any(isolated==selected for _,_,selected in layouts):
        layouts.append((0,None,isolated))
    for size,phase,selected in layouts:
        faces,seen,duplicates = {},{},set()
        for o in selected:
            a,b,c = tri = (pts[o],pts[o+12],pts[o+24])
            normal = cross(sub(b,a),sub(c,a))
            if (abs(normal[1])<.001 or abs(normal[1])<.85*math.hypot(*normal)
                    or max(math.dist(a,b),math.dist(a,c),math.dist(b,c))>25):
                continue
            key = tuple(sorted(tri))
            if key in seen:
                duplicates.add(seen[key])
                continue
            seen[key]=o
            faces[o]=(o,o+12,o+24)

        # Identical geometry can have different metadata. Never let the first
        # of multiple coincident records silently determine the surface word.
        for o in duplicates:
            del faces[o]
        if not faces:
            continue
        labels,incidence = components(faces,pts)
        hits = []
        support = Counter()
        by_run = defaultdict(Counter)
        words = defaultdict(Counter)
        offsets = list(faces)
        for run,w in wheels:
            candidates = list(vertical_gaps(pts,list(faces.values()),w['position']))
            # A plausible wheel-centre gap is a consistency check only.
            # Count each loaded wheel at most once and never choose a layer.
            if len(candidates)==1 and .18<=candidates[0]['wheel_minus_visual_y']<=.55:
                off = offsets[candidates[0]['face']]
                support[labels[off]]+=1
                by_run[labels[off]][run]+=1
                kinds = {t['kind'] for t in w['contacts'] if t['weight']>0}
                if len(kinds)==1 and size>=40 and off+40<=len(data):
                    words[kinds.pop()][struct.unpack_from('<I',data,off+36)[0]]+=1
            for h in candidates[:3]:
                off = offsets[h['face']]
                gap = h['wheel_minus_visual_y']
                hits.append(dict(run=run,sample=w['sample'],wheel=w['wheel'],offset=off,component=labels[off],
                                 alternatives=len(candidates),wheel_minus_candidate_m=gap,
                                 surface_kinds=[t['kind'] for t in w['contacts']],
                                 following_u32=struct.unpack_from('<I',data,off+36)[0]
                                 if size>=40 and off+40<=len(data) else None))
        results.append(dict(stride=size or None,phase=phase,triples=len(selected),
                            duplicate_sets_excluded=len(duplicates),distinct_grade_faces=len(faces),
                            shared_edges=incidence[2],components=len(set(labels.values())),
                            nonmanifold_edges=sum(n for k,n in incidence.items() if k>2),
                            unique_plausible_wheels_by_component=support,
                            following_word_by_kind=dict(words),
                            covered_wheels=len({(h['run'],h['sample'],h['wheel']) for h in hits}),
                            wheels=hits))
        if probes:
            results[-1]['corridors'] = {str(shift):coverage(pts,faces,labels,
                  [(d,p) for d,p in probes if abs(d-shift)<=16]) for shift in (0,-2,-4,-6)}
            for span in results[-1]['corridors'].values():
                span['best_component_loaded_by_run'] = by_run.get(span['best_component_offset'],{})
    def score(row):
        span = max((c['best_component_points'] for c in row.get('corridors',{}).values()),default=0)
        coherent = max(row['unique_plausible_wheels_by_component'].values(),default=0)
        return span,coherent,row['shared_edges'],row['covered_wheels']
    return sorted(results,key=score,reverse=True)[:4]


def compare_region(data,pts,wheels,draw,probes=()):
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
    hypotheses = face_tests(data,pts,wheels,probes)
    # Compare both surfaces at each actual wheel XZ. Wheel Y cancels out,
    # so this does not require an assumed tyre radius or suspension travel.
    visual = {}
    for run,w in wheels:
        dy = [h['wheel_minus_visual_y'] for h in vertical_gaps(points,faces,w['position'])]
        if dy and max(dy)-min(dy)<.002:
            visual[run,w['sample'],w['wheel']] = sum(dy)/len(dy)
    for row in hypotheses:
        for hit in row['wheels']:
            gap = visual.get((hit['run'],hit['sample'],hit['wheel']))
            if gap is not None and hit['alternatives']==1:
                hit['candidate_minus_visual_m'] = gap-hit['wheel_minus_candidate_m']
    return dict(hits=len(pts),distinct=len(distinct),loaded_reference_wheels=len(wheels),
                ordered_xyz_sha256=hashlib.sha256(ordered).hexdigest(),
                offset_range=[offsets[0],offsets[-1]] if offsets else [],
                offset_deltas=Counter(b-a for a,b in zip(offsets,offsets[1:])).most_common(16),
                contiguous_12_run_lengths=runs,nearest_visual_vertex_m=distribution(distances),
                dominant_nearest_deltas_m=translations.most_common(4),
                signed_visual_gap_within_1m=distribution(gaps),
                within_5cm_of_surface=sum(abs(g)<.05 for g in gaps),
                face_hypotheses=hypotheses)


def analyze(data,draws,report,probes=()):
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
        result['regions'][region]=compare_region(data,pts,wheel_groups(report,region),draws[region],
                                                probes if region=='crest' else ())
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
