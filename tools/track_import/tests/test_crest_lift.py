# SPDX-License-Identifier: GPL-2.0-or-later
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import crest_lift as lift
import run_world_star as runner
import world_star as world

SAMPLES = [dict(sample=27,center=[1481.479218,60.817325,795.844284]),
           dict(sample=28,center=[1469.163422,61.302935,799.952972])]


def surface(base,step=2,grade=.04):
    at = lift.crest.alignment(SAMPLES)
    points,faces = {},[]
    for d in range(-24,21,step):
        for lateral in (-6,-2,0,2,6):
            k = base+len(points)
            x,_,z = at(d,lateral)
            points[k]=world.XYZ.unpack(world.XYZ.pack(x,60.72+d*grade,z))
            if d+step<=20 and lateral<6:
                faces.extend([(k,k+5,k+1),(k+1,k+5,k+6)])
    return points,faces


class LiftTests(unittest.TestCase):
    def test_bound_failure_cannot_be_clipped_or_exclude_lod(self):
        at = lift.crest.alignment(SAMPLES)
        layer = lift.plane(*surface(0,grade=0),at)
        with self.assertRaisesRegex(ValueError,'four ground'):
            lift.choose({lift.TARGETS[0]:layer},at)
        plans,report = lift.choose(dict.fromkeys(lift.TARGETS,layer),at)
        self.assertIsNone(plans)
        self.assertEqual(report['rejections']['stored Y maximum'],16)

    def test_adjustment_is_common_to_all_layers(self):
        at = lift.crest.alignment(SAMPLES)
        layers = {t:lift.plane(*surface(i*200,step=2 if i<3 else 4,grade=.007),at)
                  for i,t in enumerate(lift.TARGETS)}
        plans,r = lift.choose(layers,at)
        self.assertEqual(len(plans),4)
        self.assertTrue(r['earlier_rejections'])
        self.assertLessEqual(r['max_inter_draw_delta_m'],.04)
        self.assertEqual(lift.profile(16,0,0,.16),0)
        self.assertEqual(lift.profile(0,5.5,0,.16),0)

    def test_alias_rejected(self):
        row = dict(target='a',position_buffer=lift.VB,vertex_first=0,vertex_last=7,
                   source_file_spans=[{},dict(id=lift.VB,offset=100,size=28+35189*16)])
        with self.assertRaisesRegex(ValueError,'shared position'):
            lift.changes([row,dict(row,target='b')],{'a':{3:bytes(4)}})

    @unittest.skipUnless(os.environ.get('DCMOD') and os.environ.get('TRACK_FIXTURE'),'needs dcmod')
    def test_four_draw_rpk_roundtrip_only_y_changes(self):
        def cmd(*args):
            return subprocess.check_output([os.environ['DCMOD'],*map(str,args)],text=True)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        src = root/'source'
        cmd('rpk','extract',os.environ['TRACK_FIXTURE'],'-o',src)
        doc = json.loads((src/'pack.json').read_text())
        resources = doc['resources']
        fmt,vb,attr,ib,mesh = resources
        def header(row):
            return b'EVOSLITL'+struct.pack('<QI',int(row['id'],16),1)
        (src/fmt["file"]).write_bytes(header(fmt)+bytes([1,5,8,0,0,0]))
        vb.update(id=lift.VB,deps=['00021bb5417fb6e5'])
        resources.pop()
        xyz = dict(fmt,id=vb['deps'][0],order=4,file='posfmt.res')
        resources.append(xyz)
        (src/xyz['file']).write_bytes(header(xyz)+bytes([2,1,9,0,0,0,2,15,0,0,0]))
        vertex = bytearray(35189*16)
        indices = []
        for i,t in enumerate(lift.TARGETS):
            lo = 22542+200*i
            pts,faces = surface(lo)
            for v,p in pts.items():
                struct.pack_into('<3fI',vertex,v*16,*p,511<<10)
            row = dict(mesh,id=t[:16],names=[t.split('_',2)[2]],order=len(resources),
                       deps=[vb['id'],attr['id'],ib['id']],file=f'mesh{i}.res')
            resources.append(row)
            records,draws = bytearray(),bytearray()
            for j,end,idx in [(0,2,[0,1,2]),(lo,max(pts),[v for f in faces for v in f])]:
                records+=struct.pack('<3QBB4I',*(int(r,16) for r in row['deps']),2,3,j,end,len(indices),len(idx))
                draws+=struct.pack('<5I',3,j,0,len(indices),len(idx))
                indices.extend(idx)
            (src/row['file']).write_bytes(header(row)+records+draws)
        scene = dict(mesh,id=lift.SCENE,order=len(resources),deps=[t[:16] for t in lift.TARGETS],file='scene.res')
        resources.append(scene)
        (src/'scene.res').write_bytes(header(scene))
        doc['root']=lift.SCENE
        for r,n,raw in [(vb,16,vertex),(ib,2,struct.pack(f'<{len(indices)}H',*indices)),
                        (attr,8,bytes(8*35189))]:
            (src/r['file']).write_bytes(header(r)+struct.pack('<HHI',0,n,len(raw)//n)+raw)
        (src/'pack.json').write_text(json.dumps(doc))
        stock = root/'test.rpk'
        cmd('rpk','build',src,'-o',stock)
        scan,verify = runner.pack_tools(cmd,[])
        rows = scan(stock)['slots']
        decoded = {}
        for row in rows:
            if row['target'] in lift.TARGETS:
                lift.validate(row,rows,set(),row)
                with self.assertRaisesRegex(ValueError,'competing'):
                    lift.validate(row,rows,{lift.VB},row)
                decoded[row['target']]=world.decode(stock,row)
        self.assertEqual(len(decoded),4)
        start = rows[0]['source_file_spans'][1]['offset']+28
        before = stock.read_bytes()
        out = root/'lift.rpk'
        result = lift.stage(stock,out,rows,decoded,SAMPLES,scan,verify)
        self.assertTrue(result['staged'])
        self.assertEqual(stock.read_bytes(),before)
        changed = {i-start for i,(a,b) in enumerate(zip(before,out.read_bytes(),strict=True)) if a!=b}
        self.assertTrue(changed)
        self.assertTrue(all(4<=i%16<8 and 22542<=i//16<23342 for i in changed))

        # A second, differently named local position allocation must work
        # through explicit roles without widening the legacy main-pack gate.
        original=vb['id']
        vb['id']='0003123456789abc'
        (src/vb['file']).write_bytes(header(vb)+struct.pack('<HHI',0,16,35189)+vertex)
        roles={}
        for i,t in enumerate(lift.TARGETS):
            m=next(r for r in resources if r['id']==t[:16])
            m['deps'][0]=vb['id']
            m['id']=f'0008{i+1:012x}'
            scene['deps'][i]=m['id']
            raw=(src/m['file']).read_bytes()
            raw=raw[20:].replace(struct.pack('<Q',int(original,16)),struct.pack('<Q',int(vb['id'],16)))
            (src/m['file']).write_bytes(header(m)+raw)
            roles[t]=m['id']+'_'+t.split('_',1)[1]
        (src/'pack.json').write_text(json.dumps(doc))
        alt=root/'update.rpk'
        cmd('rpk','build',src,'-o',alt)
        peers=scan(alt)['slots']
        by_name={r['target']:r for r in peers}
        at=lift.crest.alignment(SAMPLES)
        layers={k:world.decode(alt,by_name[name]) for k,name in roles.items()}
        edits,meta=lift.choose({k:lift.plane(*v,at) for k,v in layers.items()},at)
        readback={}
        lift.stage_plan(alt,root/'update-lift.rpk',peers,layers,edits,meta,scan,verify,readback,roles=roles)
        self.assertEqual(set(readback),set(lift.TARGETS))
        self.assertEqual(set(meta['changed_rows']),set(roles.values()))
        self.assertEqual(stock.read_bytes(),before)
