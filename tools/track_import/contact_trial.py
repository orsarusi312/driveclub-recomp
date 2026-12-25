#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""One isolated, material-only Forward patch pass using the existing AI captures."""
import argparse
from functools import partial
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

import crest_ai
import crest_collision as collision
import crest_contact as contact
import inspect_crest
import road_compare as road
from road_provider import PATCH_PACK
import run_vehicle_marker as vehicle
import run_world_star as runner
from prepare_resource_trace import digest
from track_import import require
from vehicle_body_lift import dc, read_at
from world_star import write_edits, write_json

REFERENCE = '348878d3884c882cf7f0c8f7536090df9700622d93db8d84b13301204c5c1534'


def controls(work):
    for archive in work.glob('road-compare-*/evidence.zip'):
        if archive.is_file() and digest(archive)==REFERENCE:
            break
    else:
        raise ValueError('four-draw archive missing from work/road-compare-*')
    with zipfile.ZipFile(archive) as z:
        run,body,provider,visual = (json.loads(z.read(k+'.json')) for k in
            ('run','patch-body','providers','visual/approach'))
    control = work/'road-compare-6nv_t5y4/evidence.zip'
    require(digest(control)==run['control']==crest_ai.CONTROL_SHA and run['override']==PATCH_PACK
            and run['race']==vehicle.RACE.replace('drive=none','drive=ai')
            and provider['traced_resource']==body['id']==collision.PATCH,'unexpected reference')
    with zipfile.ZipFile(control) as z:
        stock = json.loads(z.read('stock/approach.json'))
    return archive.parent,run,body,provider,stock,visual


def execute(command,*,cwd,env,stdout,stderr):
    # No frame readbacks or draw matching during the physics measurement.
    env.update(BB_TRACK_PROBE='1',BB_TRACK_PROBE_SOURCE='player',BB_TRACK_PROBE_CREST='1',
               BB_BENCHMARK=vehicle.RACE.replace('drive=none','drive=ai'))
    return subprocess.run(command,cwd=cwd,env=env,stdout=stdout,stderr=stderr)


def validate_copy(original,changed,field,faces,new):
    require(len(original)==len(changed),'physics size changed')
    expected = bytearray(original)
    for at,value in contact.edits(field,original,0,faces,new):
        expected[at] = value[0]
    require(changed==expected,'unexpected serialized change')
    info,_,_,materials = collision.decode(changed)
    require(all(materials[i]==new for i in faces),'assignment readback failed')
    return info


def trial(root,data):
    work = data/'work'
    ref,run,body,provider,stock,visual = controls(work)
    source = ref/'private'/PATCH_PACK
    exe = ref/'visual/runtime'/vehicle.EXE
    runner.verify_runtime(exe,run['exe'])
    tool = data/'out/dcmod.exe'
    sign = inspect_crest.baseline(work)[0]
    require(digest(tool)==sign['tool'] and digest(source)==run['visual'],'dcmod or staged patch differs')
    inputs = vehicle.read_inputs(work/vehicle.PAIR/'launch.cmd')
    cmd = partial(dc,tool,vehicle.child_env(vehicle.CLANG64))
    _,verify = runner.pack_tools(cmd,[])
    verify(source)
    offset,size = provider['offset'],provider['size']
    raw = read_at(source,offset,size)
    require(hashlib.sha256(raw).hexdigest()==body['sha256'] and
            collision.trace_span(source,cmd,raw,collision.PATCH)==offset,'patch physics mismatch')
    mesh = collision.decode(raw)
    require(mesh[0]['arrays']==body['arrays'],'subpart layout changed')
    reader,tables = contact.inspect_tables(raw)
    aim = run['aim']
    telemetry = contact.split_telemetry(stock,visual)
    unloaded = [(121,i) for i in (0,2) if not telemetry[f'121/{i}']['contact_eligible']]
    visual_route = collision.route_predictions(reader,raw,visual,geometry_only=unloaded)
    split = {k:v for k,v in visual_route['hits'].items() if k.startswith('121/')}
    write_json(root/'materials.json',dict(tables=tables,visual_split=split,
        split_telemetry=telemetry,geometry_only=visual_route.get('geometry_only',{}),
        stock_split={k:v for k,v in body['route']['hits'].items() if k.startswith('120/')},
        arrays=body['arrays'],chain=body['chain']))
    before = contact.observations(stock,body['route'],aim)
    base = contact.observations(visual,visual_route,aim)
    write_json(root/'stock.json',before)
    write_json(root/'visual.json',base)
    write_json(root/'projection.json',dict(
        raw_grade='original serialized triangles',windows_m=[[-50,-16],[-7,7],[31,50]],
        stock_loaded=body['route']['loaded'],visual_loaded=visual_route['loaded'],
        visual_skipped=visual_route['skipped']))
    faces = contact.plan(mesh,aim,[before,base])
    baseline = contact.comparison(before,base,faces)
    write_json(root/'baseline.json',baseline)
    require(baseline['status']=='no_observed_switch','extended baseline incomplete or inconsistent')
    new = contact.choose_material(tables,body['route'],visual_route,telemetry)
    field = body['arrays']['materialIndices']
    edits = contact.edits(field,raw,offset,faces,new)
    plan = dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True,
                    cwd=Path(__file__).resolve().parents[2]).strip(),
                reference=REFERENCE,stock=run['control'],exe=run['exe'],race=run['race'],
                patch=PATCH_PACK,source=run['visual'],resource=collision.PATCH,offset=offset,
                storage=53,old=3,new=new,material_key=tables[50]['userData'][new],
                filter_info=tables[50]['filterInfo'][new],faces=faces,file_offsets=[p for p,_ in edits],
                geometry_changed=False,aim=aim)
    write_json(root/'plan.json',plan)
    require(shutil.disk_usage(root).free>source.stat().st_size+6*1024**3,'insufficient space')
    folder = root/'contact'
    pack = folder/'mods'/PATCH_PACK
    write_edits(source,pack,edits)
    verify(pack)
    updated = read_at(pack,offset,size)
    info = validate_copy(raw,updated,field,faces,new)
    require(collision.trace_span(pack,cmd,updated,collision.PATCH)==offset,'changed physics span')
    plan.update(staged=digest(pack),arrays=info['arrays'])
    write_json(root/'plan.json',plan)

    runtime = folder/'runtime'
    runtime.mkdir()
    shutil.copyfile(exe,runtime/vehicle.EXE)
    runner.verify_runtime(runtime/vehicle.EXE,run['exe'])
    graphics = root/'graphics'
    graphics.mkdir()
    for name in ('global.rpk','stamp.txt'):
        shutil.copyfile(ref/'graphics'/name,graphics/name)
    save = work/vehicle.SAVE/'user'
    hashes = vehicle.tree_hashes(save)
    trace = f"rpk-trace-v1\n/app0/{PATCH_PACK}\n{collision.PATCH} {offset} {size}\n"
    (folder/'trace.txt').write_bytes(trace.encode('ascii'))
    require(digest(source)==run['visual'],'visual baseline changed')
    print(f'Preflight passed. {len(faces)} face assignments, 3 -> {new}. One AI pass. Leave controls untouched.',flush=True)
    vehicle.launch(folder,runtime,inputs,save,hashes,plan['staged'],vehicle.CLANG64,
                   graphics,run['graphics'],pack_name=PATCH_PACK,capture=execute)
    lines = (folder/'reads.txt').read_text(encoding='utf8').splitlines()
    coverage = collision.read_coverage(lines,info,offset,collision.PATCH)
    write_json(root/'patch-read.json',coverage)
    active,status = runner.racing_data(folder)
    write_json(folder/'approach.json',active)
    log = (folder/'stdout.log').read_text(encoding='utf8',errors='replace')
    require(status['player_confirmed'] and active['samples'] and
            'TrackProbePath: crest_interval_ms=40' in log and
            any(' drive=ai ' in l for l in log.splitlines() if l.startswith('Benchmark: result ')),
            'missing AI crest telemetry')
    require(coverage['header_verified'] and coverage['fields']['materialIndices']['observed']==4535,
            'missing patch material read coverage')
    # Use only the original grade and original face labels for all three records.
    active_route = collision.route_predictions(reader,raw,active)
    rows = contact.observations(active,active_route,aim)
    # The original projections identify the counterfactual face. Record the
    # actual staged material separately to avoid reporting stock as edited.
    for row in rows:
        hit = row['hit']
        if hit:
            hit['staged_material'] = (new if hit['body']==50 and hit['face'] in faces
                                      else hit['material'])
    write_json(root/'challenge.json',rows)
    result = dict(versus_visual=contact.comparison(base,rows,faces),
                  versus_stock=contact.comparison(before,rows,faces))
    states = {v['status'] for v in result.values()}
    result['status'] = states.pop() if len(states)==1 else 'inconclusive'
    write_json(root/'measurement.json',result)
    print('Contact assignment result:',result['status'],flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root',type=Path,required=True)
    parser.add_argument('--environment',type=Path,required=True)
    opts = parser.parse_args()
    data = opts.data_root.resolve()
    root = Path(tempfile.mkdtemp(dir=data/'work',prefix='road-contact-'))
    print('Working directory:',root,flush=True)
    try:
        shutil.copyfile(opts.environment,root/'environment.json')
        trial(root,data)
        return 0
    except (ValueError,OSError,LookupError,subprocess.SubprocessError,zipfile.BadZipFile) as exc:
        message = f'missing required field {exc}' if isinstance(exc,KeyError) else str(exc)
        stage = ('runtime' if (root/'contact/stdout.log').exists() else
                 'staging' if (root/'plan.json').exists() else 'preflight')
        write_json(root/'failure.json',dict(error=message[:512],stage=stage,
                                           exception=type(exc).__name__))
        print(f'Stopped during {stage}:',message,file=sys.stderr)
        return 1
    finally:
        road.archive(root,labels=('contact',))
        print('Evidence SHA256:',digest(root/'evidence.zip'))


if __name__=='__main__':
    sys.exit(main())
