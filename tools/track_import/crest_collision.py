# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only, exact Forward physics subpart audit. Never serialize a collider."""
from collections import Counter
import hashlib
import json
import math
import mmap
import re
import struct

import contact_geometry as cg
import crest_lift
import crest_section as crest
from road_tags import Tags
from track_import import require
from world_support import vertical_gaps

WORLD = '000a8d7dfa09480a'
PATCH = '000a8fafc3a5c9e7'
CHAIN = ((3,'systems',4),(4,'rigidBodies',50),(50,'shape',51),
         (51,'childShape',52),(52,'meshstorage',53),(51,'code',54))
CLASSES = {3:'hkpPhysicsData',4:'hkpPhysicsSystem',50:'hkpRigidBody',51:'hkpMoppBvTreeShape',
           52:'evoExtendedMeshShape',53:'evoExtendedMeshShapeevoTriangleSubpartStorage',54:'hkpMoppCode'}


def decode(raw,record=None):
    """Object numbers only apply to the two pinned payloads."""
    metadata = []
    def observe(obj,key,kind,count,start,end,values):
        if obj not in CLASSES or not re.search(
                'aabb|transform|strid|extrusion|radius|offset|numVert|numTri|filterInfo|userData|'
                'typeAndFlags|friction|restitution|weldingType|flipAlternate|motionType|shapeInfo',key,re.I):
            return
        if 3<=kind<=7 and 0<end-start<=64:
            values = list(struct.unpack('<%df'%((end-start)//4),raw[start:end]))
            if not all(math.isfinite(x) for x in values):
                values = []
        if values and len(metadata)<128:
            metadata.append(dict(object=obj,member=key,count=count,first=values))
    reader = Tags(raw,[],observe)
    tags = reader.parse()
    require(tags['complete'] and tags['version']==4 and tags['sdk']=='hk_2013.1.0-r1'
            and not tags['trailing_bytes'],'tag walk differs')
    require(len(reader.objects)>54 and all(reader.objects[i]==c for i,c in CLASSES.items())
            and all((key,j) in reader.links[i] for i,key,j in CHAIN),'physics chain differs')
    arrays = {}
    def field(obj,key,count,kind):
        f, = [x for x in reader.arrays if x['object']==obj and x['member']==key]
        require(f['count']==count and f['kind']==kind,'unexpected '+key)
        first,end = f['start'],f['end']
        arrays[key] = dict(start=first,end=end,count=count,
                           sha256=hashlib.sha256(raw[first:end]).hexdigest())
        if kind==2:
            reader.pos = first
            values = [reader.number() for _ in range(count)]
            require(reader.pos==end,'packed array size mismatch')
            return values
        return raw[first:end]
    xyz = field(53,'vertices',2323,4)
    require(len(xyz)==2323*12,'unexpected vertex storage')
    pts = list(struct.iter_unpack('<3f',xyz))
    require(all(math.isfinite(c) and abs(c)<100000 for p in pts for c in p),'invalid coordinates')
    words = field(53,'indices32',18140,2)
    faces = [tuple(words[i:i+3]) for i in range(0,len(words),4)]
    require(all(0<=v<len(pts) for face in faces for v in face),'corner outside subpart')
    materials = field(53,'materialIndices',4535,1)
    field(52,'weldingInfo',4535,2)
    field(54,'data',39370,1)
    info = dict(chain=CHAIN,classes=CLASSES,fields=metadata,arrays=arrays,
                fourth_word_histogram=Counter(words[3::4]).most_common(12),
                material_histogram=Counter(materials).most_common(32),
                runtime_registration_verified=False,physical_edit=False)
    if record is not None:
        info["route"] = route_predictions(reader,raw,record)
    return info,pts,faces,materials



def route_predictions(reader,raw,record,*,geometry_only=()):
    """Project loaded wheels. Explicit zero-load XZ checks have a separate output.

    No unloaded point can enter hits or the loaded count. The optional
    points go through the same bounds, triangle and ambiguity checks.

    Check for a natural control where the providers differ. No guessed shape
    keys, registration, or application of undocumented instance transforms.
    """
    contacts = {}
    for c in record['weighted_contacts']:
        if c['weight']>0:
            contacts.setdefault((c['sample'],c['wheel']),set()).add(c['kind'])
    wheels = {(w['sample'],w['wheel']):w['position'] for w in record['wheels']
              if w['load_N']>0 and (w['sample'],w['wheel']) in contacts}
    require(0<len(wheels)<=2400,'unexpected route coverage')
    result = dict(loaded=len(wheels),skipped=[],bodies=[],hits={},runtime_hit_verified=False)
    checks = {}
    if geometry_only:
        require(len(geometry_only)<=2,'too many geometric control points')
        for k in geometry_only:
            label = '%d/%d'%k
            rows = [w for w in record['wheels'] if (w['sample'],w['wheel'])==k]
            require(len(rows)==1 and rows[0]['load_N']==0 and k not in wheels,
                    f'{label} expected one zero-load wheel for geometric projection')
            p = rows[0]['position']
            require(len(p)==3 and all(math.isfinite(x) for x in p),f'{label} invalid position')
            checks[label] = dict(position=p,load_N=0,contact_eligible=False,hits=[])
            wheels[k] = p
        result['geometry_only'] = checks
    def child(i,key,cls):
        j, = [ref for k,ref in reader.links[i] if k==key]
        require(reader.objects[j]==cls,'unexpected '+key)
        return j
    bodies = sorted(j for k,j in reader.links[4] if k=='rigidBodies')
    require(len(bodies)<=64,'unexpected body count')
    for body in bodies:
        try:
            require(reader.objects[body]==CLASSES[50],'unexpected body type')
            tree = child(body,'shape',CLASSES[51])
            mesh = child(tree,'childShape',CLASSES[52])
            storage = child(mesh,'meshstorage',CLASSES[53])
            code = child(tree,'code',CLASSES[54])
            fields = {}
            for obj,key,kind in [(storage,'vertices',4),(storage,'indices32',2),
                                 (storage,'materialIndices',1),(mesh,'weldingInfo',2),(code,'data',1)]:
                f, = [a for a in reader.arrays if a['object']==obj and a['member']==key and a['kind']==kind]
                fields[key] = f
            def payload(key):
                f = fields[key]
                return raw[f['start']:f['end']]
            n = fields['materialIndices']['count']
            require(fields['vertices'].get('components')==3 and 1<=n<=65536 and
                    fields['indices32']['count']==4*n and fields['weldingInfo']['count']==n,
                    'unsupported arrays')
            pts = list(struct.iter_unpack('<3f',payload('vertices')))
            require(all(math.isfinite(c) and abs(c)<100000 for p in pts for c in p),'invalid XYZ')
            bounds = [(min(v),max(v)) for v in zip(*pts)]
            nearby = {k:p for k,p in wheels.items()
                      if all(lo-1<=x<=hi+1 for x,(lo,hi) in zip(p,bounds))}
            hashes = {k:hashlib.sha256(payload(k)).hexdigest() for k in fields}
            if nearby:
                reader.pos = fields['indices32']['start']
                faces = []
                for _ in range(n):
                    face = tuple(reader.number() for _ in range(3))
                    reader.number()
                    require(all(0<=v<len(pts) for v in face),'index range')
                    faces.append(face)
                require(reader.pos==fields['indices32']['end'],'index size')
                materials = payload('materialIndices')
                for k,p in nearby.items():
                    for h in vertical_gaps(pts,faces,p):
                        label = '%d/%d'%k
                        row = checks.get(label)
                        if row is None:
                            row = result['hits'].setdefault(label,dict(kinds=sorted(contacts[k]),hits=[]))
                        i = h['face']
                        row['hits'].append(dict(body=body,face=i,material=materials[i],
                                                y=p[1]-h['wheel_minus_visual_y']))
            result['bodies'].append(dict(body=body,storage=storage,arrays=hashes))
        except ValueError as exc:
            result['skipped'].append(dict(body=body,reason=str(exc)))
    return result


def compare_route(a,b):
    """Do not turn a missing layer, an edge tie or a material ID into a hit."""
    def fingerprints(layer):
        return Counter(tuple(sorted(body['arrays'].items())) for body in layer['bodies'])
    before,after = fingerprints(a),fingerprints(b)
    summary = Counter()
    examples = []
    for k in sorted(a['hits'].keys() | b['hits'].keys()):
        u,v = (r['hits'].get(k,{}).get('hits',[]) for r in (a,b))
        if len(u)!=1 or len(v)!=1:
            summary['missing_or_ambiguous']+=1
            continue
        diff = v[0]['y']-u[0]['y']
        summary['unique_both']+=1
        if abs(diff)>.002 or u[0]['material']!=v[0]['material']:
            summary['distinguishable_storage']+=1
            if len(examples)<12:
                examples.append(dict(sample_wheel=k,world=u[0],patch=v[0],delta_m=diff,
                                     kinds=a['hits'][k]['kinds']))
    return dict(equal_array_sets=sum((before&after).values()),world_only=sum((before-after).values()),
                patch_only=sum((after-before).values()),observations=summary,examples=examples,
                active_provider=None)


def predict(mesh,observations):
    """Storage-space vertical intersections only. Keep ambiguous edges explicit."""
    _,points,faces,materials = mesh
    rows = []
    gaps = []
    for w in observations:
        hits = list(vertical_gaps(points,faces,w['position']))
        candidates = []
        for h in hits[:8]:
            i = h['face']
            delta = h['wheel_minus_visual_y']-w['above_stock_m']
            candidates.append(dict(triangle=i,vertices=faces[i],material_index=materials[i],
                                   stock_minus_candidate_m=delta))
        if len(hits)==1:
            gaps.append(candidates[0]['stock_minus_candidate_m'])
        rows.append(dict(sample=w['sample'],wheel=w['wheel'],position=w['position'],
                         intersections=len(hits),first=candidates))
    return dict(rows=rows,unique_stock_minus_candidate_m=cg.distribution(gaps),
                runtime_hit_verified=False,shape_key_mapping_verified=False)


def preview(mesh,at,shift,peak,ground,observations):
    """Evaluate the proposed Y changes on decoded coordinates in RAM only."""
    info,pts,faces,materials = mesh
    x,y,z = at(shift)
    fx,_,fz = at(shift+1)
    fx,fz = fx-x,fz-z
    moved = list(pts)
    edits = set()
    for i,(px,py,pz) in enumerate(pts):
        d = (px-x)*fx+(pz-z)*fz
        side = (px-x)*fz-(pz-z)*fx
        dy = crest_lift.profile(d,side,0,peak)
        if dy and abs(py-(y-.34+.04*(d+shift)))<1:
            moved[i]=(px,py+dy,pz)
            edits.add(i)
    local = {i:f for i,f in enumerate(faces) if any(v in edits for v in f)}
    labels,edges = cg.components(local,pts)
    probes = []
    for d in range(-16,17):
        for side in (-.85,.85):
            px,py,pz = at(d+shift,side)
            query = (px,py-.34+.04*(d+shift),pz)
            probes.append((d,(px,crest.height(*ground,query),pz)))
    height = max(p[1] for p in pts)
    # Interpret an explicit mesh AABB only in storage coordinates. Its
    # containment does not certify any MOPP node or the runtime broad phase.
    bounds = {m['member']:m['first'] for m in info.get('fields',[]) if m['object']==52}
    limits = None
    if 'aabbCenter' in bounds and 'aabbHalfExtents' in bounds:
        c,h = bounds['aabbCenter'],bounds['aabbHalfExtents']
        if len(c)>=3 and len(h)>=3 and min(h[:3])>=0:
            def outside(points):
                return sum(any(abs(p[j]-c[j])>h[j] for j in range(3)) for p in points)
            limits = dict(stock_outside=outside(pts),proposed_outside=outside(moved))
    report = dict(hypothetical_only=True,storage_aabb=limits,mopp_validated=False,affected_vertices=len(edits),affected_faces=len(local),
                  above_stored_vertex_max=sum(moved[i][1]>height for i in edits),
                  materials=Counter(materials[i] for i in local),shared_edges=edges[2],
                  nonmanifold_edges=sum(n for k,n in edges.items() if k>2),
                  original_grade=cg.coverage(pts,local,labels,probes))
    gaps,errors,indices = [],[],Counter()
    for w in observations:
        if w['planned_delta_m']<.08:
            continue
        p = w['position']
        hits = list(vertical_gaps(pts,faces,p))
        raised = list(vertical_gaps(moved,faces,p))
        if len(hits)!=1 or len(raised)!=1 or hits[0]['face']!=raised[0]['face']:
            continue
        face = hits[0]['face']
        indices[materials[face]]+=1
        gap = hits[0]['wheel_minus_visual_y']
        gaps.append(gap-w['above_stock_m'])
        errors.append(gap-raised[0]['wheel_minus_visual_y']-w['planned_delta_m'])
    report.update(high_samples=sum(w['planned_delta_m']>=.08 for w in observations),
                  unique_hit_materials=indices,stock_visual_minus_candidate_m=cg.distribution(gaps),
                  proposed_lift_minus_visual_lift_m=cg.distribution(errors))
    return report


def trace_span(pack,cmd,raw,resource=WORLD):
    """Confirm the provider's absolute span against both TOC and payload."""
    with pack.open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
        offset = data.find(raw[:24])
        require(offset>=0 and data[offset:offset+len(raw)]==raw,'physics bytes differ')
    row = json.loads(cmd('rpk','locate',pack,str(offset)))['resource']
    require(row and row['id']==resource and row['offset']==offset and row['size']==len(raw)
            and row['payload_id_matches_toc'],'physics TOC mismatch')
    return offset


def read_coverage(lines,info,offset,resource=WORLD):
    """Count distinct bytes observed per serialized field, including split reads."""
    spans = []
    for line in lines:
        m = re.search(r'RpkTrace: id=(\w+) file-offset=(\d+) resource-offset=(\d+) bytes=(\d+)',line)
        if m and m[1]==resource:
            absolute,start,n = map(int,m.groups()[1:])
            require(absolute==offset+start,'unexpected trace offset')
            spans.append((start,start+n))
    def covered(field):
        first,end = field['start'],field['end']
        size = 0
        for lo,hi in sorted(spans):
            size += max(0,min(hi,end)-max(lo,first))
            first = max(hi,first)
        return dict(observed=size,size=end-field['start'])
    events = sum('RpkTrace: id=' in l for l in lines)
    return dict(provider=resource,reads=len(spans),total_events=events,limit_reached=events>=64,
                trace_enabled=any("RpkTrace: enabled path=" in l for l in lines),
                header_verified=any('header=verified' in l and resource in l for l in lines),
                fields={k:covered(f) for k,f in info['arrays'].items()},
                registration_verified=False)
