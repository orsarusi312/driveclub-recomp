#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only road ownership comparison plus a private Y-only visual preflight."""
import argparse
from functools import partial
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import contact_geometry
import crest_lift
import crest_section as crest
import inspect_crest
import road_resources
import run_vehicle_marker as vehicle
import run_world_star as runner
import wheel_fields
import world_star as world
import world_support
from prepare_resource_trace import digest
from track_import import require
from vehicle_body_lift import dc
from world_star import write_json

CREST_SHA = 'f192008c31c7f46e341fca55abf7eb03b9010afa910f0b250903573ed48af042'


def recorded(work):
    for path in work.glob('crest-*/evidence.zip'):
        if path.is_file() and digest(path)==CREST_SHA:
            with zipfile.ZipFile(path) as z:
                return {name:json.loads(z.read(name+'.json')) for name in
                        ('wheel-surfaces','run','world','patch','level','delta')}
    raise ValueError('verified work/crest-*/evidence.zip missing')


def resources(cmd,sources,prior,ground,root,samples):
    probes = contact_geometry.corridor(samples,ground['crest'])
    delta = prior['delta']
    main, = delta['main_only_havok']
    patch, = delta['patch_only_havok']
    records = {}
    for layer,rid in [('world',main),('patch',patch),('level',delta['road_data'])]:
        old, = [r for r in prior[layer] if r['id']==rid]
        def check(row,raw):
            require(row['id']==rid and hashlib.sha256(raw).hexdigest()==old['sha256'],
                    'changed road resource '+rid)
            stats = contact_geometry.analyze(raw,ground,prior['wheel-surfaces'],probes)
            require({k:r['hits'] for k,r in stats['regions'].items()}==old['float3_box_hits'],
                    'coordinate replay differs')
            return dict(sha256=old['sha256'],**stats)
        record, = road_resources.extract(cmd,*sources[layer],{rid},{},analyze=check)
        records[layer] = record['regions']
        write_json(root/(layer+'.json'),record)
    write_json(root/'comparison.json',dict(
        ordered_xyz_bytes_equal={k:records['world'][k]['ordered_xyz_sha256']==
                                 records['patch'][k]['ordered_xyz_sha256'] for k in ('crest','mixed')},
        native_contact_owner_verified=False,loaded_provider_verified=False))


def run(root,data):
    work = data/'work'
    prior = recorded(work)
    run,sign,_,selection = inspect_crest.baseline(work)
    base = work/'visual-recovery'
    pack = base/world.PACK
    tool = data/'out/dcmod.exe'
    deps = [base/'global.rpk',base/'worlds/canada_common.rpk']
    inputs = vehicle.read_inputs(work/vehicle.PAIR/'launch.cmd')
    def unchanged():
        require(run['inputs']==prior['run']['inputs']==runner.input_hashes(base,[pack,*deps])
                and run['tool']==prior['run']['dcmod']==digest(tool)
                and digest(inputs[0])==vehicle.BOOT_HASH and digest(inputs[2])==vehicle.PATCH_HASH,
                'stock packs, tool, image or patches differ')
    unchanged()
    write_json(root/'run.json',dict(crest_sha256=CREST_SHA,sign_sha256=inspect_crest.SIGN_SHA,
               commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True,
                      cwd=Path(__file__).resolve().parents[2]).strip(),game_launched=False,
               inputs=run['inputs'],native_physics_changed=False))
    try:
        write_json(root/'tyre-sites.json',wheel_fields.inspect(inputs[0],inputs[2]))
    except ValueError as exc:
        write_json(root/'tyre-sites.json',dict(unavailable=str(exc)[:256]))
    cmd = partial(dc,tool,vehicle.child_env(vehicle.CLANG64))
    scan,verify = runner.pack_tools(cmd,deps)
    verify(pack)
    report = scan(pack)
    rows = report['slots']
    by_name = {r['target']:r for r in rows}
    require(report['reported_slots']==report['scanned_slots']==len(rows)==len(by_name)==runner.SLOT_COUNT,
            'incomplete stock sharing report')
    draws = {t:world.decode(pack,by_name[t]) for t in (*crest_lift.TARGETS,crest.MIXED)}
    flags = ('--update',inputs[3],'--base',inputs[4])
    sources = dict(world=(pack,()),patch=('@'+selection['patch_pack'],flags),
                   level=('@data/leveldata/canada_road_circuit_02_n.rpk',flags))
    print('Checking mapped tyre fields and three pinned payloads...',flush=True)
    resources(cmd,sources,prior,dict(crest=draws[crest.GROUND],mixed=draws[crest.MIXED]),root,sign['samples'])
    patch = {r['id'] for r in world_support.inventory(cmd,*sources['patch'])}
    for t in crest_lift.TARGETS:
        ref, = [r for r in prior['wheel-surfaces']['sign_draws'] if r['target']==t]
        crest_lift.validate(by_name[t],rows,patch,ref)
    print('Testing one shared profile across the four visual draws...',flush=True)
    out = root/'private'/world.PACK
    readback = {}
    trial = crest_lift.stage(pack,out,rows,draws,sign['samples'],scan,verify,readback=readback)
    unchanged()
    write_json(root/'lift.json',trial)
    require(trial['staged'],'no common profile passed. See lift.json')
    section = root/'section'
    section.mkdir()
    model = crest.build(section,sign['samples'],sign['wheels'],*draws[crest.GROUND],
                        shift=trial['shift_m'],peak=trial['peak_m'])
    model.update(native_y_copy_staged=True,glb_installed=False,vehicle_response_measured=False)
    measured = {(w['sample'],w['wheel']):w for w in sign['wheels']}
    for row in model['sign_wheel_replay']:
        w = measured[row['sample'],row['wheel']]
        require(w['load_N']>0,'unloaded sign reference')
        row.update(reference_load_N=w['load_N'],reference_position=w['position'],visual_deltas_m={})
    for name in crest_lift.TARGETS:
        # Stage already checked unchanged spans, indices and binding identity.
        changed = readback[name]
        for row in model['sign_wheel_replay']:
            p = row['reference_position']
            row['visual_deltas_m'][name] = crest.height(*changed,p)-crest.height(*draws[name],p)
    write_json(root/'wheel-reference.json',model)
    require(all(abs(v-r['predicted_surface_delta_m'])<=.04 for r in model['sign_wheel_replay']
                for v in r['visual_deltas_m'].values()),'wheel-path mismatch exceeds 40 mm')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root',type=Path,required=True)
    data = parser.parse_args().data_root.resolve()
    root = Path(tempfile.mkdtemp(dir=data/'work',prefix='road-trial-'))
    ok = False
    try:
        run(root,data)
        ok = True
    except (ValueError,OSError,subprocess.SubprocessError,KeyError,zipfile.BadZipFile) as exc:
        write_json(root/'failure.json',dict(error=str(exc)[:512]))
        print('Stopped:',exc,file=sys.stderr)
    finally:
        archive = root/'evidence.zip'
        with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
            for f in sorted(root.glob('*.json')):
                z.write(f,f.name)
        print('Return:',archive,flush=True)
    if ok:
        print('Private visual preflight passed. Nothing installed. Native support remains unverified.')
    return 0 if ok else 1


if __name__=='__main__':
    sys.exit(main())
