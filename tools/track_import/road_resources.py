# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only Forward road candidates. Only metadata leaves the temporary directory."""
from bisect import bisect_right
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct
import tempfile

from inspect_resources import summarize_manifest
from track_import import require

MAIN = '000dd2df7a3bd060'
PATCH = '000d4c22ef15647b'
PATCH_HK = '000a8fafc3a5c9e7'
ROAD = '003497e6c675af12'
GROUND = '00149435813843cd'
OVERHEAD = '00143af50f47b66c'
HK_MAGIC = bytes.fromhex('57e0e05710c0c010')


def targets(packs):
    """Follow directed edges. Never pair bodies by a similar name alone."""
    index = {}
    for layer,rows in packs.items():
        for row in rows:
            if row['type'] in ('world','havok','road_data','solids','scene_object','level_data'):
                require(row['id'] not in index,'ambiguous road resource provider')
                index[row['id']] = (layer,row)
    def deps(rid,kind):
        return {d for d in index[rid][1]['deps'] if d in index and index[d][1]['type']==kind}
    before,after = deps(MAIN,'havok'),deps(PATCH,'havok')
    removed = before-after
    require(len(before)==len(after)==62 and len(removed)==1 and after-before=={PATCH_HK}
            and index[PATCH_HK][0]=='patch' and index[next(iter(removed))][0]=='world',
            'Forward world Havok delta differs')
    require(ROAD in deps('002be82f4dc6afc9','road_data') and index[ROAD][0]=='level',
            'missing level road reference')
    choices = {'world':removed|deps(GROUND,'solids')|deps(OVERHEAD,'solids'),
               'patch':{PATCH_HK},'level':{ROAD}}
    for r in packs['patch']:
        if r['type']=='scene_object':
            choices['patch'].update(deps(r['id'],'solids'))
    require(all(len(choices[k])==n and all(index[i][0]==k for i in choices[k])
                for k,n in [('world',3),('patch',2),('level',1)]),'unexpected solids providers')
    return choices,dict(main_only_havok=sorted(removed),patch_only_havok=[PATCH_HK],
                        common_edges=len(before&after),road_data=ROAD,
                        ground_solids=sorted(deps(GROUND,'solids')),
                        overhead_control_solids=sorted(deps(OVERHEAD,'solids')))


def packfile(data,start):
    """Validate little-endian binary section bounds and finish fixups, never load objects."""
    blob = memoryview(data)[start:]
    require(len(blob)>=64 and blob[:8]==HK_MAGIC and blob[16] in (4,8) and blob[17]==1,
            'unsupported binary packfile header')
    version, = struct.unpack_from('<I',blob,12)
    count, = struct.unpack_from('<I',blob,20)
    require(1<=count<=16,'invalid section count')
    table = data.find(b'__classnames__\0',start+64,start+512)-start
    require(table>=64,'unrecognized section header location')
    sections = []
    for stride in (48,64):
        trial = []
        for i in range(count):
            at = table+i*stride
            if at+48>len(blob) or blob[at:at+2]!=b'__':
                break
            label = bytes(blob[at:at+19]).split(b'\0')[0].decode('ascii','replace')
            offset,*parts = struct.unpack_from('<7I',blob,at+20)
            if (parts!=sorted(parts) or offset+parts[-1]>len(blob) or
                    offset<table+stride*count or any(offset<b and a<offset+parts[-1]
                    for _,a,b,_ in trial)):
                break
            trial.append((label,offset,offset+parts[-1],parts))
        if len(trial)==count:
            sections = trial
            break
    require(sections,'unrecognized section bounds')
    classes = Counter()
    objects = [{} for _ in sections]
    for section,(_,offset,_,parts) in enumerate(sections):
        # Finish records: object offset in this section, class-name section and string offset.
        require(parts[3]-parts[2]<=12*200000,'oversize finish table')
        for at in range(offset+parts[2],offset+parts[3]-11,12):
            obj,sec,name = struct.unpack_from('<3I',blob,at)
            if obj==0xffffffff:
                break
            require(obj<parts[0] and sec<count,'out-of-range finish fixup')
            label,base,_,limits = sections[sec]
            require(label=='__classnames__' and name<limits[0],'invalid finish name reference')
            raw = bytes(blob[base+name:base+min(name+128,limits[0])])
            require(b'\0' in raw,'unterminated finish name')
            kind = raw.split(b'\0')[0].decode('ascii','replace')
            require(obj not in objects[section],'duplicate finish offset')
            objects[section][obj] = kind
            classes[kind]+=1
    # A global pointer fixup can target the exact start of a finished shape.
    # The closest preceding finish record is context, not proof of ownership.
    links = Counter()
    for sec,(_,offset,_,parts) in enumerate(sections):
        starts = sorted(objects[sec])
        require(parts[2]-parts[1]<=12*500000,'oversize global fixup table')
        for at in range(offset+parts[1],offset+parts[2]-11,12):
            src,dest,target = struct.unpack_from('<3I',blob,at)
            if src==0xffffffff:
                break
            require(src+blob[16]<=parts[0] and dest<count and target<sections[dest][3][0],
                    'out-of-range global fixup')
            kind = objects[dest].get(target,'')
            idx = bisect_right(starts,src)-1
            if idx>=0 and ('Shape' in kind or 'RigidBody' in kind) and src-starts[idx]<1024:
                links[objects[sec][starts[idx]],src-starts[idx],kind]+=1
    contexts = [dict(prior_finish=k,relative_offset=d,exact_destination=t,count=n)
                for (k,d,t),n in links.most_common(48)]
    return dict(version=version,pointer_bytes=blob[16],shape_fixup_contexts=contexts,
                sections=[dict(name=n,offset=start+a,size=b-a) for n,a,b,_ in sections],
                finish_classes=dict(classes.most_common(80)))


# Conservative byte prefilter for consecutive little-endian floats. Forward
# X,Z in [512,2048), Y in [32,128). Lookahead also checks unaligned starts.
XYZ = re.compile(rb'(?=...\x44...\x42...\x44)',re.S)


def coordinates(data):
    for i,m in enumerate(XYZ.finditer(data)):
        require(i<2_000_000,'coordinate evidence budget')
        pos = m.start()
        x,y,z = p = struct.unpack_from('<3f',data,pos)
        if 1450<x<1500 and 57<y<64 and 780<z<820:
            region='crest'
        elif 1560<x<1605 and 51<y<59 and 755<z<800:
            region='mixed'
        else:
            continue
        yield region,pos,p


def spatial(data,anchors):
    """Two measured ground neighborhoods. Require all three vertices for a face-set lead."""
    coords = {p for group in anchors.values() for tri in group.values() for p in tri}
    found = {}
    counts = Counter()
    prior = {}
    pairs = Counter()
    for region,pos,p in coordinates(data):
        counts[region]+=1
        if pos-prior.get(region,-100) in (12,16):
            pairs[str(pos-prior[region])]+=1
        prior[region]=pos
        if p in coords:
            found.setdefault(p,pos)
    return dict(float3_box_hits=counts,adjacent_spacing_bytes=pairs,
                exact_visual_vertices=len(found),
                face_vertex_sets={k:[dict(face=j,offsets=[found[p] for p in tri])
                        for j,tri in group.items() if all(p in found for p in tri)][:12]
                        for k,group in anchors.items()})


def inspect(data,anchors):
    report = dict(sha256=hashlib.sha256(data).hexdigest(),packfiles=[],
                  class_strings_only=sorted({m[0].decode() for m in re.finditer(
                      rb'hk(?:p|np|cd)[A-Za-z0-9_]{2,72}(?=\x00)',data)})[:80])
    for m in re.finditer(HK_MAGIC,data):
        item = dict(offset=m.start())
        try:
            item.update(packfile(data,m.start()))
        except ValueError as e:
            item['unsupported']=str(e)
        report['packfiles'].append(item)
        if len(report['packfiles'])==4:
            report['packfile_limit_reached']=True
            break
    tag = data.find(b'TAG0')
    if tag>=4:
        size = int.from_bytes(data[tag-4:tag],'big') & 0x3fffffff
        if 8<=size<=len(data)-tag+4:
            report['possible_tagfile'] = dict(offset=tag-4,bytes=size)
    try:
        report.update(spatial(data,anchors))
    except ValueError as exc:
        report['spatial_incomplete']=str(exc)
    return report


def extract(cmd,path,flags,selected,anchors,*,analyze=None):
    require(0<len(selected)<=3 and all(re.fullmatch('[0-9a-f]{16}',k) for k in selected),
            'invalid extraction scope')
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)/'read'
        cmd('rpk','extract',path,*['id:'+rid for rid in sorted(selected)],'-o',folder,*flags)
        doc = json.loads((folder/'pack.json').read_text(encoding='utf-8'))
        doc['resources'] = [r for r in doc['resources'] if 'file' in r]
        rows = {r['id']:r for r in doc['resources']}
        require(set(rows)==selected,'extraction set differs')
        resources = summarize_manifest(doc,folder)['resources']
        for r in resources:
            row = rows[r['id']]
            require(row['content']=='raw' and r['payload_id_matches'] and
                    r['stored_bytes']<=128*1024**2,'invalid physics resource header or size')
            r['names'] = row['names'][:3]
            r['dependency_count']=len(r.pop('dependencies'))
            raw = (folder/row['file']).read_bytes()
            r.update(inspect(raw,anchors) if analyze is None else analyze(r,raw))
        return resources
