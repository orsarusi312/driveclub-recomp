# SPDX-License-Identifier: GPL-2.0-or-later
from collections import Counter
from functools import partial
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import run_world_star as runner
import track_import as glb
import world_sign as sign
import world_star as world
import world_wire as wire
from test_world_wire import route, tube


class SignTests(unittest.TestCase):
    def test_closed_authored_solids_and_float32_seams(self):
        with tempfile.TemporaryDirectory() as tmp:
            points,faces,meta = sign.load(Path(tmp),None)
            self.assertEqual((meta['source_vertices'],meta['source_triangles']),(120,220))
            self.assertEqual((len(points),len(faces)),(152,222))
            self.assertEqual(set(range(152)),{i for f in faces for i in f})
            edges = Counter()
            for f in faces:
                for a,b in zip(f,f[1:]+f[:1]):
                    edges[points[a],points[b]] += 1
            self.assertEqual(len(edges),666)
            for a,b in edges:
                self.assertEqual(edges[b,a],1)
            # T must be left (increasing Z) on approach. Three zeros have open centres.
            for i in (21,26.5,32):
                z = 804.5-(i+2.25-20)*.47
                for f in faces:
                    ys,zs = zip(*(points[j][1:] for j in f))
                    self.assertFalse(min(ys)<70.2<max(ys) and min(zs)<z<max(zs))
            self.assertGreater(points[0][2],points[8][2])
            self.assertTrue(set(range(8)) <= {v for f in faces[:8] for v in f})

    def test_external_glb_and_unsupported_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'external.glb'
            mesh = sign.lettering()
            path.write_bytes(glb.make_glb(mesh))
            self.assertEqual(sign.load(None,path)[:2],sign.load(Path(tmp),None)[:2])
            for n,why in [(3,'fixed triangle'),(12,'capacity'),(6,'duplicate')]:
                with self.assertRaisesRegex(ValueError,why):
                    sign.fit(dict(mesh,indices=mesh['indices']+mesh['indices'][:n]))
            with self.assertRaisesRegex(ValueError,'centre and size'):
                sign.fit(dict(mesh,positions=[(x,y+5,z) for x,y,z in mesh['positions']]))
            with self.assertRaisesRegex(ValueError,'collapsed'):
                sign.fit(dict(mesh,positions=[(x*1e-8,y,z) for x,y,z in mesh['positions']]))

    @unittest.skipUnless(os.environ.get('DCMOD') and os.environ.get('TRACK_FIXTURE'),'requires dcmod fixture')
    def test_fixed_storage_glb_roundtrip(self):
        def cmd(*args):
            return subprocess.check_output([os.environ['DCMOD'],*map(str,args)],text=True)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        src = root/'src'
        cmd('rpk','extract',os.environ['TRACK_FIXTURE'],'-o',src)
        doc = json.loads((src/'pack.json').read_text())
        fmt,pos,attr,ib,mesh = doc['resources']
        mesh.update(id=wire.TARGET[:16],names=['wirePoly628Shape'],deps=[wire.POSITION,attr['id'],sign.INDEX])
        doc['root'] = mesh['id']
        pos['id'],ib['id'] = wire.POSITION,sign.INDEX
        doc['resources'].append(dict(mesh,id=wire.SCENE,order=5,file='scene.res',deps=[mesh['id']]))
        def header(row):
            return b'EVOSLITL'+struct.pack('<QI',int(row['id'],16),1)
        (src/'scene.res').write_bytes(header(doc['resources'][-1]))
        doc['resources'].append(dict(fmt,id=pos['deps'][0],order=6,file='xyz.res'))
        (src/'xyz.res').write_bytes(header(doc['resources'][-1])+bytes([1,1,9,0,0,0]))
        pts,faces = tube(38)
        data = bytearray(8021*12)
        for v,(x,y,z) in pts.items():
            t = ((v-3)//4)/37
            struct.pack_into('<3f',data,12*(v+7863),x,y-.02*t,z-.02*t)
        index = [7863,7864,7865]+[v+7863 for f in faces for v in f]+[8018,8019,8020]
        for row,stride,raw in ((pos,12,data),(attr,12,bytes(len(data))),(ib,2,struct.pack('<672H',*index))):
            path = src/row['file']
            path.write_bytes(header(row)+path.read_bytes()[20:22]+struct.pack('<HI',stride,len(raw)//stride)+raw)
        records,draws = bytearray(),bytearray()
        for lo,hi,start,n in [(7866,8017,3,666),(7863,7865,0,3),(8018,8020,669,3)]:
            records += struct.pack('<3QBB4I',*(int(v,16) for v in mesh['deps']),2,3,lo,hi,start,n)
            draws += struct.pack('<5I',3,lo,0,start,n)
        (src/mesh['file']).write_bytes(header(mesh)+records+draws)
        (src/'pack.json').write_text(json.dumps(doc))
        stock = root/world.PACK
        stock.parent.mkdir()
        cmd('rpk','build',src,'-o',stock)
        scan,verify = runner.pack_tools(cmd,[])
        rows = scan(stock)['slots']
        row,first,last = rows
        self.assertEqual(row['target'],wire.TARGET)
        self.assertIsNone(world.eligible(row,'diamonds'),(row['blockers'],row['vertex_streams']))
        for peer,why in [(dict(first,index_first=1),'shared wire index'),
                         (dict(first,vertex_last=7866),'shared wire XYZ')]:
            with self.assertRaisesRegex(ValueError,why):
                sign.check_ranges(row,[row,peer,last])
        original = stock.read_bytes()
        marker = root/'marker.rpk'
        model = sign.load(root,None)
        def info(*args):
            if args[:2]==('track','files'):
                return '  worlds/canada_road_circuit_02_n_patch.rpk'
            if args[:2]==('rpk','list'):
                if str(args[2]).startswith('@'):
                    return 'mesh  0008000000000033 123 test'
                return cmd('rpk','list',stock)
            if args[:2]==('rpk','extract'):
                return cmd('rpk','extract',stock,'id:'+mesh['id'],*args[4:6])
            return cmd(*args[:4])
        pick = partial(sign.choose,cmd=info,inputs=[None]*5,model=model)
        with patch.object(runner,'SLOT_COUNT',3),patch.object(wire,'SIBLINGS',()), \
                patch.object(wire,'PREVIOUS',wire.TARGET):
            _,aim,_ = runner.prepare(root,stock,marker,route(),{world.PACK:runner.digest(stock)},
                root,scan,verify,pick,stage=partial(sign.stage,model=model))
        self.assertEqual(json.loads((root/'support.json').read_text())['errors'],
                         ['verified W archive unavailable'])
        changed = scan(marker)['slots'][0]
        self.assertEqual(aim['signature'],changed['draw_probe_signature'])
        self.assertNotEqual(aim['signature'].split(':')[-1],row['draw_probe_signature'].split(':')[-1])
        self.assertEqual(world.decode(marker,changed)[1],[tuple(7866+i for i in f) for f in model[1]])
        self.assertEqual(original,stock.read_bytes())
        restored = bytearray(marker.read_bytes())
        _,vb,indices = row['source_file_spans']
        for start,n in ((vb['offset']+28+7866*12,152*12),(indices['offset']+28+6,666*2)):
            self.assertNotEqual(original[start:start+n],restored[start:start+n])
            restored[start:start+n] = original[start:start+n]
        self.assertEqual(restored,original)
