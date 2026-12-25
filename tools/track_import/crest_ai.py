# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay the pinned Forward AI control. Fit geometry only, never warp observations."""
from collections import Counter
import json
import math
from pathlib import Path
import statistics
import zipfile

import crest_lift as lift
import crest_section as crest
from prepare_resource_trace import digest
from track_import import require
import world_replay

CONTROL_SHA = '8866731d1caa66409752068402b2b5d34a379a0472793b8f756923fc34c9a5bb'
EXE_SHA = 'baf07b915af47fb1c0e1fd75be193185b8ffd4940bc819bbc93ca93765cd1dfd'


def control(path,root):
    require(digest(path)==CONTROL_SHA,'unexpected AI control archive')
    with zipfile.ZipFile(path) as z:
        def get(name):
            return json.loads(z.read(name+'.json'))
        run = get('run')
        data = get('stock/approach')
        matches = get('stock-draws')['matched_draws']
        require(run['commit']=='a581755104db812319ec103fb13c332c74977a35' and run['exe']==EXE_SHA
                and z.read('stock/exit-code.txt').strip()==b'0' and not run['physical_edit']
                and {r['target'] for r in matches}==set(lift.TARGETS),'unexpected stock capture')
        summary = world_replay.contact_summary(data)
        require((summary['poses'],summary['wheels'],summary['weighted_contacts'])==(139,556,556),
                'reference telemetry incomplete')
        folder = root/'stock/frames'
        folder.mkdir(parents=True)
        for frame in data['requests']:
            if 'image' in frame:
                name = frame['image']
                require(Path(name).name==name and name.endswith('.png'),'invalid reference frame')
                with (folder/name).open('xb') as dest:
                    dest.write(z.read('stock/preview/'+name))
        return run,data


def fit(aim,data):
    """Fit local horizontal heading on the first continuous measured approach."""
    x,y,z = aim['center']
    rx,rz = aim['across']
    require(abs(math.hypot(rx,rz)-1)<1e-6,'bad reference basis')
    line = []
    for s in data['samples']:
        dx,_,dz = [v-b for v,b in zip(s['center'],(x,y,z))]
        d,l = -dx*rz+dz*rx,dx*rx+dz*rz
        if abs(d)<=20 and abs(l)<=10:
            line.append((d,l,s))
    require(len(line)>=12 and line[0][0]<-16 and line[-1][0]>16,'incomplete AI line')
    for (d,_,a),(e,_,b) in zip(line,line[1:]):
        require(a['epoch']==b['epoch'] and b['sample']==a['sample']+1
                and 0<b['us']-a['us']<200000 and 0<e-d<=5,'discontinuous AI line')
    mean = statistics.mean(d for d,l,s in line)
    slope = sum((d-mean)*l for d,l,s in line)/sum((d-mean)**2 for d,l,s in line)
    offset = statistics.mean(l-slope*d for d,l,s in line)
    residual = max(abs(l-slope*d-offset) for d,l,s in line)
    require(abs(slope)<.12 and residual<.35,'curved or divergent AI line')
    fx,fz = ((-rz+slope*rx)/math.hypot(1,slope),(rx+slope*rz)/math.hypot(1,slope))
    def at(d,lateral=0):
        # Preserve the original crest convention. d=-4 is the old peak station.
        return (x+rx*offset+(d+4)*fx+lateral*fz,y+.34,z+rz*offset+(d+4)*fz-lateral*fx)
    return at,dict(samples=len(line),offset_m=offset,slope=slope,max_residual_m=residual)


def frame(at,shift,ground):
    x,y,z = at(shift)
    origin = (x,crest.height(*ground,(x,y,z)),z)
    def aligned(d,lateral=0):
        return at(d+shift+4,lateral)
    return origin,aligned


def plan(draws,rows,line,data,measure,signature,*,roles=None):
    """Prioritize full lift and the fitted line. Require stock replay on every draw."""
    rejected = Counter()
    options = []
    for bias in (0,.5,-.5,1,-1):
        def at(d,lateral=0,bias=bias):
            return line(d,lateral+bias)
        options.append((bias,at))
    cache = {}
    for peak in (.16,.14,.12,.10):
        for bias,at in options:
            if bias not in cache:
                cache[bias] = {t:lift.plane(*draws[t],at) for t in lift.TARGETS}
            replay = {}
            def accept(edits,shift):
                lift.changes(rows,edits,roles)
                origin,aligned = frame(at,shift,draws[crest.GROUND])
                for t in lift.TARGETS:
                    pts,faces = draws[t]
                    moved = pts.copy()
                    for v,raw in edits[t].items():
                        x,_,z = pts[v]
                        moved[v] = (x,lift.FLOAT.unpack(raw)[0],z)
                    signature(t,draws[t],(moved,faces))
                    values = measure(data,origin,aligned,draws[t],(moved,faces))
                    high = [v for v in values if v['planned_delta_m']>=.08 and v['along_mps']>=5]
                    counts = [sum(v['wheel']==w for v in high) for w in range(4)]
                    require(min(counts)>=2,'missing repeated loaded AI coverage')
                    require(all(any(sign*v['station_m']>=16 and abs(v['planned_delta_m'])<=.01
                                    for v in values) for sign in (-1,1)),'missing outside reference')
                    replay[roles[t] if roles else t] = counts
            edits,report = lift.choose(cache[bias],at,peaks=(peak,),accept=accept)
            if edits:
                rejected.update(report.pop('earlier_rejections'))
                report.update(lateral_bias_m=bias,stock_high_samples_by_wheel=replay,
                              earlier_rejections=rejected,staged=False,installed=False,
                              physical_edit=False,visual_verified=False)
                return at,edits,report
            rejected.update(report['rejections'])
    return None,None,dict(staged=False,rejections=rejected)
