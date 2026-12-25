#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Forward grade: inspect the two original resources and compare stock and visual-only passes."""
import argparse
import hashlib
from functools import partial
import json
import math
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import zipfile

import crest_section as crest
import crest_lift
import crest_ai
import crest_collision as collision
import world_support
import inspect_crest
import replay_world_star
import road_indices
import road_resources
import road_provider
import road_trial
import run_vehicle_marker as vehicle
import run_world_star as runner
import wheel_fields
import world_frames
import world_replay
import world_star as world
from prepare_resource_trace import digest
from track_import import require
from vehicle_body_lift import dc
from world_star import PACK, write_json

TRIAL_SHA = '1ccb84392090434ec32bccde0c85dcb03fd5b77fabd3c65bda43de1a4a3318e6'
LABELS = ('stock','visual')


def reference(path):
    require(digest(path)==TRIAL_SHA,'road-trial archive differs')
    with zipfile.ZipFile(path) as z:
        return tuple(json.loads(z.read(k+'.json')) for k in
                     ('run','lift','wheel-reference','world','patch'))


def project(origin,at,p):
    x,_,z = at(-3)
    a,b = x-origin[0],z-origin[2]
    dx,dz = p[0]-origin[0],p[2]-origin[2]
    return dx*a+dz*b,dx*b-dz*a


def loaded_wheels(data,origin,at,limit):
    """Consecutive racing samples only, with the same speed and lateral gates."""
    samples = data['samples']
    wheel = {(w['sample'],w['wheel']):w for w in data['wheels']}
    weighted = {(w['sample'],w['wheel']) for w in data['weighted_contacts'] if w['weight']>0}
    require(len(wheel)==len(data['wheels']),'duplicate wheel observation')
    values = []
    for a,s,b in zip(samples,samples[1:],samples[2:]):
        d,l = project(origin,at,s['center'])
        if abs(d)>limit+2 or abs(l)>4:
            continue
        require(a['epoch']==s['epoch']==b['epoch'] and a['sample']+1==s['sample']==b['sample']-1
                and 0<s['us']-a['us']<1000000 and 0<b['us']-s['us']<1000000,
                'discontinuous approach near crest')
        da = project(origin,at,a['center'])[0]
        db = project(origin,at,b['center'])[0]
        if not da<d<db:
            continue
        speed = (db-da)*1e6/(b['us']-a['us'])
        for i in range(4):
            key = (s['sample'],i)
            if key not in wheel or key not in weighted or wheel[key]['load_N']<=0:
                continue
            p = wheel[key]['position']
            along,side = project(origin,at,p)
            if abs(along)>limit or abs(side)>2.5:
                continue
            values.append(dict(sample=s['sample'],wheel=i,station_m=along,lateral_m=side,
                heading=s['heading_rad'],along_mps=speed,load_N=wheel[key]['load_N'],
                position=p,wheel_y_m=p[1]))
    return values


def measure(data,origin,at,stock,visual):
    """Compare each observed wheel to both grades at its own XZ, without interpolation."""
    values = []
    for row in loaded_wheels(data,origin,at,26):
        p = row['position']
        try:
            y0,y1 = crest.height(*stock,p),crest.height(*visual,p)
        except ValueError:
            continue
        values.append(dict(row,above_stock_m=p[1]-y0,above_visual_m=p[1]-y1,
                           planned_delta_m=y1-y0))
    return values


def grade_check(rows):
    """Within-pass descriptives only. No interpolation, wheel pooling or matched claims."""
    report = []
    for i in range(4):
        selected = [v for v in rows if v['wheel']==i and v['along_mps']>=5]
        high = [v for v in selected if v['planned_delta_m']>=.08]
        ref = [v for v in selected if abs(v['planned_delta_m'])<=.01 and abs(v['station_m'])>=16]
        entry = dict(wheel=i,high=len(high),before=sum(v['station_m']<0 for v in ref),
                     after=sum(v['station_m']>0 for v in ref))
        if high and ref:
            for key in ('above_stock_m','above_visual_m','load_N','along_mps','lateral_m'):
                entry[key] = statistics.median(v[key] for v in high)-statistics.median(v[key] for v in ref)
        report.append(entry)
    return dict(descriptive_only=True,high_minus_outside_medians=report)


def road_signature(target,stock,raised):
    """Test a specific changed triangle, even when the index prefix is unmodified."""
    before,faces = stock
    after,indices = raised
    require(before.keys()==after.keys() and faces==indices and 8<=len(faces)<=21845,
            'ground topology changed or out of probe range')
    dy = {v:after[v][1]-p[1] for v,p in before.items()}
    require(all(after[v][::2]==p[::2] and 0<=dy[v]<=.161 for v,p in before.items()),
            'unexpected change to ground vertices')
    candidates = []
    for j,face in enumerate(faces[:-7]):
        a,b,c = (before[v] for v in face)
        area = abs((a[0]-c[0])*(b[2]-c[2])-(b[0]-c[0])*(a[2]-c[2]))
        if area>.001:
            candidates.append((min(dy[v] for v in face),j))
    height,j = max(candidates,default=(0,0))
    require(height>=.08,'no nondegenerate high-rise triangle in '+target)
    corners = faces[j]
    words = b''.join(world.TRI.pack(*f) for f in faces[j:j+8]).hex()
    def spec(points):
        xyz = b''.join(world.XYZ.pack(*points[v]) for v in corners).hex()
        return f'v1:16:12:3:{3*len(faces)}:{3*j}:{xyz}:{words}'
    return dict(target=target,count=3*len(faces),index_offset=3*j,corners=corners,
                rise_m=[dy[v] for v in corners],stock=spec(before),visual=spec(after))


def draw_report(folder,specs):
    log = (folder/'stderr.log').read_text(encoding='utf8',errors='replace')
    lines = [line for line in log.splitlines() if line.startswith('RoadDraw:')]
    matches = []
    for line in lines:
        if ' matched=1 ' in line:
            fields = dict(item.split('=',1) for item in line.split()[1:] if '=' in item)
            slot = int(fields['slot'])
            require(0<=slot<len(specs) and int(fields['count'])==specs[slot]['count'] and
                    int(fields['offset'])==specs[slot]['index_offset'],'unexpected RoadDraw match')
            matches.append(dict(target=specs[slot]['target'],record=fields))
    return dict(configured=any('configured 4 slots' in line for line in lines),
                armed=any(line.endswith(' armed') for line in lines),matched_draws=matches,
                visible_pixels_verified=False,lines=lines[:400],
                comparison=road_provider.paired_report(log.splitlines(),specs))


def matched_pairs(before,after):
    """One-to-one, pose-gated comparisons. No claim of support or registration."""
    pairs = []
    used = set()
    min_side = None
    for v in after:
        available = []
        for k,s in enumerate(before):
            if s['wheel']!=v['wheel']:
                continue
            ds = abs(s['station_m']-v['station_m'])
            dl = abs(s['lateral_m']-v['lateral_m'])
            if ds<=4 and (min_side is None or dl<min_side):
                min_side = dl
            if (k not in used and ds<=4 and dl<=.6 and abs(s['along_mps']-v['along_mps'])<=3 and
                    abs(math.remainder(s['heading']-v['heading'],math.tau))<=.08 and
                    min(s['along_mps'],v['along_mps'])>=5):
                available.append((ds+3*dl,k))
        if not available:
            continue
        _,k = min(available)
        used.add(k)
        s = before[k]
        pairs.append(dict(stock=s,visual=v,delta_load_N=v['load_N']-s['load_N'],
                          wheel_delta_grade_corrected_m=v['above_stock_m']-s['above_stock_m']))
    return pairs,min_side


def pairing(before,after):
    pairs,min_side = matched_pairs(before,after)
    center = [r for r in pairs if min(r[k]['planned_delta_m'] for k in LABELS)>=.08]
    enough = {r['stock']['wheel'] for r in center}==set(range(4))
    baseline = {}
    for key,sign in (('before',-1),('after',1)):
        values = [r['wheel_delta_grade_corrected_m'] for r in pairs
                  if all(sign*r[k]['station_m']>=16 and abs(r[k]['planned_delta_m'])<=.01
                         for k in LABELS)]
        baseline[key] = dict(pairs=len(values),median_m=statistics.median(values) if values else None)
    return dict(pairs=pairs,minimum_same_wheel_lateral_within_4m=min_side,
          independent_grade_checks=dict(stock=grade_check(before),visual=grade_check(after)),
          matched_high_rise_pairs=len(center),outside_rise=baseline,
          coverage='paired' if enough else 'insufficient',native_collision_verified=False,
          median_wheel_delta_grade_corrected_m=statistics.median(
              r['wheel_delta_grade_corrected_m'] for r in center) if enough else None,
          caution='Wheel positions and loads only. No independent chassis, suspension or hit measurement.')


def road_frames(data,origin,at):
    poses = {s['sample']:s for s in data['samples']}
    items = []
    for r in data['requests']:
        if 'image' in r:
            s = poses[r['sample']]
            d,l = project(origin,at,s['center'])
            items.append(dict(name=r['image'],station=d,side=l,heading=s['heading_rad']))
    return items


def nearest_frames(frames):
    options = []
    for s in frames['stock']:
        for v in frames['visual']:
            d,l = abs(v['station']-s['station']),abs(v['side']-s['side'])
            h = abs(math.remainder(v['heading']-s['heading'],math.tau))
            if d<=7 and l<=1 and h<=.12:
                options.append((d+4*l+10*h,s,v))
    result = []
    for target in (-20,-38,-60,0):
        choices = [p for p in options if all(abs(x['station']-target)<=13 for x in p[1:])]
        if choices:
            _,s,v = min(choices,key=lambda p:p[0]+.25*abs(p[1]['station']-target))
            result.append(dict(stock=s,visual=v))
            options = [p for p in options if p[1]!=s and p[2]!=v]
    return result


def archive(root,labels=LABELS):
    """Reports, log excerpts, previews and up to two pairs at available resolutions."""
    frames = {}
    with zipfile.ZipFile(root/'evidence.zip','x',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(root.glob('*.json')):
            z.write(path,path.name)
        for label in labels:
            folder = root/label
            for name in ('approach.json','requests.json','telemetry.json','exit-code.txt','result.txt'):
                if (folder/name).is_file():
                    z.write(folder/name,label+'/'+name)
            if (folder/'stdout.log').is_file():
                with (folder/'stdout.log').open(encoding='utf8',errors='replace') as log:
                    lines = [line for line in log if line.startswith(('Benchmark: racing at ',
                        'Benchmark: result ','Benchmark: done','TrackProbePath:',
                        'Runtime: replaced by mods folder: /app0/'))]
                z.writestr(label+'/diagnostic-lines.txt',''.join(lines[:100]))
            if (folder/'stderr.log').is_file():
                with (folder/'stderr.log').open(encoding='utf8',errors='replace') as err:
                    lines = [line for line in err if line.startswith(('RoadDraw:','RoadPair:','RoadCounts:','RpkTrace:'))]
                z.writestr(label+'/road-draw.txt',''.join(lines[:400]))
            frames[label] = sorted((folder/'frames').glob('output_*.png'))[:18]
            for p in frames[label]:
                try:
                    preview = world_frames.preview(p.read_bytes())
                except (ValueError,OSError):
                    continue
                if z.fp.tell()+len(preview)<20*1024**2:
                    z.writestr(label+'/preview/'+p.name,preview)
        choices = root/'frame-pairs.json'
        if choices.exists():
            for i,pair in enumerate(json.loads(choices.read_text())[:2]):
                selected = {k:next(f for f in frames[k] if f.name==pair[k]['name']) for k in LABELS}
                if z.fp.tell()+sum(p.stat().st_size for p in selected.values())<=29*1024**2:
                    for label,p in selected.items():
                        z.write(p,f'{label}/pair-{i}.png')
    print('Return:',root/'evidence.zip',flush=True)


def run(root,data,trial,exe,ai_hash=None):
    work = data/'work'
    runinfo,lift,model,main,patch = reference(trial/'evidence.zip')
    run,sign,_,selection = inspect_crest.baseline(work)
    prior = road_trial.recorded(work)
    base = work/'visual-recovery'
    stock,visual = base/PACK,trial/'private'/PACK
    tool = data/'out/dcmod.exe'
    deps = [base/'global.rpk',base/'worlds/canada_common.rpk']
    inputs = vehicle.read_inputs(work/vehicle.PAIR/'launch.cmd')
    require(runinfo['inputs']==run['inputs']==runner.input_hashes(base,[stock,*deps])
            and digest(tool)==run['tool'] and digest(visual)==lift['sha256'] and
            run['race']==vehicle.RACE,'pinned packs, tool or race differ')
    race = vehicle.RACE.replace('drive=none','drive=ai') if ai_hash else vehicle.RACE
    expected_exe = ai_hash or run['exe']
    origin = model['origin']
    at = crest.alignment(sign['samples'])
    aim = dict(center=origin,across=(at(-3)[2]-origin[2],origin[0]-at(-3)[0]),distance_m=560.)
    write_json(root/'run.json',dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],
        text=True,cwd=Path(__file__).resolve().parents[2]).strip(),trial=TRIAL_SHA,race=race,
        stock=run['inputs'][PACK],visual=lift['sha256'],graphics=run['graphics'],exe=expected_exe,
        aim=aim,physical_edit=False))
    print('Inspecting tyre accesses in the verified guest image...',flush=True)
    tyre = wheel_fields.inspect(inputs[0],inputs[2])
    write_json(root/'tyre-sites.json',tyre)
    print('Tyre field groups:',tyre['total_groups'],'guarded bytes skipped:',tyre['guarded_bytes_skipped'])
    cmd = partial(dc,tool,vehicle.child_env(vehicle.CLANG64))
    scan,verify = runner.pack_tools(cmd,deps)

    def read(pack,targets):
        verify(pack)
        rows = scan(pack,*[arg for name in targets for arg in ('--target',name)])['slots']
        require(len(rows)==len(targets) and {r['target'] for r in rows}==set(targets),
                'targeted draw readback mismatch')
        for r in rows:
            if r['target'] in crest_lift.TARGETS:
                require(r['position_buffer']==crest_lift.VB and r['position_stride']==16
                        and not r['position_half_float'],'unexpected ground stream')
        return {r['target']:world.decode(pack,r) for r in rows}

    targets = crest_lift.TARGETS if ai_hash else (crest.GROUND,)
    original = read(stock,[*targets,crest.MIXED])
    modified = read(visual,targets)
    raised = modified[crest.GROUND]
    if ai_hash:
        specs = [road_signature(t,original[t],modified[t]) for t in targets]
        require(len({s['count'] for s in specs})==4,'ambiguous draw counts')
        write_json(root/'road-signatures.json',specs)
    ground = original[crest.GROUND]
    require(raised[1]==ground[1] and abs(crest.height(*raised,origin)-origin[1]-.16)<.005,
            'staged crest readback differs')
    flags = ('--update',inputs[3],'--base',inputs[4])
    for layer,old,src,opts in [('world',main,stock,()),('patch',patch,'@'+selection['patch_pack'],flags)]:
        print('Testing serialized shape and index links:',layer,flush=True)
        def check(row,raw):
            require(row['id']==old['id'] and hashlib.sha256(raw).hexdigest()==old['sha256'],
                    'Havok resource changed')
            return road_indices.analyze(raw,dict(crest=ground,mixed=original[crest.MIXED]),
                                        prior['wheel-surfaces'],sign['samples'])
        result, = road_resources.extract(cmd,src,opts,{old['id']},{},analyze=check)
        write_json(root/(layer+'-indices.json'),result)
    if not exe:
        return
    play(root,work,exe,expected_exe,run,inputs,stock,visual,lift,aim,specs if ai_hash else None,
         origin,at,ground,raised)


def play(root,work,exe,expected_exe,run,inputs,stock,visual,lift,aim,specs,origin,at,ground,raised,
         stock_reference=None,pack_name=PACK,anchors=None):
    runner.verify_runtime(exe,expected_exe)
    if specs:
        binary = exe.read_bytes()
        require(all(k in binary for k in (b'BB_TRACK_PROBE_CREST',b'BB_ROAD_DRAW')),
                'fresh crest diagnostics required')
    save = work/vehicle.SAVE/'user'
    hashes = vehicle.tree_hashes(save)
    graphics = root/'graphics'
    graphics.mkdir()
    ref = work/'world-star-jc13fmch'
    if not (ref/'graphics/global.rpk').is_file():
        ref = next((p for p in work.glob('world-replay-*') if (p/'evidence.zip').is_file()
                    and digest(p/'evidence.zip')==inspect_crest.SIGN_SHA),ref)
    require(digest(ref/'evidence.zip') in (replay_world_star.CONTROL_SHA,inspect_crest.SIGN_SHA),
            'original graphics reference differs')
    for name in ('global.rpk','stamp.txt'):
        shutil.copyfile(ref/'graphics'/name,graphics/name)
    require(digest(graphics/'global.rpk')==run['graphics'],'unexpected graphics provider')
    require(shutil.disk_usage(root).free>2*stock.stat().st_size+6*1024**3,'insufficient free space')
    observations,frames = {},{}
    passes = [('stock',stock,run['inputs'][PACK]),('visual',visual,lift['sha256'])]
    if stock_reference:
        observations['stock'],frames,trace,body,offset = stock_reference
        passes = passes[1:]
    for label,pack,expected in passes:
        folder = root/label
        local = folder/'runtime'
        local.mkdir(parents=True)
        shutil.copyfile(exe,local/vehicle.EXE)
        runner.verify_runtime(local/vehicle.EXE,expected_exe)
        target = folder/'mods'/pack_name
        target.parent.mkdir(parents=True)
        shutil.copyfile(pack,target)
        draws = ';'.join(s[label] for s in specs) if specs else None
        print('Starting',label,'pass.', 'Leave controls untouched.' if specs else
              'Stay centred in chase view and hold a steady speed over the crest.',flush=True)
        pair = None
        if anchors:
            pair = (';'.join(s['stock'] for s in specs),';'.join(s['stock'] for s in anchors))
        if stock_reference:
            (folder/'trace.txt').write_bytes(trace.encode('ascii'))
        vehicle.launch(folder,local,inputs,save,hashes,expected,vehicle.CLANG64,graphics,
                       run['graphics'],pack_name=pack_name,capture=partial(runner.capture,aim=aim,road_draws=draws,road_pair=pair,
                       trace_physics=bool(stock_reference)))
        if stock_reference:
            lines = (folder/'reads.txt').read_text(encoding='utf8').splitlines()
            patch_layer = pack_name==road_provider.PATCH_PACK
            rid = collision.PATCH if patch_layer else collision.WORLD
            write_json(root/('patch-read.json' if patch_layer else 'main-read.json'),
                       collision.read_coverage(lines,body,offset,rid))
            if anchors:
                span = json.loads((root/'trace-spans.json').read_text())['position']
                corners = {f'{i}:{v}':dict(start=28+v*16,end=28+v*16+12)
                           for i,s in enumerate(specs) for v in s['corners']}
                write_json(root/'position-read.json',collision.read_coverage(
                    lines,dict(arrays=corners),span['offset'],span['id']))
        if specs:
            draw = draw_report(folder,specs)
            write_json(root/(label+'-draws.json'),draw)
            if anchors:
                require(draw['comparison']['configured'],'comparison disabled')
                for row in draw['comparison']['snapshots']:
                    print('Road comparison:',row,flush=True)
        samples = runner.evidence(folder)
        if specs:
            log = (folder/'stdout.log').read_text(encoding='utf8',errors='replace')
            require('TrackProbePath: crest_interval_ms=40' in log and
                    any(' drive=ai ' in l for l in log.splitlines() if l.startswith('Benchmark: result ')),
                    'AI drive or crest telemetry not confirmed')
            require(draw['configured'] and draw['armed'],'road probe not configured or armed')
        record = json.loads((folder/'approach.json').read_text())
        passage = runner.passage(samples,aim)
        frames[label] = road_frames(record,origin,at)
        summary = world_replay.contact_summary(record)
        values = measure(record,origin,at,ground,raised)
        observations[label] = values
        near = [s for s in samples if math.dist(s['center'],origin)<32]
        intervals = [(b['us']-a['us'])/1000 for a,b in zip(near,near[1:])]
        cadence = dict(poses=len(near),median_ms=statistics.median(intervals) if intervals else None)
        write_json(root/(label+'-pass.json'),dict(passage=passage,cadence=cadence,observations=values,frames=frames[label],contacts=summary))
        require(passage['passed_planned_coordinate'] and frames[label] and
                any(v['planned_delta_m']>=.08 for v in values),
                label+' missing crest coverage. Preserve reports.')
    write_json(root/'frame-pairs.json',nearest_frames(frames))
    comparison = pairing(observations['stock'],observations['visual'])
    write_json(root/'measurement.json',comparison)
    print('Wheel coverage:',comparison['coverage'],'Review the frames independently.')
    return observations['visual']


def realign(root,data,trial,exe,control,paired_hash=None):
    """One visual launch, using the earlier hashed AI capture as the only stock pass."""
    work = data/'work'
    baseline,record = crest_ai.control(control,root)
    source,_,_,main,patch = reference(trial/'evidence.zip')
    sign,_,_,selection = inspect_crest.baseline(work)
    prior = road_trial.recorded(work)
    base = work/'visual-recovery'
    stock = base/PACK
    tool = data/'out/dcmod.exe'
    deps = [base/'global.rpk',base/'worlds/canada_common.rpk']
    inputs = vehicle.read_inputs(work/vehicle.PAIR/'launch.cmd')
    flags = ('--update',inputs[3],'--base',inputs[4])
    update = '@'+selection['patch_pack']
    def unchanged():
        require(baseline['trial']==TRIAL_SHA and baseline['stock']==sign['inputs'][PACK]
                and baseline['graphics']==sign['graphics'] and
                baseline['race']==vehicle.RACE.replace('drive=none','drive=ai') and
                source['inputs']==sign['inputs']==prior['run']['inputs']==runner.input_hashes(base,[stock,*deps])
                and digest(tool)==sign['tool']==prior['run']['dcmod']
                and digest(inputs[0])==vehicle.BOOT_HASH and digest(inputs[2])==vehicle.PATCH_HASH,
                'AI inputs differ')
    unchanged()
    expected_exe = paired_hash or crest_ai.EXE_SHA
    if exe:
        runner.verify_runtime(exe,expected_exe)
        require(not paired_hash or b'BB_ROAD_REFERENCE' in exe.read_bytes(),'comparison build required')
    line,fit = crest_ai.fit(baseline['aim'],record)
    write_json(root/'alignment.json',fit)
    cmd = partial(dc,tool,vehicle.child_env(vehicle.CLANG64))
    scan,verify = runner.pack_tools(cmd,deps)
    verify(stock)
    report = scan(stock)
    rows = report['slots']
    by_name = {r['target']:r for r in rows}
    require(report['reported_slots']==report['scanned_slots']==len(rows)==len(by_name)==runner.SLOT_COUNT,
            'incomplete stock sharing report')
    inventory = world_support.inventory(cmd,update,flags)
    competing = {r['id'] for r in inventory}
    draws = {}
    for t in crest_lift.TARGETS:
        ref, = [r for r in prior['wheel-surfaces']['sign_draws'] if r['target']==t]
        crest_lift.validate(by_name[t],rows,competing,ref)
        draws[t] = world.decode(stock,by_name[t])
    source_pack,pack_name,roles,anchors = stock,PACK,None,None
    patch_copy = None
    if paired_hash:
        anchors = road_provider.controls(control)
        name = road_provider.PATCH_PACK
        require(selection['patch_pack']==name,'update path changed')
        print('Checking update meshes against all four recorded stock windows...',flush=True)
        cmd('archive','extract',name,'--verify',*flags,'-o',root/'original')
        patch_copy = root/'original'/name
        verify(patch_copy)
        patch_scan,_ = runner.pack_tools(cmd,[*deps,stock])
        patch_report = patch_scan(patch_copy)
        audit_report = dict(patch=name,sha256=digest(patch_copy),active_provider=None)
        try:
            selected = road_provider.select(patch_copy,patch_report,inventory,anchors,draws,audit_report)
        finally:
            write_json(root/'update-check.json',audit_report)
        if selected:
            roles,draws = selected
            rows,scan = patch_report['slots'],patch_scan
            source_pack,pack_name = patch_copy,name
            print('Four update draws identified. Testing the update layer only.',flush=True)
        else:
            print('Update not uniquely identified. Comparing both signatures on the main trial.',flush=True)
    ground = draws[crest.GROUND]
    # Decode both original tagfiles before visual preflight, so a geometry
    # rejection still returns the body, material and MOPP comparison.
    meshes = {}
    provider = {}
    for label,old,src,opts in [('world',main,stock,()),('patch',patch,update,flags)]:
        def audit(row,raw):
            expected = collision.WORLD if label=='world' else collision.PATCH
            require(row['id']==old['id']==expected and hashlib.sha256(raw).hexdigest()==old['sha256'],
                    'physics payload changed')
            if (label=='world')==(pack_name==PACK):
                provider.update(offset=collision.trace_span(source_pack,cmd,raw,expected),
                                size=len(raw),traced_resource=expected)
            meshes[label] = collision.decode(raw,record if paired_hash else None)
            return dict(sha256=old['sha256'],**meshes[label][0])
        result, = road_resources.extract(cmd,src,opts,{old['id']},{},analyze=audit)
        write_json(root/(label+'-body.json'),result)
    first,second = (m[0] for m in meshes.values())
    if paired_hash:
        provider['route'] = collision.compare_route(first['route'],second['route'])
    provider.update(equal_array_bytes={key:f['sha256']==second['arrays'][key]['sha256']
                                     for key,f in first['arrays'].items()},
                    equal_observed_fields=first['fields']==second['fields'],active_provider=None)
    write_json(root/'providers.json',provider)
    # Record the measured corridor even if no four-draw placement fits.
    corridor = measure(record,line(-4),line,ground,ground)
    for label,mesh in meshes.items():
        write_json(root/(label+'-stock-wheels.json'),collision.predict(mesh,corridor))
    print('Testing the recorded AI wheels against the four ground draws...',flush=True)
    axis,edits,lift = crest_ai.plan(draws,rows,line,record,measure,road_signature,roles=roles)
    write_json(root/'lift.json',lift)
    require(edits,'no common validated AI placement; see lift.json')
    require(shutil.disk_usage(root).free>3*stock.stat().st_size+6*1024**3,'insufficient free space')
    visual = root/'private'/pack_name
    modified = {}
    crest_lift.stage_plan(source_pack,visual,rows,draws,edits,lift,scan,verify,modified,roles=roles)
    if patch_copy:
        require(digest(patch_copy)==audit_report['sha256'],'stock update changed')
    if paired_hash and pack_name==PACK:
        require(lift['sha256']=='45862f82f87f7cc12fda4d1a753058e8800b62d9a452af98fccfa58226e691d3',
                'main diagnostic variant differs from previous measurement')
    unchanged()
    write_json(root/'lift.json',lift)
    shift = lift['shift_m']
    origin,at = crest_ai.frame(axis,shift,ground)
    aim = dict(center=origin,across=(at(-3)[2]-origin[2],origin[0]-at(-3)[0]),distance_m=560.)
    specs = [road_signature(roles[t] if roles else t,draws[t],modified[t]) for t in crest_lift.TARGETS]
    if anchors:
        for spec,anchor in zip(specs,anchors):
            spec['control_offset']=anchor['index_offset']
            spec['control_target']=anchor['target']
    require(len({s['count'] for s in specs})==4,'ambiguous ground draw counts')
    write_json(root/'road-signatures.json',specs)
    stock_obs = measure(record,origin,at,ground,modified[crest.GROUND])
    require({v['wheel'] for v in stock_obs if v['planned_delta_m']>=.08}==set(range(4)),
            'reference wheels outside staged crest')
    for label,mesh in meshes.items():
        write_json(root/(label+'-proposal.json'),collision.preview(
            mesh,axis,shift,lift['peak_m'],ground,stock_obs))
    info = dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True,
        cwd=Path(__file__).resolve().parents[2]).strip(),control=crest_ai.CONTROL_SHA,
        race=baseline['race'],stock=baseline['stock'],visual=lift['sha256'],exe=expected_exe,
        source_pack=digest(source_pack),override=pack_name,paired_signatures=bool(anchors),
        graphics=sign['graphics'],aim=aim,stock_replayed_offline=True,physical_edit=False)
    write_json(root/'run.json',info)
    frames = {'stock':road_frames(record,origin,at)}
    write_json(root/'stock-pass.json',dict(observations=stock_obs,frames=frames['stock'],
        replayed=True,images='prior previews',contacts=world_replay.contact_summary(record)))
    if not exe:
        return
    offset,size = provider['offset'],provider['size']
    trace = f"rpk-trace-v1\n/app0/{pack_name}\n{provider['traced_resource']} {offset} {size}\n"
    if anchors:
        span, = [r['source_file_spans'][1] for r in rows if r['target']==specs[0]['target']]
        trace += f"{span['id']} {span['offset']} {span['size']}\n"
        write_json(root/'trace-spans.json',dict(position=span,physics=provider['traced_resource']))
    print('Offline preflight passed. Reusing stock capture. One visual AI drive.',flush=True)
    observed = play(root,work,exe,expected_exe,sign,inputs,stock,visual,lift,aim,specs,
                    origin,at,ground,modified[crest.GROUND],
                    stock_reference=(stock_obs,frames,trace,second if roles else first,offset),
                    pack_name=pack_name,anchors=anchors)
    for label,mesh in meshes.items():
        write_json(root/(label+'-visual-wheels.json'),collision.predict(mesh,observed))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data-root',required=True,type=Path)
    p.add_argument('--trial',required=True,type=Path)
    p.add_argument('--exe',type=Path)
    p.add_argument('--ai-exe-sha256')
    p.add_argument('--realign',type=Path)
    p.add_argument('--environment',type=Path)
    opts = p.parse_args()
    data = opts.data_root.resolve()
    root = Path(tempfile.mkdtemp(dir=data/'work',prefix='road-compare-'))
    print('Working directory:',root,flush=True)
    try:
        if opts.environment:
            shutil.copyfile(opts.environment,root/'environment.json')
        if opts.realign:
            realign(root,data,opts.trial.resolve(),opts.exe,opts.realign,opts.ai_exe_sha256)
        else:
            run(root,data,opts.trial.resolve(),opts.exe,opts.ai_exe_sha256)
        return 0
    except (ValueError,OSError,KeyError,ImportError,subprocess.SubprocessError,zipfile.BadZipFile) as exc:
        write_json(root/'failure.json',dict(error=str(exc)[:512]))
        print('Stopped:',exc,file=sys.stderr)
        return 1
    finally:
        archive(root)


if __name__=='__main__':
    sys.exit(main())
