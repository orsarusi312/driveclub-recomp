# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only Forward evidence. No geometry or physics resource is installed here."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

from prepare_resource_trace import digest
from track_import import require
from world_frames import WIRE_SHA
import world_star as world
import world_wire as wire

PHYSICS = {'havok','rigid_body_bindings','solids','road_data','road_system','road_network',
           'road_region_volume','dem','dem_tile'}
RELATED = PHYSICS | {'world','scene_object','scene','level_data','mesh','hierarchy'}


def inventory(cmd, spec, flags):
    # dcmod emits a complete dependency table even with a single ID filter.
    # Keep one small resource transient, never package payloads or source paths.
    listing = cmd('rpk','list',spec,*flags)
    choices = [(int(n),rid) for rid,n in re.findall(
        r'^\S+\s+([0-9a-f]{16})\s+(\d+)\s',listing,re.M) if 0<int(n)<=65536]
    require(choices,'no small manifest anchor')
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/'meta'
        cmd('rpk','extract',spec,'id:'+min(choices)[1],'-o',path,*flags)
        resources = json.loads((path/'pack.json').read_text(encoding='utf-8'))['resources']
    require(sum('file' in r for r in resources)==1,'nonunique manifest anchor')
    return resources


def dependencies(packs, focus):
    index = defaultdict(list)
    report = dict(counts={},direct_edge_counts={},examples=[],ambiguous_edges=0,
                  unresolved_from_physics=0,native_contact_owner_verified=False)
    for pack,resources in packs.items():
        report['counts'][pack] = Counter(r['type'] for r in resources if r['type'] in RELATED)
        for r in resources:
            index[r['id']].append((pack,r))
    counts = Counter()
    examples = defaultdict(list)
    for pack,resources in packs.items():
        for r in resources:
            if r['type'] not in RELATED:
                continue
            for rid in r['deps']:
                targets = index.get(rid,[])
                if not targets:
                    report['unresolved_from_physics'] += int(r['type'] in PHYSICS)
                    continue
                if len(targets)!=1:
                    report['ambiguous_edges'] += 1
                    continue
                other,t = targets[0]
                if t['type'] not in RELATED or not {r['type'],t['type']}&PHYSICS:
                    continue
                key = f"{pack}/{r['type']} -> {other}/{t['type']}"
                counts[key]+=1
                if len(examples[key])<3 or r['id'] in focus or rid in focus:
                    examples[key].append(dict(source=r['id'],destination=rid,
                        source_name=next(iter(r['names']),'')[:96],destination_name=next(iter(t['names']),'')[:96]))
    report.update(direct_edge_counts=counts,examples=dict(examples))
    return report


def contacts(data):
    # Pinned W run. The one kind-4 sample and the two bracketing the crest.
    chosen = []
    for w in data['wheels']:
        if w['sample'] in (19,27,28):
            values = [s for s in data['weighted_contacts'] if (s['sample'],s['wheel'])==
                      (w['sample'],w['wheel'])]
            chosen.append(dict(w,contacts=values))
    return chosen


def vertical_gaps(points, faces, position):
    """Signed wheel Y minus triangle Y at wheel XZ. Stored coordinates only."""
    x,y,z = position
    for j,f in enumerate(faces):
        a,b,c = (points[i] for i in f)
        dx,dz,ex,ez = b[0]-a[0],b[2]-a[2],c[0]-a[0],c[2]-a[2]
        det = dx*ez-ex*dz
        if abs(det)<1e-7:
            continue
        u = ((x-a[0])*ez-(z-a[2])*ex)/det
        v = ((z-a[2])*dx-(x-a[0])*dz)/det
        if min(u,v,1-u-v) >= -1e-6:
            gap = y-(a[1]+u*(b[1]-a[1])+v*(c[1]-a[1]))
            if abs(gap)<=1:
                yield dict(face=j,wheel_minus_visual_y=gap)


def compare_heights(pack, rows, wheels):
    matches = []
    for row in rows:
        box = row['vertex_bounds']
        if row['skinned'] or row['position_half_float'] or not box or not row['draw_table_found']:
            continue
        lo,hi = box
        near = [w for w in wheels if all(a-d<=b<=c+d for a,b,c,d in zip(lo,w['position'],hi,(0,1,0)))]
        if near and row['triangles']<=32768:
            matches.append((row,near))
    hits,errors = [],[]
    for row,near in sorted(matches,key=lambda item:item[0]['triangles'])[:32]:
        try:
            points,faces = world.decode(pack,row)
        except ValueError as exc:
            errors.append([row['target'],str(exc)])
            continue
        for w in near:
            closest = min(vertical_gaps(points,faces,w['position']),
                          key=lambda t:abs(t['wheel_minus_visual_y']),default=None)
            if closest:
                hits.append(dict(target=row['target'],sample=w['sample'],wheel=w['wheel'],
                                 scenes=[r['id'] for r in row['local_resource_consumers']],**closest))
    return dict(wheels=wheels,box_candidates=len(matches),tested=min(32,len(matches)),errors=errors,
                visual_proximity_only=hits,transform_verified=False)


def larger_slots(rows):
    """Larger static candidates under the same scene dependency, without ranking by name."""
    result = []
    for r in rows:
        if r['vertices']<=152 or r['triangles']<=222 or world.eligible(r,'diamonds') or not any(
                c['id']==wire.SCENE for c in r['local_resource_consumers']):
            continue
        vb,ib = r['position_buffer'],r['index_buffer']
        # Preliminary inventory, not a substitute for the full native staging checks.
        if any(p is not r and (
            ((p['position_buffer']==vb or vb in p['relocation_buffers']) and
             (p['position_buffer']!=vb or not (p['vertex_last']<r['vertex_first'] or
                                              r['vertex_last']<p['vertex_first']))) or
            (p['index_buffer']==ib and p['index_first']<r['index_first']+r['index_count'] and
             r['index_first']<p['index_first']+p['index_count'])) for p in rows):
            continue
        result.append({key:r[key] for key in ('target','vertices','triangles','vertex_bounds',
                                             'position_buffer','index_buffer','position_stride')})
    return result


def capacity(rows):
    result = larger_slots(rows)
    return dict(same_scene_disjoint_larger=len(result),visibility_verified=False,
                largest=sorted(result,key=lambda r:-r['triangles'])[:8])


def inspect(pack, rows, report, cmd, inputs, patch):
    result = dict(capacity=capacity(rows),errors=[])
    focus = {wire.SCENE,wire.TARGET[:16],'00149435813843cd'}
    for folder in report.parent.parent.glob('world-replay-*'):
        archive = folder/'evidence.zip'
        if archive.is_file() and digest(archive)==WIRE_SHA:
            with zipfile.ZipFile(archive) as z:
                data = json.loads(z.read('marker/approach.json'))
            result['wire_reference'] = compare_heights(pack,rows,contacts(data))
            for hit in result['wire_reference']['visual_proximity_only']:
                focus.update(hit['scenes'])
                focus.add(hit['target'][:16])
            break
    if 'wire_reference' not in result:
        result['errors'].append('verified W archive unavailable')
    paths = ('--update',inputs[3],'--base',inputs[4])
    packs = {}
    for key,path in [('world',pack),('patch','@'+patch),('common',pack.parent/'canada_common.rpk'),
                     ('level','@data/leveldata/canada_road_circuit_02_n.rpk')]:
        try:
            packs[key] = inventory(cmd,path,paths if isinstance(path,str) else ())
        except (ValueError,OSError,subprocess.SubprocessError,KeyError) as exc:
            result['errors'].append(f'{key}: {str(exc)[:200]}')
    result['dependencies'] = dependencies(packs,focus)
    world.write_json(report,result)
