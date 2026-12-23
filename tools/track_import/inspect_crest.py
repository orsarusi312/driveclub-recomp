#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Inspect the Forward collision candidates and build a private offline test section."""
import argparse
from functools import partial
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import crest_section as crest
import road_resources
import run_vehicle_marker as vehicle
import run_world_star as runner
import world_replay
import world_star
import world_support
from prepare_resource_trace import digest
from track_import import require
from track_package import TrackPackage
from vehicle_body_lift import dc
from world_star import write_json

SIGN_SHA = '42946deb781a28918592083b330538a864bc6340b06b18f15f9fec6895a9545a'


def baseline(work):
    for path in work.glob('world-replay-*/evidence.zip'):
        if path.is_file() and digest(path)==SIGN_SHA:
            with zipfile.ZipFile(path) as z:
                return tuple(json.loads(z.read(k+'.json')) for k in
                             ('run','marker/approach','support','selection'))
    raise ValueError('verified TC2000 evidence.zip missing from work/world-replay-*')


def lift_trial(row,rows,points,faces,samples):
    """Simulate a position-only edit in RAM. Quantify under-resolved LODs and peer conflicts."""
    at = crest.alignment(samples)
    origin = at(0)
    forward,right = (tuple(x-y for x,y in zip(p,origin)) for p in (at(1),at(0,1)))
    shifted = dict(points)
    changed = set()
    high = max(p[1] for p in points.values())
    for v in {v for f in faces for v in f}:
        x,y,z = points[v]
        dx,dz = x-origin[0],z-origin[2]
        d,l = (dx*u[0]+dz*u[2] for u in (forward,right))
        if abs(d)<crest.HALF and abs(l)<crest.WIDTH/2 and abs(y-(origin[1]-.34+.04*d))<1:
            shifted[v] = (x,y+crest.rise(d),z)
            changed.add(v)
    vb = row['position_buffer']
    conflicts = [r['target'] for r in rows if r['target']!=row['target'] and
                 (vb==r['position_buffer'] or vb in r['relocation_buffers']) and changed and
                 (r['position_buffer']!=vb or any(r['vertex_first']<=v<=r['vertex_last'] for v in changed))]
    residuals = []
    for d in range(-16,17,2):
        for lateral in (-.85,0,.85):
            x,y,z = at(d,lateral)
            query = (x,y-.34+.04*d,z)
            try:
                dy = crest.height(shifted,faces,query)-crest.height(points,faces,query)
                residuals.append(abs(dy-crest.rise(d)))
            except ValueError:
                continue
    return dict(rows_in_footprint=len(changed),range_conflicts=conflicts,
                above_stored_y=sum(shifted[v][1]>high for v in changed),
                stations_tested=51,unresolved=51-len(residuals),
                max_resolved_error_m=max(residuals,default=None))


def projections(pack,rows,reference,approach):
    """Re-identify actual face vertices at wheel XZ. Exclude loose AABB-only hits."""
    hits = reference['visual_proximity_only']
    anchors,draws = {},[]
    wheels = world_support.contacts(approach)
    for target in (crest.MIXED,crest.GROUND,*crest.LODS):
        row, = [r for r in rows if r['target']==target]
        require(not row['skinned'] and not row['position_half_float'] and row['draw_table_found']
                and row['triangles']<=32768,'unexpected surface layout')
        points,faces = world_star.decode(pack,row)
        prior = [h for h in hits if h['target']==target]
        require(len(prior)==(4 if target==crest.MIXED else 8),'W reference differs')
        original = {(w['sample'],w['wheel']):w for w in reference['wheels']}
        for h in prior:
            w = original[h['sample'],h['wheel']]
            face = h['face']
            require(0<=face<len(faces),'missing reference face')
            check = list(world_support.vertical_gaps(points,[faces[face]],w['position']))
            require(len(check)==1 and abs(check[0]['wheel_minus_visual_y']-
                    h['wheel_minus_visual_y'])<1e-5,'W grade replay differs')
        relevant = {w['sample'] for w in prior}
        ids = {w['face'] for w in prior}
        sign = []
        for w in wheels:
            if w['sample'] not in relevant:
                continue
            nearest = min(world_support.vertical_gaps(points,faces,w['position']),
                          key=lambda h:abs(h['wheel_minus_visual_y']),default=None)
            if nearest:
                ids.add(nearest['face'])
            sign.append(dict(sample=w['sample'],wheel=w['wheel'],position=w['position'],
                             load_N=w['load_N'],contacts=w['contacts'],nearest=nearest))
        require(all(0<=i<len(faces) for i in ids),'invalid reference triangle')
        anchors[target] = {i:tuple(points[v] for v in faces[i]) for i in sorted(ids)}
        draws.append(dict(target=target,sign=sign,anchor_faces=sorted(ids),**{k:row[k] for k in
            ('local_resource_consumers','position_buffer','index_buffer','vertex_bounds',
             'vertex_first','vertex_last','index_first','index_count','triangles','vertices','blockers')}))
        if target!=crest.MIXED:
            draws[-1]['position_only_trial'] = lift_trial(row,rows,points,faces,approach['samples'])
        if target==crest.GROUND:
            ground = points,faces
    return anchors,draws,ground


def capacity(slots,tiles,patch_ids):
    """Necessary conditions only. No material, transform or draw ownership implied."""
    candidates = []
    for slot in slots:
        target = slot['target']
        result = dict(slot)
        result['update_overlap'] = bool({slot['position_buffer'],slot['index_buffer'],target[:16]} & patch_ids)
        result['tiles'] = {}
        for tile in tiles:
            if tile['role']!='visual':
                continue
            n = len(tile['positions'])
            extra = slot['triangles']-len(tile['indices'])//3
            fit = extra>=0 and extra%2==0 and n+extra//2<=slot['vertices']<=3*slot['triangles']
            low,high = slot['vertex_bounds']
            contained = all(all(a<=x<=b for a,x,b in zip(low,p,high)) for p in tile['positions'])
            result['tiles'][tile['id']] = dict(counts_fit=fit,stored_bounds_contain=contained)
        candidates.append(result)
    def compatible(c):
        return (not c['update_overlap'] and all(t['counts_fit'] for t in c['tiles'].values()))
    choices = {t['id']:[c['target'] for c in candidates if compatible(c)
               and c['tiles'][t['id']]['stored_bounds_contain']] for t in tiles if t['role']=='visual'}
    a,b = choices.values()
    return dict(candidates=candidates,counts_fit_both=sum(map(compatible,candidates)),
                preliminary=choices,distinct_pairs=len(a)*len(b)-len(set(a)&set(b)),
                placement_verified=False,selected=None)


def investigate(root,data):
    run,approach,support,selection = baseline(data/'work')
    base = data/'work/visual-recovery'
    pack = base/world_star.PACK
    deps = [base/'global.rpk',base/'worlds/canada_common.rpk']
    tool = data/'out/dcmod.exe'
    def verify_inputs():
        require(runner.input_hashes(base,[pack,*deps])==run['inputs'] and digest(tool)==run['tool'],
                'TC2000 stock inputs or dcmod differ')
    verify_inputs()
    cmd = partial(dc,tool,vehicle.child_env(vehicle.CLANG64))
    scan,verify = runner.pack_tools(cmd,deps)
    info = dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True,
                cwd=Path(__file__).resolve().parents[2]).strip(),sign_sha256=SIGN_SHA,
                sign_commit=run['commit'],inputs=run['inputs'],dcmod=run['tool'],
                sign_contacts=world_replay.contact_summary(approach),game_launched=False,
                native_owner_verified=False)
    write_json(root/'run.json',info)
    verify(pack)
    report = scan(pack)
    rows = report['slots']
    require(report['reported_slots']==report['scanned_slots']==len(rows)==runner.SLOT_COUNT
            and len(set(r['target'] for r in rows))==len(rows),'incomplete Forward scan')
    anchors,draws,ground = projections(pack,rows,support['wire_reference'],approach)
    write_json(root/'wheel-surfaces.json',dict(sign_draws=draws,
               wire_wheels=support['wire_reference']['wheels'],transform_verified=False))
    errors = []
    try:
        section = root/'section'
        section.mkdir()
        ramp = crest.build(section,approach['samples'],approach['wheels'],*ground)
        write_json(root/'rise.json',ramp)
    except ValueError as exc:
        errors.append('offline grade: '+str(exc))
    inputs = vehicle.read_inputs(data/'work'/vehicle.PAIR/'launch.cmd')
    flags = ('--update',inputs[3],'--base',inputs[4])
    sources = dict(world=(pack,()),patch=('@'+selection['patch_pack'],flags),
                   level=('@data/leveldata/canada_road_circuit_02_n.rpk',flags),common=(deps[1],()))
    packs = {k:world_support.inventory(cmd,*args) for k,args in sources.items()}
    slots = world_support.larger_slots(rows)
    require(len(slots)==support['capacity']['same_scene_disjoint_larger']==149,
            'stock allocation inventory differs')
    patch_ids = {r['id'] for r in packs['patch']}
    if not errors:
        with TrackPackage(section/'crest.json') as road:
            result = capacity(slots,road.tiles,patch_ids)
            result['surface_checks'] = capacity([r for r in draws if r['target']!=crest.MIXED],
                                                road.tiles,patch_ids)['candidates']
            for item in result['surface_checks']:
                item.pop('sign')
                item.pop('position_only_trial')
            write_json(root/'capacity.json',result)
    else:
        write_json(root/'capacity.json',dict(candidates=slots,selected=None))
    selected,delta = road_resources.targets(packs)
    write_json(root/'delta.json',delta)
    for layer,ids in selected.items():
        try:
            records = road_resources.extract(cmd,*sources[layer],ids,anchors)
            write_json(root/(layer+'.json'),records)
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            errors.append(layer+': '+str(exc)[:256])
    verify_inputs()
    require(not errors,' / '.join(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root',required=True,type=Path)
    data = parser.parse_args().data_root.resolve()
    root = Path(tempfile.mkdtemp(dir=data/'work',prefix='crest-'))
    print('Private working directory:',root,flush=True)
    ok = False
    try:
        investigate(root,data)
        ok = True
    except (ValueError,KeyError,OSError,subprocess.SubprocessError,zipfile.BadZipFile) as exc:
        write_json(root/'failure.json',dict(error=str(exc)[:512]))
        print('Crest check stopped:',exc,file=sys.stderr)
    finally:
        evidence = root/'evidence.zip'
        with zipfile.ZipFile(evidence,'x',zipfile.ZIP_DEFLATED) as z:
            for f in sorted(root.glob('*.json')):
                z.write(f,f.name)
        print('Return:',evidence)
    if ok:
        print('Offline section validated. No game, mod installation or native physics change.')
    return 0 if ok else 1


if __name__=='__main__':
    sys.exit(main())
