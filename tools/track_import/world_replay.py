# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay the measured Forward trajectory in stored XYZ space, without guest execution."""
from collections import Counter, defaultdict
from itertools import product
import math
import re

import world_star as world
from track_import import require, Invalid


def trajectory(samples):
    require(6 <= len(samples) <= 600, 'invalid control length')
    distance = 0.
    for i,s in enumerate(samples):
        require(len(s['center'])==3 and all(math.isfinite(x) and abs(x)<100000 for x in s['center']),
                'invalid centre')
        if i:
            prev = samples[i-1]
            step = math.dist(prev['center'],s['center'])
            require(s['sample']==prev['sample']+1 and s['epoch']==prev['epoch'] and
                    0 < s['us']-prev['us'] <= 1500000 and step<=55, 'discontinuous control replay')
            distance += step
        yield distance


def aims(samples):
    """Subdivide moving chords. Never extrapolate or insert artificial contact samples."""
    distances = list(trajectory(samples))
    require(110 <= distances[-1] <= 2000, 'outside bounded approach length')
    for i,(a,b) in enumerate(zip(samples,samples[1:])):
        dx,dy,dz = (q-p for p,q in zip(a['center'],b['center']))
        length = math.hypot(dx,dz)
        if length < 3:
            continue
        across = (dz/length,-dx/length)
        segment = distances[i+1]-distances[i]
        steps = math.ceil(segment/4)
        for j in range(steps):
            t = j/steps
            d = distances[i]+segment*t
            if not 65 <= d <= distances[-1]-45:
                continue
            x,y,z = a['center']
            for side in (-1,1):
                yield dict(sample=a['sample'],next_sample=b['sample'],fraction=t,distance_m=d,
                           across=across,side=side,center=(x+t*dx+side*8*across[0],
                           y+t*dy+3.5,z+t*dz+side*8*across[1]))


def contact_summary(data):
    poses = data['samples']
    distances = dict(zip((s['sample'] for s in poses),trajectory(poses)))
    wheels = {(w['sample'],w['wheel']):w for w in data['wheels']}
    require(len(wheels)==len(data['wheels'])==4*len(poses),'missing or duplicate wheels')
    for s in poses:
        four = [wheels[s['sample'],i] for i in range(4)]
        center = [sum(w['position'][i] for w in four)/4 for i in range(3)]
        require(math.dist(center,s['center'])<.00001,'wheel centre mismatch')
    groups = defaultdict(list)
    for c in data['weighted_contacts']:
        w = wheels[c['sample'],c['wheel']]
        groups[c['kind'],c['grip_28'],c['grip_30']].append(dict(
            sample=c['sample'],distance_m=distances[c['sample']],wheel=c['wheel'],
            weight=c['weight'],load_N=w['load_N'],position=w['position']))
    return dict(travel_m=max(distances.values()),poses=len(poses),wheels=len(wheels),
                weighted_contacts=len(data['weighted_contacts']),native_owner_verified=False,
                contacts=[dict(kind=k,grip_28=g,grip_30=h,count=len(rows),
                               load_range_N=[fn(r['load_N'] for r in rows) for fn in (min,max)],
                               zero_load=sum(r['load_N']==0 for r in rows),
                               examples=rows[:8]) for (k,g,h),rows in sorted(groups.items())])


def gap(bounds, aim):
    return math.hypot(*(max(l-v,v-h,0.) for v,l,h in zip(aim['center'],*bounds)))


def audit_old(row, rows, points, faces, original):
    """Recover the exact old eight-aim gate outcomes from the same native bytes."""
    nearby = sorted((gap(row['vertex_bounds'],a),i) for i,a in enumerate(original)
                    if gap(row['vertex_bounds'],a)<=4.5)
    tests = []
    for _,i in sorted(nearby,key=lambda t:t[0]+abs(original[t[1]]['distance_m']-140)/80)[:8]:
        aim = original[i]
        audit = dict(sample=aim['sample'],side=aim['side'])
        plan = world.patch(points,faces,aim,audit)
        if plan:
            try:
                world.exclusive(row,rows,*plan[1:])
            except Invalid as error:
                audit['reason'] = str(error)
        tests.append(audit)
    return tests


def cell(p):
    return tuple(math.floor(v/9) for v in p)


def local_plan(aim, points, faces, cells, incident, audit):
    """Local geometry only. Choose complete incident sets before filling spare triangles."""
    center = aim['center']
    x,y,z = cell(center)
    ax,az = aim['across']
    dist = {}
    for dx,dy,dz in product((-1,0,1),repeat=3):
        for v in cells.get((x+dx,y+dy,z+dz),()):
            p = points[v]
            d = math.dist(center,p)
            side = 8+aim['side']*((p[0]-center[0])*ax+(p[2]-center[2])*az)
            if d<=9 and 4<=side<=16:
                dist[v] = d
    audit.update(shoulder_rows=len(dist),nearest_shoulder_m=min(dist.values(),default=None))
    if len(dist)<8:
        return 'fewer than 8 referenced shoulder rows'
    near = {j for v in dist for j in incident[v] if all(i in dist for i in faces[j])}
    audit['triangles'] = len(near)
    if len(near)<8:
        return 'fewer than 8 complete triangles'
    free = [v for v in dist if incident[v]<=near]
    audit['available_rows'] = len(free)
    if len(free)<8:
        return 'retained triangles outside shoulder'
    # Take a compact group with low incremental face cost. This is a bounded
    # heuristic, not an exhaustive search of all vertex subsets.
    pool = sorted(free,key=lambda v:(dist[v],v))[:64]
    chosen,group = [],set()
    for _ in range(8):
        v = min(pool,key=lambda i:(len(incident[i]-group),dist[i],i))
        pool.remove(v)
        group.update(incident[v])
        chosen.append(v)
    audit['incident_triangles'] = len(group)
    if len(group)>16:
        return 'incident triangles exceed 16'
    shape = 'hollow' if len(near)>=16 and (len(group)>8 or len(faces)==16) else 'diamonds'
    count = world.SHAPES[shape][1]
    if len(group)>count:
        return 'insufficient two-sided triangle capacity'
    extra = sorted(near-group,key=lambda j:(max(dist[v] for v in faces[j]),j))
    group.update(extra[:count-len(group)])
    selected = {v for j in group for v in faces[j]}
    ys = [points[v][1] for v in selected]
    audit.update(height_m=max(ys)-min(ys),gap_m=min(dist[v] for v in selected))
    if audit['gap_m']>4.5:
        return 'too far'
    if audit['height_m']<.65:
        return 'insufficient height'
    return shape,sorted(chosen),sorted(group),sum(dist[v] for v in chosen)/8


def choose(pack, rows, samples, report, previous, passage):
    original = list(world.approaches(samples))
    trial = list(aims(samples))
    old = {r['target']:r for r in previous['tested']}
    require(old.keys() <= {r['target'] for r in rows},'control targets missing')
    tested, rejected, legacy = [],Counter(),Counter()
    # The old placement code limited each mesh to eight trials even if its
    # bounds covered more. Record what was ruled out by that cap separately.
    landmarks = []
    best = None
    for row in rows:
        name = row['target']
        reason = world.eligible(row,'diamonds')
        if world.LANDMARK.search(name) and len(landmarks)<64:
            landmarks.append(dict(target=name,bounds=row['vertex_bounds'],gate=reason,
                                  owners=row['local_resource_consumers'][:4]))
        if reason:
            require(name not in old,'control eligibility changed')
            rejected[reason] += 1
            continue
        bounds = row['vertex_bounds']
        nearby = [a for a in trial if gap(bounds,a)<=4.5]
        if not nearby and name not in old:
            rejected['outside replay corridor'] += 1
            continue
        result = dict(target=name,bounds=bounds,position_buffer=row['position_buffer'],
                      consumers=row['local_resource_consumers'],trials=len(nearby),plans=0)
        tested.append(result)
        try:
            points,faces = world.decode(pack,row)
        except ValueError as error:
            require(name not in old,'verified previous draw no longer decodes')
            result['excluded'] = str(error)
            continue
        if name in old:
            require(old[name]['bounds']==bounds and old[name]['position_buffer']==row['position_buffer'],
                    'control slot differs from verified pack')
            result['previous'] = audit_old(row,rows,points,faces,original)
            result['previous_skipped'] = sum(gap(bounds,a)<=4.5 for a in original)-len(result['previous'])
            legacy.update(t['reason'] for t in result['previous'])
        if re.search(r'dem_chunk|terrain|ground',name,re.I):
            result['excluded'] = 'terrain'
            continue
        incident = defaultdict(set)
        for j,f in enumerate(faces):
            for v in f:
                incident[v].add(j)
        cells = defaultdict(list)
        for v in incident:
            cells[cell(points[v])].append(v)
        result['referenced_bounds'] = [[fn(points[v][k] for v in incident) for k in range(3)]
                                       for fn in (min,max)]
        counts,examples = Counter(),{}
        for aim in nearby:
            audit = dict(distance_m=aim['distance_m'],side=aim['side'])
            plan = local_plan(aim,points,faces,cells,incident,audit)
            if isinstance(plan,str):
                reason = plan
            else:
                shape,vertices,changed,score = plan
                reason = 'plan'
                try:
                    world.exclusive(row,rows,vertices,changed,shape)
                except Invalid as error:
                    reason = str(error)
                if reason=='plan' and not passage(samples,aim)['passed_planned_coordinate']:
                    reason = 'no measured pass'
                if reason=='plan':
                    result['plans'] += 1
                    # Prefer the photographed stretch and non-LOD landmarks.
                    key = (bool(re.search(r'LOD[1-9]',name,re.I)), 'wire' in name.lower(),
                           aim['distance_m']>283,
                           not bool(world.LANDMARK.search(name)),score+aim['distance_m']/250,name)
                    if best is None or key<best[0]:
                        best = key,row,dict(aim,shape=shape,whole_draw=len(changed)==len(faces)),vertices,changed
            counts[reason] += 1
            if reason not in examples or audit['shoulder_rows']>examples[reason]['shoulder_rows']:
                examples[reason] = audit
        result.update(outcomes=counts,examples=examples)
    world.write_json(report,dict(eligible_nearby=len(tested),tested=tested,rejections=rejected,
                     previous_outcomes=legacy,trial_positions=len(trial)//2,landmark_examples=landmarks,
                     selected=best[1]['target'] if best else None,world_transform_verified=False))
    require(best,'no exclusive roadside geometry in stored coordinates; inspect selection.json')
    return best[1:]
