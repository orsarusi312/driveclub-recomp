#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""One stock approach and one conditional scenery comparison with player telemetry."""
import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib

import run_vehicle_marker as vehicle
import world_star as world
from prepare_resource_trace import digest
from track_import import require
from vehicle_body_lift import dc
from vehicle_marker import check_loader
from world_star import PACK, write_json

SLOT_COUNT = 2641
PLAYER_SOURCE = 'TrackProbePath: source=player schema=1'
PLAYER_INSTALLED = "Runtime: telemetry: reading the player's car every frame"
WHEEL = re.compile(r'TrackProbe: sample=(\d+) wheel=(\d) position=([-0-9.,]+) load_N=([-0-9.]+)')
POSE = re.compile(r'TrackProbe: sample=(\d+) epoch=(\d+) us=(\d+) .*?pose_valid=1 center=([-0-9.,]+) heading_rad=([-0-9.]+)')
SURFACE = re.compile(r'TrackProbe: sample=(\d+) wheel=(\d) surface_slot=(\d).*?weight_valid=1 weight=([-0-9.]+) valid=1 kind=(-?\d+) grip_28=([-0-9.]+) grip_30=([-0-9.]+)')


def pose(line):
    m = POSE.search(line)
    if m:
        xyz = list(map(float,m[4].split(',')))
        if len(xyz) == 3 and all(math.isfinite(c) and abs(c)<100000 for c in xyz):
            return dict(sample=int(m[1]), epoch=int(m[2]), us=int(m[3]), center=xyz,
                        heading_rad=float(m[5]))


def png(raw):
    # vk_presenter.cpp DumpRaw("output") copies the same RGBA8 frame as SaveScreenshot.
    match = re.fullmatch(r'output_(\d+)_(\d+)x(\d+).raw',raw.name)
    require(match, 'unexpected frame filename')
    i,w,h = map(int,match.groups())
    require(0 < w <= 8192 and 0 < h <= 8192 and raw.stat().st_size == 4*w*h, 'invalid frame size')
    def chunk(tag,payload):
        return struct.pack('>I',len(payload))+tag+payload+struct.pack('>I',zlib.crc32(tag+payload))
    image = bytearray()
    with raw.open('rb') as f:
        for _ in range(h):
            rgba = f.read(w*4)
            rgb = bytearray(w*3)
            for c in range(3):
                rgb[c::3] = rgba[c::4]
            image.append(0)
            image.extend(rgb)
    dest = raw.with_suffix('.png')
    with dest.open('xb') as f:
        f.write(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',w,h,8,2,0,0,0))+
                chunk(b'IDAT',zlib.compress(image,2))+chunk(b'IEND',b''))
    return i,dest.name


def capture(command, *, cwd, env, stdout, stderr, aim=None, signature=None, road_draws=None, trace_physics=False, road_pair=None):
    """At most 18 requests for presented game frames, driven by fresh physics samples."""
    folder = cwd.parent
    frames = folder/'frames'
    frames.mkdir()
    trigger = frames/'next'
    if not trace_physics:
        env.pop('BB_RPK_TRACE_FILE',None)
    env.update(BB_TRACK_PROBE='1', BB_TRACK_PROBE_SOURCE='player',
               BB_FRAME_DUMP_TRIGGER=str(trigger), BB_DUMP_DIR=str(frames))
    probe = folder/'wire.trigger'
    if signature:
        env.update(BB_MESH_PROBE=signature,BB_MESH_PROBE_TRIGGER=str(probe))
    if road_pair:
        require(road_draws and all(road_pair),'missing paired road specs')
        env['BB_ROAD_REFERENCE'],env['BB_ROAD_ANCHOR'] = road_pair
    if road_draws:
        require(not signature and aim,'conflicting probe or missing crest aim')
        env.update(BB_BENCHMARK=vehicle.RACE.replace('drive=none','drive=ai'),BB_TRACK_PROBE_CREST='1',
                   BB_ROAD_DRAW=road_draws,BB_MESH_PROBE_TRIGGER=str(probe))
    else:
        print(f'{folder.name}: follow the road from the start. Frames are captured automatically.',flush=True)
    racing = False
    previous = None
    distance, last = 0., -12.
    requested = []
    with subprocess.Popen(command,cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=stderr) as process:
        for raw in process.stdout:
            stdout.write(raw)
            line = raw.decode('utf-8','replace')
            if 'Benchmark: racing at ' in line:
                racing = True
            if not racing or len(requested) >= 18:
                continue
            sample = pose(line)
            if not sample:
                continue
            if previous:
                distance += math.dist(previous,sample['center'])
            previous = sample['center']
            # The replay can select a landmark well beyond the original frame window.
            in_range = (distance <= 290 if aim is None else
                        abs(distance-aim['distance_m']) <= 150 and math.dist(previous,aim['center']) <= 120)
            if in_range and distance-last >= (10 if aim else 12) and not trigger.exists():
                if (signature or road_draws) and not requested:
                    probe.touch(exist_ok=False)
                trigger.touch(exist_ok=False)
                requested.append(dict(sample=sample['sample'],distance_m=distance))
                last = distance
    write_json(folder/'requests.json', requested)
    return process


def telemetry(log, valid):
    """Separate installation, callback reachability, player lookup and sample quality."""
    snapshots = {}
    for phase,fields in re.findall(r'TrackProbePath: phase=(racing|done) ([^\r\n]+)',log):
        snapshots[phase] = {k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',fields)}
    start = snapshots.get('racing',{})
    counts = {k:v-start.get(k,0) for k,v in snapshots.get('done',{}).items()}
    race = log.partition('Benchmark: racing at ')[2]
    def complete(keys):
        return all(k in start and k in counts and counts[k]>=0 for k in keys)

    def ffb():
        if not complete(('ffb_calls','ffb_caller','ffb_active')):
            return 'unknown'
        if not counts['ffb_calls']:
            return 'no FFB callback during race'
        if not counts['ffb_caller']:
            return 'no matching FFB caller during race'
        if not counts['ffb_active']:
            return 'matching FFB caller without active input'
        return 'matching FFB caller with active input'

    def reason():
        if PLAYER_SOURCE not in log:
            return 'player source unconfirmed (build, environment or initialization)'
        if PLAYER_INSTALLED not in log:
            return 'player hook installation unconfirmed (check pad open and telemetry messages)'
        if valid:
            return 'valid racing poses'
        if 'TrackProbe: sample_limit=' in log:
            return 'sample budget exhausted'
        if 'pose_valid=0' in race:
            return 'invalid wheel position, load or axle direction'
        if not complete(('player_calls','player_zero','ready')):
            return 'incomplete callback evidence'
        if not counts['player_calls']:
            return 'no player callback during race'
        if not counts['player_zero']:
            return 'no local player zero during race'
        if not counts['ready']:
            stops = [k for k in ('no_manager','no_slot','no_controller','no_driver','not_driving',
                     'no_interface','no_state','no_setup','no_drive') if counts.get(k)]
            return 'player lookup stopped at ' + (', '.join(stops) or 'unknown stage')
        return 'player ready but no pose lines (check busy, budget and log)'
    return dict(reason=reason(), ffb_coverage=ffb(), valid_racing_poses=valid, invalid_racing_poses=race.count('pose_valid=0'),
                invalid_wheels=race.count('invalid_position_or_load=1'), snapshots=snapshots,
                racing_counts=counts, player_confirmed=PLAYER_SOURCE in log and PLAYER_INSTALLED in log)


def racing_data(folder):
    log = (folder/'stdout.log').read_text(encoding='utf-8',errors='replace')
    samples, surfaces, wheels = [], [], []
    for line in log.partition('Benchmark: racing at ')[2].splitlines():
        sample = pose(line)
        if sample:
            samples.append(sample)
        wheel = WHEEL.search(line)
        if wheel:
            wheels.append(dict(sample=int(wheel[1]),wheel=int(wheel[2]),
                               position=list(map(float,wheel[3].split(','))),load_N=float(wheel[4])))
        m = SURFACE.search(line)
        if m and float(m[4]) > 0:
            surfaces.append(dict(sample=int(m[1]),wheel=int(m[2]),slot=int(m[3]),weight=float(m[4]),
                                 kind=int(m[5]),grip_28=float(m[6]),grip_30=float(m[7])))
    status = telemetry(log,len(samples))
    write_json(folder/'telemetry.json',status)
    print(f"{folder.name}: {status['reason']}, poses={len(samples)}, wheels={len(wheels)}, "
          f"weighted contacts={len(surfaces)}",flush=True)
    return dict(samples=samples,wheels=wheels,weighted_contacts=surfaces),status


def evidence(folder):
    data,status = racing_data(folder)
    samples = data['samples']
    requests = json.loads((folder/'requests.json').read_text())
    for raw in sorted((folder/'frames').glob('output_*.raw')):
        i,name = png(raw)
        require(i < len(requests), 'unpaired frame index')
        requests[i]['image'] = name
    write_json(folder/'approach.json',dict(data,requests=requests))
    require(samples and status['player_confirmed'], status['reason']+'; see telemetry.json and stdout.log')
    require(sum('image' in r for r in requests) >= 4, 'insufficient presented frames; preserve approach.json')
    return samples


def passage(samples, aim):
    # Signed displacement along the control direction. This measures the
    # vehicle relative to a planned coordinate, never the position of pixels.
    x,_,z = aim['center']
    a,b = aim['across']
    route = []
    for i,s in enumerate(samples):
        if i:
            prev = samples[i-1]
            if (s['epoch'] != prev['epoch'] or not 0 < s['us']-prev['us'] <= 1500000 or
                    math.dist(s['center'],prev['center']) > 55):
                break
        px,py,pz = s['center']
        route.append(dict(sample=s['sample'],along_m=(pz-z)*a-(px-x)*b,
                          lateral_m=(px-x)*a+(pz-z)*b,vertical_m=py-aim['center'][1]))
    for i,r in enumerate(route):
        if (abs(r['along_m']) <= 18 and abs(r['lateral_m']) < 18 and abs(r['vertical_m']) < 8 and
                any(q['along_m'] < -35 for q in route[:i]) and
                any(q['along_m'] > 20 for q in route[i+1:])):
            return dict(passed_planned_coordinate=True, nearby=route[max(0,i-6):i+5])
    return dict(passed_planned_coordinate=False)


def bundle(root):
    """Keep raw frames, binaries, game files and save contents out of the shareable archive."""
    target = root/'evidence.zip'
    prep = root/'preparation.json'
    aim = json.loads(prep.read_text())['aim'] if prep.exists() else None
    with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_DEFLATED) as archive:
        for name in ('run.json','replay.json','preparation.json','selection.json','support.json','passage.json','failure.json','graphics/stamp.txt'):
            if (root/name).is_file():
                archive.write(root/name,name)
        for label in ('control','marker'):
            folder = root/label
            for name in ('approach.json','telemetry.json','requests.json','result.txt','exit-code.txt'):
                if (folder/name).is_file():
                    archive.write(folder/name,f'{label}/{name}')
            log = folder/'stdout.log'
            if log.is_file():
                lines = log.read_text(encoding='utf-8',errors='replace').splitlines()
                archive.writestr(f'{label}/diagnostic-lines.txt','\n'.join(line for line in lines if
                    line.startswith(('Runtime: replaced by mods folder: /app0/', 'Benchmark: racing at ',
                                     'Benchmark: result ', 'Benchmark: done', 'TrackProbe: enabled',
                                     'Runtime: FFB physics:', 'Runtime: telemetry:', 'Runtime: logiWheelInit',
                                     'Runtime: pad ', 'TrackProbePath:', 'TrackProbe: sample_limit='))))
            if (folder/'wire.trigger').exists() and (folder/'stderr.log').is_file():
                with (folder/'stderr.log').open(encoding='utf-8',errors='replace') as log:
                    lines = [line for line in log if line.startswith('MeshProbe:')]
                archive.writestr(f'{label}/wire-probe.txt',''.join(lines))
            if not (folder/'approach.json').exists():
                continue
            data = json.loads((folder/'approach.json').read_text())
            samples = {s['sample']:s['center'] for s in data['samples']}
            if not aim:
                # If placement failed, retain two approach landmarks for review.
                for req in data['requests'][3:12:6]:
                    if 'image' in req:
                        archive.write(folder/'frames'/req['image'],f"{label}/{req['image']}")
                continue
            a,b = aim['across']
            x,_,z = aim['center']
            options = {}
            for request in data['requests']:
                if 'image' in request:
                    px,_,pz = samples[request['sample']]
                    options[request['image']] = (pz-z)*a-(px-x)*b
            # Positions are the trigger poses. Presentation can lag a request.
            for distance in (-55,-28,-12,15):
                if not options:
                    break
                name = min(options,key=lambda n:abs(options[n]-distance))
                options.pop(name)
                archive.write(folder/'frames'/name,f'{label}/{name}')
    print(f'Evidence: {target}',flush=True)


def input_hashes(base, paths):
    return {p.relative_to(base).as_posix():digest(p) for p in paths}


def verify_runtime(exe, expected):
    require(exe.is_file() and digest(exe)==expected, 'world diagnostics executable missing or hash mismatch')
    data = exe.read_bytes()
    require(all(tag in data for tag in (b'TrackProbePath: source=',b'BB_TRACK_PROBE_SOURCE',
                                        b'BB_FRAME_DUMP_TRIGGER')), 'rebuild player-probe diagnostics first')


def pack_tools(cmd, dependencies):
    def scan(path,*filters):
        args = [a for p in dependencies for a in ('--dependency',p)]
        return json.loads(cmd('mesh','scan',path,*args,*filters))
    def verify(path):
        result = cmd('rpk','verify',path)
        require('1 packs checked, 0 failed; resources whose payload names another identifier: 0'
                in result.splitlines(), f'RPK verification failed: {result}')
    return scan,verify


def prepare(root,control,marker,baseline,files,base,scan,verify,choose,*,stage=world.stage):
    print('Checking the measured approach against native draw ranges...',flush=True)
    report = scan(control)
    rows = report['slots']
    require(report['reported_slots']==report['scanned_slots']==len(rows)==SLOT_COUNT and
            len(set(r['target'] for r in rows))==len(rows), 'expected the full Forward world layout')
    row,aim,vertices,changed = choose(control,rows,baseline,root/'selection.json')
    before = passage(baseline,aim)
    require(before['passed_planned_coordinate'], 'no measured control pass')
    expected = stage(control,marker,row,aim,vertices,changed,rows)
    verify(marker)
    after, = scan(marker,'--target',row['target'])['slots']
    for k in ('target','source_file_spans','mesh_record_offsets','draw_record_offsets','index_first',
              'index_count','vertex_first','vertex_last','position_stride','position_half_float',
              'shared_buffer_slots','shared_index_buffer_slots','blockers','relocation_buffers'):
        require(row[k] == after[k], f'unexpected change in {k}')
    require(world.decode(marker,after)==expected,'native geometry readback mismatch')
    if aim.get('shape') in ('wire_w','wire_glb'):
        # Signature comes from the verified staged draw, never the source pack.
        sig = after['draw_probe_signature']
        stock_fields = row['draw_probe_signature'].split(':')
        fields = sig.split(':')
        require(fields[:6]==stock_fields[:6] and fields[6]!=stock_fields[6] and
                (fields[7]!=stock_fields[7])==(aim['shape']=='wire_glb'),
                'staged position or index prefix did not agree with the selected edit')
        aim['signature'] = sig
    marker_hash = digest(marker)
    require(marker_hash != files[PACK] == digest(control) and all(digest(base/p)==h for p,h in files.items()),
            'control, source or dependency hash check failed')
    write_json(root/'preparation.json',dict(target=row['target'],aim=aim,control_pass=before,
               position=row['position_buffer'],index=row['index_buffer'],old_bounds=row['vertex_bounds'],
               new_bounds=after['vertex_bounds'],consumers=row['local_resource_consumers'],
               vertex_rows=vertices,slot_triangles=changed,marker_sha256=marker_hash,readback_verified=True,
               visual_confirmation=False,collision_changed=False))
    return row,aim,marker_hash


def compare(repo, root, data_root, exe_hash):
    work = data_root/'work'
    pair, save = work/vehicle.PAIR, work/vehicle.SAVE/'user'
    env = vehicle.child_env(vehicle.CLANG64)
    tool = data_root/'out/dcmod.exe'
    exe = repo/'out'/vehicle.EXE
    verify_runtime(exe,exe_hash)
    inputs = vehicle.read_inputs(pair/'launch.cmd')
    hashes = vehicle.tree_hashes(save)
    base = work/'visual-recovery'
    source = base/PACK
    dependencies = [base/'global.rpk',base/'worlds/canada_common.rpk']
    require(all(p.is_file() for p in [source,*dependencies]), 'missing visual-recovery world or dependency')
    require(shutil.disk_usage(root).free > 5*1024**3, 'need 5 GiB free for isolated run')
    files = input_hashes(base,[source,*dependencies])
    def cmd(*args):
        return dc(tool,env,*args)
    scan,verify = pack_tools(cmd,dependencies)
    # Compare the cached world directly with the verified game archive.
    with (root/'archive.log').open('xb') as err:
        archive = hashlib.sha256()
        with subprocess.Popen([str(tool),'archive','cat',PACK,'--verify','--update',str(inputs[3]),
                               '--base',str(inputs[4])],stdout=subprocess.PIPE,stderr=err,env=env) as proc:
            for block in iter(lambda:proc.stdout.read(1024*1024),b''):
                archive.update(block)
    check_loader(proc.returncode,tool)
    require(proc.returncode == 0 and archive.hexdigest()==files[PACK], 'cached world differs from archive')
    verify(source)
    graphics, gh = vehicle.full_detail(repo,root,inputs,env,vehicle.CLANG64,scenery=True)
    kinds = {'road_system','road_data','road_network','solids','havok','rigid_body_bindings',
             'road_region_volume','dem','dem_tile','octree','scene_object'}
    counts = Counter(line.split()[0] for line in cmd('rpk','list',source).splitlines() if line.strip())
    write_json(root/'run.json',dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),
               inputs=files,graphics=gh,exe=exe_hash,tool=digest(tool),race=vehicle.RACE,track_probe_source='player',
               world_resource_counts={k:counts[k] for k in sorted(kinds)}))
    control, marker = (root/label/'mods'/PACK for label in ('control','marker'))
    control.parent.mkdir(parents=True)
    shutil.copyfile(source,control)

    def drive(label,expected):
        folder = root/label
        local = folder/'runtime'
        local.mkdir()
        shutil.copyfile(exe,local/vehicle.EXE)
        require(digest(local/vehicle.EXE)==exe_hash,'runtime copy mismatch')
        vehicle.launch(folder,local,inputs,save,hashes,expected,vehicle.CLANG64,graphics,gh,
                       pack_name=PACK,capture=capture)
        return evidence(folder)

    baseline = drive('control', files[PACK])
    row,aim,marker_hash = prepare(root,control,marker,baseline,files,base,scan,verify,world.choose)
    print(f"Prepared {row['target']} near {aim['distance_m']:.0f} m. Look for a large hollow star.",flush=True)
    second = drive('marker',marker_hash)
    result = passage(second,aim)
    write_json(root/'passage.json',result)
    print(f"Passed planned coordinate: {result['passed_planned_coordinate']}. Compare frames in {root}")


if __name__ == '__main__':
    try:
        require(sys.platform=='win32','requires the verified Windows installation')
        repo = Path(__file__).resolve().parents[2]
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('--data-root',type=Path,default=repo)
        parser.add_argument('--exe-sha256',required=True)
        opts = parser.parse_args()
        data_root = opts.data_root.resolve()
        root = Path(tempfile.mkdtemp(prefix='world-star-',dir=data_root/'work'))
        print(f'Experiment directory: {root}',flush=True)
        try:
            compare(repo,root,data_root,opts.exe_sha256.lower())
        except (ValueError,KeyError,OSError,subprocess.SubprocessError) as error:
            write_json(root/'failure.json',dict(error=str(error)[:1024]))
            raise
        finally:
            bundle(root)
    except (ValueError,KeyError,OSError,subprocess.SubprocessError) as error:
        sys.exit(f'world-star stopped: {error}')
