#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline replay of world-star-jc13fmch. Optional marker-only launch after verification."""
import argparse
from functools import partial
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

import run_world_star as runner
import run_vehicle_marker as vehicle
import world_replay
import world_wire
import world_sign
from prepare_resource_trace import digest
from track_import import require
from vehicle_body_lift import dc
from world_star import PACK, write_json

CONTROL_SHA = '529488d1c143d199d94471fd4bb4cf112179ba5f70db4a14316595778cb25375'


def recorded(path):
    # Pin the actual control, including input hashes and the original tested rows.
    require(digest(path)==CONTROL_SHA,'expected the original world-star-jc13fmch evidence.zip')
    with zipfile.ZipFile(path) as archive:
        run,approach,previous = (json.loads(archive.read(n)) for n in
                                 ('run.json','control/approach.json','selection.json'))
    require(run['race']==vehicle.RACE and run['track_probe_source']=='player','control settings differ')
    return run,approach,previous


def replay(root, data_root, evidence, marker_exe=None, *, wire=False, sign=False, glb=None):
    run,approach,previous = recorded(evidence)
    samples = approach['samples']
    contacts = world_replay.contact_summary(approach)
    write_json(root/'replay.json',dict(control_sha256=CONTROL_SHA,control_commit=run['commit'],
               control_frames_through_m=approach['requests'][-1]['distance_m'],**contacts))
    print(f"Replaying {len(samples)} poses across {contacts['travel_m']:.1f} m offline.",flush=True)
    base = data_root/'work/visual-recovery'
    source = base/PACK
    deps = [base/'global.rpk',base/'worlds/canada_common.rpk']
    files = runner.input_hashes(base,[source,*deps])
    tool = data_root/'out/dcmod.exe'
    require(files==run['inputs'] and digest(tool)==run['tool'],'control pack, provider or dcmod hash mismatch')
    env = vehicle.child_env(vehicle.CLANG64)
    cmd = partial(dc,tool,env)
    scan,verify = runner.pack_tools(cmd,deps)
    verify(source)
    repo = Path(__file__).resolve().parents[2]
    commit = subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()
    write_json(root/'run.json',dict(run,commit=commit,control_reused=True,marker_requested=bool(marker_exe)))
    marker = root/'marker/mods'/PACK
    wire = wire or sign or glb is not None
    if wire or marker_exe:
        inputs = vehicle.read_inputs(data_root/'work'/vehicle.PAIR/'launch.cmd')
    if sign or glb is not None:
        model = world_sign.load(root,glb)
        choose = partial(world_sign.choose,cmd=cmd,inputs=inputs,model=model)
        row,aim,expected = runner.prepare(root,source,marker,samples,files,base,scan,verify,choose,
                                          stage=partial(world_sign.stage,model=model))
        shape = 'TC2000 lettering overhead' if sign else 'your custom GLB overhead'
    elif wire:
        choose = partial(world_wire.choose,cmd=cmd,inputs=inputs)
        row,aim,expected = runner.prepare(root,source,marker,samples,files,base,scan,verify,choose,
                                          stage=world_wire.stage)
        shape = 'a broad W overhead at the crest'
    else:
        choose = partial(world_replay.choose,previous=previous,passage=runner.passage)
        row,aim,expected = runner.prepare(root,source,marker,samples,files,base,scan,verify,choose)
        shape = {'hollow':'one large hollow diamond','diamonds':'two stacked solid diamonds'}[aim['shape']]
    print(f"Verified {row['target']} at {aim['distance_m']:.0f} m. Look for {shape}.",flush=True)
    if not marker_exe:
        print('Offline verification complete. No game launched.')
        return
    require(shutil.disk_usage(root).free>5*1024**3,'need 5 GiB free for isolated run')
    runner.verify_runtime(marker_exe,run['exe'])
    save = data_root/'work'/vehicle.SAVE/'user'
    # Carry across only the two settings files, never another mod or a live save.
    graphics = root/'graphics'
    graphics.mkdir()
    for name in ('global.rpk','stamp.txt'):
        shutil.copyfile(evidence.parent/'graphics'/name,graphics/name)
    with zipfile.ZipFile(evidence) as archive:
        require((graphics/'stamp.txt').read_bytes()==archive.read('graphics/stamp.txt'),
                'control graphics stamp differs')
    folder = root/'marker'
    local = folder/'runtime'
    local.mkdir()
    shutil.copyfile(marker_exe,local/vehicle.EXE)
    require(digest(local/vehicle.EXE)==run['exe'],'runtime copy mismatch')
    print('Launching ONLY the marker. Follow Forward until automatic exit.',flush=True)
    capture = partial(runner.capture,aim=aim,signature=aim.get('signature'))
    vehicle.launch(folder,local,inputs,save,vehicle.tree_hashes(save),expected,vehicle.CLANG64,
                   graphics,run['graphics'],pack_name=PACK,capture=capture)
    samples = runner.evidence(folder)
    result = runner.passage(samples,aim)
    if wire:
        result.update(world_wire.measure(samples))
        print(f"Measured wire crossing: {result['crossing_confirmed']}",flush=True)
    write_json(root/'passage.json',result)
    print(f"Passed planned coordinate: {result['passed_planned_coordinate']}. Review the images.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root',type=Path,required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--sign',action='store_true',help='install the original TC2000 sign on wire 628')
    mode.add_argument('--world-glb',type=Path,help='local Y-up metres, +Z front, centred at origin')
    mode.add_argument('--wire',action='store_true',help='bend only the existing wire 628 XYZ rows')
    parser.add_argument('--control',type=Path,required=True,help='original evidence.zip')
    parser.add_argument('--launch-marker',type=Path,metavar='EXE',help='opt in to one verified marker drive')
    opts = parser.parse_args()
    data = opts.data_root.resolve()
    root = Path(tempfile.mkdtemp(prefix='world-replay-',dir=data/'work'))
    print(f'Experiment directory: {root}',flush=True)
    try:
        replay(root,data,opts.control.resolve(),opts.launch_marker,wire=opts.wire,sign=opts.sign,glb=opts.world_glb)
    except (ValueError,KeyError,OSError,subprocess.SubprocessError) as error:
        write_json(root/'failure.json',dict(error=str(error)[:1024]))
        sys.exit(f'Replay stopped: {error}')
    finally:
        runner.bundle(root)
        if opts.wire or opts.sign or opts.world_glb:
            from world_frames import comparison
            comparison(root,sign=not opts.wire)


if __name__=='__main__':
    main()
