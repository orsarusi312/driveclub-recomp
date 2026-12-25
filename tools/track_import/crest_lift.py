# SPDX-License-Identifier: GPL-2.0-or-later
"""One reversible visual-only rise in the four measured Forward draws."""
import math
import struct
from collections import Counter

import crest_section as crest
import world_star as world
from prepare_resource_trace import digest
from track_import import require
from world_support import vertical_gaps

TARGETS = (crest.GROUND,*crest.LODS)
VB = '0003a8908986f62b'
SCENE = '00149435813843cd'
FLOAT = struct.Struct('<f')


def validate(row,rows,patch,reference):
    name = row['target']
    require(name in TARGETS and row['mesh_resource']==name[:16] and row['position_buffer']==VB
            and row['position_resource_vertices']==35189 and row['position_stride']==16
            and not row['skinned'] and not row['position_half_float'] and not row['blockers']
            and row['draw_table_found'],'unexpected ground binding')
    require(all(row[k]==reference[k] for k in ('vertex_first','vertex_last','index_first',
            'index_count','index_buffer','vertex_bounds','local_resource_consumers'))
            and [t['id'] for t in row['local_resource_consumers']]==[SCENE],
            'ground identity differs from crest replay')
    require(not patch.intersection((name[:16],SCENE,VB,row['index_buffer'])),'competing update provider')
    layout(row,rows,VB,35189)


def layout(row,rows,buffer,total):
    stream, = [v for v in row['vertex_streams'] if v['id']==buffer]
    require(not stream['format_problem'] and stream['stride']==16 and stream['vertices']==total
            and world.FORMATS.get(stream['format_id'])==(16,False)
            and stream['fields'] and stream['fields'][0]['kind']==1 and stream['fields'][0]['type']==9,
            'unknown position layout')
    require(set(row['shared_buffer_slots'])<={p['target'] for p in rows},'incomplete sharing report')


def profile(d,lateral,shift,peak):
    # Full height through both wheel paths. Fade to zero before the shoulders.
    s = abs(d-shift)
    t = max(0.,abs(lateral)-2.5)
    if s>=16 or t>=3:
        return 0.
    return crest.rise(s,peak)*.5*(1+math.cos(math.pi*t/3))


def plane(points,faces,at):
    x0,y0,z0 = at(0)
    def project(p):
        return p[0]-x0,p[2]-z0
    fx,fz = project(at(1))
    rx,rz = project(at(0,1))
    rows = {}
    for v in {v for f in faces for v in f}:
        dx,dz = project(points[v])
        d,l = dx*fx+dz*fz,dx*rx+dz*rz
        if -23<d<16 and abs(l)<5.5 and abs(points[v][1]-(y0-.34+.04*d))<1:
            rows[v] = (d,l)
    # Keep all faces at a seam. A clipped or double-valued lift is rejected.
    probes = {}
    for d in range(-22,17):
        for l in (-.85,0.,.85):
            x,y,z = at(d,l)
            query = x,y-.34+.04*d,z
            probes[d,l] = [(faces[h['face']],h['wheel_minus_visual_y'])
                           for h in vertical_gaps(points,faces,query)]
    return points,rows,probes


def simulate(surface,at,shift,peak):
    points,rows,probes = surface
    high = max(p[1] for p in points.values())
    moved = points.copy()
    edits = {}
    for v,(d,l) in rows.items():
        x,y,z = points[v]
        new, = FLOAT.unpack(FLOAT.pack(y+profile(d,l,shift,peak)))
        require(new<=high,'stored Y maximum')
        if new!=y:
            moved[v]=(x,new,z)
            edits[v]=FLOAT.pack(new)
    require(edits,'no referenced rows')
    values = []
    for (d,l),hits in probes.items():
        if abs(d-shift)>16:
            continue
        x,y,z = at(d,l)
        require(hits and max(h[1] for h in hits)-min(h[1] for h in hits)<.002,'stock gap or layers')
        gaps = list(vertical_gaps(moved,[h[0] for h in hits],(x,y-.34+.04*d,z)))
        require(len(gaps)==len(hits),'unresolved lift')
        dy = [old[1]-new['wheel_minus_visual_y'] for old,new in zip(hits,gaps)]
        require(max(dy)-min(dy)<.002,'split seam')
        values.append(sum(dy)/len(dy))
    require(len(values)==99,'incomplete stations')
    return edits,values


def choose(surfaces,at,*,peaks=(.16,.14,.12,.10),accept=None):
    require(set(surfaces)==set(TARGETS),'all four ground draws required')
    failures = Counter()
    for peak in peaks:
        require(peak in (.16,.14,.12,.10),"unsupported crest height")
        for shift in (0,-2,-4,-6):
            try:
                plans = {name:simulate(s,at,shift,peak) for name,s in surfaces.items()}
                expected = [profile(d,0,0,peak) for d in range(-16,17) for _ in range(3)]
                errors = {name:max(abs(a-b) for a,b in zip(values,expected))
                          for name,(_,values) in plans.items()}
                spread = max(max(s)-min(s) for s in zip(*(v for _,v in plans.values())))
                require(max(errors.values())<=.04,'profile error >40 mm')
                require(spread<=.04,'inter-draw lift difference >40 mm')
                require(min(v[49] for _,v in plans.values())>=.75*peak,'insufficient midpoint lift')
                edits = {k:e for k,(e,_) in plans.items()}
                if accept:
                    accept(edits,shift)
                return edits,dict(peak_m=peak,shift_m=shift,
                       max_profile_errors_m=errors,max_inter_draw_delta_m=spread,
                       sampled_xz_per_draw=99,earlier_rejections=failures)
            except ValueError as exc:
                failures[str(exc)]+=1
    return None,dict(rejections=failures)


def changes(rows,plans,roles=None):
    edits = {}
    for key,plan in plans.items():
        name = roles[key] if roles else key
        row, = [p for p in rows if p['target']==name]
        vb = row['source_file_spans'][1]
        buffer = row['position_buffer'] if roles else VB
        total = row['position_resource_vertices'] if roles else 35189
        require(vb['id']==buffer and vb['size']==28+total*16,'unexpected position span')
        for p in rows:
            if p['target']!=name and (p['position_buffer']==buffer or buffer in p['relocation_buffers']):
                require(p['position_buffer']==buffer and not any(p['vertex_first']<=v<=p['vertex_last']
                        for v in plan),'unresolved or shared position rows')
        for v,raw in plan.items():
            pos = vb['offset']+28+v*16+4
            require(row['vertex_first']<=v<=row['vertex_last'] and pos not in edits
                    and len(raw)==4,'invalid or duplicate Y edit')
            edits[pos]=raw
    return sorted(edits.items())


def stage(pack,out,rows,draws,samples,scan,verify,*,readback=None):
    at = crest.alignment(samples)
    surfaces = {name:plane(*draws[name],at) for name in TARGETS}
    plans,report = choose(surfaces,at)
    report.update(staged=False,installed=False,physical_edit=False,visual_verified=False)
    if plans is None:
        return report
    return stage_plan(pack,out,rows,draws,plans,report,scan,verify,readback)


def stage_plan(pack,out,rows,draws,plans,report,scan,verify,readback,*,roles=None):
    require(set(plans)==set(TARGETS),'all four ground edits required')
    edits = changes(rows,plans,roles)
    world.write_edits(pack,out,edits)
    verify(out)
    names = roles or {t:t for t in TARGETS}
    after = scan(out,*[x for t in TARGETS for x in ('--target',names[t])])['slots']
    require(len(after)==4,'incomplete staged scan')
    for key in TARGETS:
        name = names[key]
        row, = [p for p in rows if p['target']==name]
        staged, = [p for p in after if p['target']==name]
        require(all(row[k]==staged[k] for k in ('source_file_spans','mesh_record_offsets',
            'draw_record_offsets','index_first','index_count','position_stride','vertex_first',
            'vertex_last','blockers','shared_buffer_slots','shared_index_buffer_slots')),
            'staged binding changed')
        pts,faces = draws[key]
        expected = pts.copy()
        for v,raw in plans[key].items():
            x,_,z = pts[v]
            expected[v] = (x,FLOAT.unpack(raw)[0],z)
        decoded = world.decode(out,staged)
        require(decoded==(expected,faces),'staged road readback failed')
        if readback is not None:
            readback[key] = decoded
    report.update(staged=True,sha256=digest(out),changed_rows={names[k]:len(p) for k,p in plans.items()})
    return report
