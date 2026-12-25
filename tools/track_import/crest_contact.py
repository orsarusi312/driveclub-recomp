# SPDX-License-Identifier: GPL-2.0-or-later
"""One Forward patch material intervention. No shape or acceleration edits."""
from collections import Counter, defaultdict
import math
import statistics

import crest_collision as collision
import road_compare as road
from road_tags import Tags
from track_import import require

MATERIAL = 'evoExtendedMeshShapeevoExtendedMeshShapeMaterial'
BANDS = ('before','crest','after')


def inspect_tables(raw):
    columns = defaultdict(dict)
    def observe(obj,key,kind,count,start,end,values):
        if obj not in (38,53) or not count:
            return
        require(key not in ('indices16','materialIndices16'),'alternate active array')
        if key in ('userData','filterInfo'):
            require(key not in columns[obj] and kind==2 and count<=32,'unexpected material column')
            columns[obj][key] = start,end,count

    reader = Tags(raw,[],observe)
    report = reader.parse()
    require(report['complete'] and not report['trailing_bytes'] and report['version']==4,
            'incomplete physics data')
    require(('materials',25,1,MATERIAL) in reader.fields[collision.CLASSES[53]] and
            reader.fields[MATERIAL]==[('filterInfo',2,1,''),('userData',2,1,'')],
            'unrecognized material schema')
    tables = {}
    for body in (35,50):
        storage = body+3
        for parent,key,child in [(4,'rigidBodies',body),(body,'shape',body+1),
                                 (body+1,'childShape',body+2),(body+2,'meshstorage',storage)]:
            parents = [(i,k) for i,refs in reader.links.items() for k,j in refs if j==child]
            require((key,child) in reader.links[parent] and
                    reader.objects[child]==collision.CLASSES[child-body+50],'unexpected shape graph')
            if child!=body:
                require(parents==[(parent,key)],'shared shape/storage reference')
        table = {}
        for key in ('filterInfo','userData'):
            start,end,count = columns[storage][key]
            reader.pos = start
            table[key] = [reader.number() for _ in range(count)]
            require(reader.pos==end,'material column length mismatch')
        n = len(table['userData'])
        f, = [a for a in reader.arrays if a['object']==storage and a['member']=='materialIndices']
        require(f['kind']==1 and len(table['filterInfo'])==n and
                max(raw[f['start']:f['end']])<n,'invalid material indices')
        tables[body] = table
    return reader,tables


def split_telemetry(stock,visual):
    """Verify the raw split observations independently of stored projections."""
    result = {}
    for sample,data in ((120,stock),(121,visual)):
        for i,kind in enumerate((4,0,4,0)):
            label = f'{sample}/{i}'
            wheels = [w for w in data['wheels'] if (w['sample'],w['wheel'])==(sample,i)]
            require(len(wheels)==1,f'{label} expected one wheel, found {len(wheels)}')
            load = wheels[0]['load_N']
            require(math.isfinite(load) and load>=0,f'{label} invalid load {load}')
            require(load>0 or (sample==121 and i in (0,2)),
                    f'{label} split control requires positive load, got {load} N')
            reports = [c for c in data['weighted_contacts']
                       if (c['sample'],c['wheel'])==(sample,i) and c['weight']>0]
            # Even an unloaded wheel can retain a surface report. Check the
            # pinned capture's identity without using that report as a contact.
            require(len(reports)==1 and .99<=reports[0]['weight']<=1 and reports[0]['kind']==kind,
                    f'{label} expected one unambiguous archived kind {kind} report at {load} N')
            result[label] = dict(load_N=load,reported_kind=kind,weight=reports[0]['weight'],
                                 contact_eligible=load>0)
    return result


def check_split(route,sample,telemetry):
    for wheel in range(4):
        label = f'{sample}/{wheel}'
        obs = telemetry[label]
        loaded = obs['load_N']>0
        group = 'hits' if loaded else 'geometry_only'
        other = 'geometry_only' if loaded else 'hits'
        require(label not in route.get(other,{}),f'{label} unexpected {other} entry at {obs["load_N"]} N')
        row = route.get(group,{}).get(label)
        prefix = f'{label} {group} at {obs["load_N"]} N'
        require(row is not None,f'{prefix} missing projection')
        hits = row['hits']
        require(len(hits)==1,f'{prefix} expected one projection, found {len(hits)}')
        h = hits[0]
        index = 2 if wheel in (0,2) else 3
        require(h['body']==35 and h['material']==index,
                f'{prefix} expected body 35 material {index}, got {h}')
        if loaded:
            require(row['kinds']==[obs['reported_kind']],f'{prefix} inconsistent surface kind')
        else:
            require(sample==121 and wheel in (0,2) and obs['load_N']==row['load_N']==0
                    and row['contact_eligible'] is False,f'{prefix} invalid geometric control')
        if sample==120:
            require(h['face']==(1894,4770,1897,5566)[wheel],f'{prefix} stock face differs')


def choose_material(tables,route,visual,telemetry):
    """Nominate from the loaded stock split. Require geometric corroboration."""
    check_split(route,120,telemetry)
    source,target = tables[35],tables[50]
    key = source['userData'][2]
    require(source['userData'].count(key)==1 and target['userData'].count(key)==1,
            f'split material key {key} has no unique equivalent in crest table')
    new = target['userData'].index(key)
    require(new!=3 and source['filterInfo'][2]==target['filterInfo'][new]==target['filterInfo'][3]==-1,
            'same material or incompatible filter')
    check_split(visual,121,telemetry)
    for data in (route,visual):
        for label,row in data['hits'].items():
            if len(row['hits'])==1:
                h = row['hits'][0]
                if h['body'] in tables and tables[h['body']]['userData'][h['material']]==key:
                    require(row['kinds']==[4],f'{label} conflicting loaded observation for key {key}')
    return new


def frame(aim):
    x,y,z = aim['center']
    u,v = aim['across']
    require(abs(math.hypot(u,v)-1)<1e-6,'bad basis')
    return (x,y,z),lambda d:(x-v*(d+4),y,z+u*(d+4))


def observations(data,route,aim):
    """Use the unchanged serialized grade for an independent extended comparison."""
    contacts = defaultdict(list)
    for c in data['weighted_contacts']:
        if c['weight']>0:
            contacts[c['sample'],c['wheel']].append(c)
    rows = []
    for w in road.loaded_wheels(data,*frame(aim),50):
        sample,i = w['sample'],w['wheel']
        hits = route['hits'].get(f'{sample}/{i}',{}).get('hits',[])
        kinds = contacts[sample,i]
        d = w['station_m']
        band = 'before' if d<=-16 else 'after' if d>=31 else 'crest' if abs(d)<=7 else None
        hit = hits[0] if len(hits)==1 else None
        if not hit or hit['body']!=(225 if band=='after' else 50):
            band = None
        # Do not classify mixed surface reports as either pure state.
        kind = kinds[0]['kind'] if len(kinds)==1 and kinds[0]['weight']>=.99 else None
        rows.append(dict(w,band=band,kind=kind,hit=hit,contacts=kinds,
                         above_stock_m=w['wheel_y_m']-hit['y'] if hit else None))
    return rows


def plan(mesh,aim,controls):
    """Select only original asphalt faces directly under the two measured lines."""
    _,pts,faces,materials = mesh
    origin,at = frame(aim)
    chosen = set()
    for rows in controls:
        inside = [w for w in rows if w['band']=='crest']
        require(covered(inside) and all(w['kind']==0 for w in rows if w['band']),
                'insufficient or mixed controls')
        for w in inside:
            h = w['hit']
            i = h['face']
            require(h['body']==50 and 0<=i<len(faces) and materials[i]==h['material']==3,
                    'unexpected original face')
            chosen.add(i)
    require(8<=len(chosen)<=80,'unexpected face budget')
    for i in chosen:
        require(len(set(faces[i]))==3,'degenerate face')
        for j in faces[i]:
            d,l = road.project(origin,at,pts[j])
            require(abs(d)<14 and abs(l)<8 and abs(pts[j][1]-origin[1])<2,
                    'triangle extends outside crest guard')
    return sorted(chosen)


def edits(field,raw,offset,indices,new):
    require(0<=new<5 and new!=3 and 8<=len(indices)<=80 and indices==sorted(set(indices)),
            'invalid face edit set')
    start = field['start']
    require(0<=start and start+4535==field['end']<=len(raw),'material span differs')
    result = []
    for i in indices:
        require(0<=i<4535 and raw[start+i]==3,'unexpected source material')
        result.append((offset+start+i,bytes([new])))
    return result


def covered(rows):
    counts = Counter(r['wheel'] for r in rows)
    return all(counts[i]>=2 for i in range(4))


def comparison(reference,trial,indices):
    """Pair within each band first. Never use response kind to choose matching samples."""
    sections = {}
    for band in BANDS:
        def eligible(rows):
            return [w for w in rows if w['band']==band and
                    (band!='crest' or w['hit']['face'] in indices)]
        left,right = eligible(reference),eligible(trial)
        pairs,_ = road.matched_pairs(left,right)
        delta = [p['wheel_delta_grade_corrected_m'] for p in pairs]
        measured = [p['visual'] for p in pairs]
        sections[band] = dict(reference=len(left),trial=len(right),pairs=pairs,
            sufficient=covered(measured),kind4_wheels=sorted({w['wheel'] for w in measured if w['kind']==4}),
            median_grade_delta_mm=statistics.median(delta)*1000 if delta else None)
    enough = all(row['sufficient'] for row in sections.values())
    clean = all(p['stock']['kind']==0 for row in sections.values() for p in row['pairs'])
    clean &= all(w['kind']==0 for w in trial if w['band'] in ('before','after'))
    # Require multiple samples per wheel, not a single mixed-wheel tick.
    response = [p['visual'] for p in sections['crest']['pairs'] if p['visual']['kind']==4]
    status = 'insufficient' if not enough else 'ambiguous'
    if enough and clean:
        if covered(response):
            status = 'localized_material_response'
        elif all(w['kind']==0 for w in trial if w['band']=='crest'):
            status = 'no_observed_switch'
    return dict(status=status,bands=sections,grade='serialized candidate at each measured XZ',
                registration_verified=False,height_support_verified=False)
