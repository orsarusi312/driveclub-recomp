# SPDX-License-Identifier: GPL-2.0-or-later
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import vehicle_body_lift as lift
import vehicle_star as star


class VariantTests(unittest.TestCase):
    def test_star_closed_oriented_and_fills_draw(self):
        mesh = star.sculpture()
        pos, idx = mesh['positions'], mesh['indices']
        self.assertEqual((len(pos),len(idx)), (9348,42456))
        self.assertEqual(set(idx),set(range(len(pos))))
        edges = set()
        for i in range(0,len(idx),3):
            a,b,c = idx[i:i+3]
            u,v = [[pos[k][j]-pos[a][j] for j in range(3)] for k in (b,c)]
            cross = [u[j-2]*v[j-1]-u[j-1]*v[j-2] for j in range(3)]
            for k in (a,b,c):
                self.assertGreater(sum(x*y for x,y in zip(cross,mesh['normals'][k])),0)
            for s,t in ((a,b),(b,c),(c,a)):
                edge = (tuple(pos[s]),tuple(pos[t]))
                self.assertNotIn(edge,edges)
                edges.add(edge)
        self.assertTrue(all((b,a) in edges for a,b in edges))

    def test_material_hints_only_use_complete_prior_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'fixture'
            path.write_bytes(b'X'*20 + struct.pack('<QQ',11,12))
            row = dict(source_file_spans=[dict(offset=0, size=36)], mesh_record_offsets=[20,29,36])
            hints = lift.material_hints(path, row, '000000000000000b  A\n000000000000000c  B\n')
            self.assertEqual([h['name'] for h in hints], [None, 'A', 'B'])

    def test_only_expected_car(self):
        with patch.object(lift, 'dc', return_value='Asset   ferrari_458_italia\n  other.rpk\n') as cmd:
            with self.assertRaisesRegex(ValueError, 'fe_458'):
                lift.vehicle_files('dcmod', {}, range(5))
            cmd.return_value += '  VEHICLES/FERRARI_458_ITALIA.RPK\n'
            self.assertIn(lift.PACK, lift.vehicle_files('dcmod', {}, range(5)))


@unittest.skipUnless(os.environ.get('DCMOD') and os.environ.get('TRACK_FIXTURE'), 'requires dcmod fixture')
class LiftTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.exe = os.environ['DCMOD']
        self.source = self.root/'stock.rpk'
        self.out = self.root/'out'

    def cli(self, *args):
        return subprocess.check_output([self.exe, *map(str,args)], text=True)

    def build(self, overlap=False, half=False, opaque=False):
        folder = self.root/'src'
        self.cli('rpk', 'extract', os.environ['TRACK_FIXTURE'], '-o', folder)
        file = folder/'pack.json'
        doc = json.loads(file.read_text())
        fmt, pos, attr, index, mesh = doc['resources']
        doc['root'] = mesh['id'] = lift.BODY[:16]
        mesh['names'] = ['BODYShape']
        fid = '0002874b47ba4c22' if half else '0002ea626d3b6d17'
        pos['deps'] = [fid]
        doc['resources'].append(dict(fmt, id=fid, order=5, file='position-format.res'))
        (folder/'position-format.res').write_bytes(b'EVOSLITL'+struct.pack('<QI',int(fid,16),1)+
                                                   bytes([1,1,9,0,0,0]))
        count = 9400
        body_first = 12
        data = bytearray(b'EVOSLITL'+struct.pack('<QI',int(mesh['id'],16),1))
        draws = bytearray()
        ib = bytearray()
        for i in range(5):
            lo, size, n = (body_first,9348,42456) if i == 4 else (i*3,3,3)
            if overlap and i == 3:
                lo = 11
            first = len(ib)//2
            ib.extend(struct.pack(f'<{n}H', *(lo+j%size for j in range(n))))
            # Last two parts inherit the same explicit mentions.
            if i < 4:
                data += struct.pack('<QQQ', *(int(v,16) for v in mesh['deps']))
            data += struct.pack('<BBIIII',2,3,lo,lo+size-1,first,n)
            draws += struct.pack('<5I',3,lo,0,first,n)
        (folder/mesh['file']).write_bytes(data+draws)
        attribute = struct.pack('<Iff',511<<10,0,0)
        if opaque:
            fields = [(5,9,1),(5,9,3),(2,15,0),(5,8,0),(6,19,0),(5,15,6)]
            path = folder/fmt['file']
            path.write_bytes(path.read_bytes()[:20]+bytes([len(fields)])+
                             b''.join(bytes((*f,0,0)) for f in fields))
            attribute = struct.pack('<24sIff8s', b'preserved',0xc0000000,0,0,b'opaque!!')
        for row, stride, payload in (
                (pos,12,b''.join(struct.pack('<3e6s', i/count, i%2, i%3, b'opaque') if half else
                                 struct.pack('<3f',i/count,i%2,i%3) for i in range(count))),
                (attr,len(attribute),attribute*count),
                (index,2,ib)):
            path = folder/row['file']
            path.write_bytes(path.read_bytes()[:22]+struct.pack('<HI',stride,len(payload)//stride)+payload)
        file.write_text(json.dumps(doc))
        self.cli('rpk','build',folder,'-o',self.source)

    def compare(self, half):
        self.build(half=half)
        original = self.source.read_bytes()
        report = lift.prepare(self.exe,self.source,self.out,env=None)
        self.assertEqual(report['peers_checked'],4)
        self.assertEqual(self.source.read_bytes(),original)
        self.assertEqual((self.out/'control/mods'/lift.PACK).read_bytes(),original)
        slot = json.loads((self.out/'stock-body.json').read_text())['slots'][0]
        self.assertFalse(slot['independent_buffer_mentions'])
        start = slot['source_file_spans'][1]['offset']+28+12*12
        marker = self.out/'marker/mods'/lift.PACK
        expected = bytearray(original)
        for i in range(9348):
            struct.pack_into('<e' if half else '<f',expected,start+i*12+(2 if half else 4),i%2+0.5)
        self.assertEqual(marker.read_bytes(), expected)
        traces = [(self.out/label/'trace.txt').read_bytes() for label in ('control','marker')]
        self.assertNotEqual(*traces)
        self.assertTrue(all(b'\r' not in t and t.startswith(b'rpk-trace-v2\n') for t in traces))
        expected[0] ^= 1
        marker.write_bytes(expected)
        with self.assertRaisesRegex(ValueError, 'outside planned'):
            lift.check_bytes(self.source,marker,[(start,expected[start:start+9348*12])])
        with self.assertRaises(FileExistsError):
            lift.prepare(self.exe,self.source,self.out,env=None)

    def test_float_lift(self):
        self.compare(False)

    def test_half_lift_preserves_opaque_data(self):
        self.compare(True)

    def test_overlap_aborts_before_staging(self):
        self.build(overlap=True)
        with self.assertRaisesRegex(ValueError, 'position span shared'):
            lift.prepare(self.exe,self.source,self.out,env=None)
        self.assertFalse((self.out/'marker').exists())

    def check_star(self, half):
        self.build(half=half,opaque=True)
        stock = self.source.read_bytes()
        report = lift.prepare(self.exe,self.source,self.out,env=None,star=True)
        self.assertTrue(report['readback_verified'])
        self.assertFalse(report['runtime_verified'])
        self.assertEqual(stock,self.source.read_bytes())
        self.assertEqual(stock,(self.out/'control/mods'/lift.PACK).read_bytes())
        modified = (self.out/'marker/mods'/lift.PACK).read_bytes()
        self.assertEqual(len(stock),len(modified))
        (pos,npos),(attr,nattr),(ib,nib) = report['edit_spans']
        self.assertEqual((npos,nattr,nib),(9348*12,9348*44,42456*2))
        restored = bytearray(modified)
        for i in range(9348):
            off = attr+i*44
            self.assertEqual(struct.unpack_from('<I',modified,off+24)[0]>>30,3)
            restored[off+24:off+36] = stock[off+24:off+36]
            off = pos+i*12
            width = 6 if half else 12
            restored[off:off+width] = stock[off:off+width]
        restored[ib:ib+nib] = stock[ib:ib+nib]
        self.assertEqual(bytes(restored),stock)
        actual = struct.unpack_from('<42456H',modified,ib)
        self.assertEqual((min(actual),max(actual)),(12,9359))
        self.assertEqual(actual[:3],(12,24,23))
        self.assertNotEqual(stock[ib:ib+nib],modified[ib:ib+nib])

    def test_star_float(self):
        self.check_star(False)

    def test_star_half(self):
        self.check_star(True)

    def test_shared_index_or_attribute_rejected(self):
        self.build()
        row = json.loads(self.cli('mesh','scan',self.source,'--target',lift.BODY))['slots'][0]
        for key, message in [('index_buffer','index span shared'), ('attribute_buffer','attribute span shared')]:
            peer = dict(row, target='another', relocation_buffers=[row[key]])
            with self.assertRaisesRegex(ValueError,message):
                star.plan(self.source,self.out,row,[peer],0,self.cli)

    def test_wrong_toc_opaque_overlap_or_unresolved_layout_rejected(self):
        self.build(opaque=True)
        row = json.loads(self.cli('mesh','scan',self.source,'--target',lift.BODY))['slots'][0]
        with self.assertRaisesRegex(ValueError,'TOC'):
            star.attribute_start(self.source,row,lambda *_: '{"resource": null}')
        attr = next(s for s in row['vertex_streams'] if s['selected_attributes'])
        attr['uv_offset'] = 32
        with self.assertRaisesRegex(ValueError,'unsafe attribute'):
            star.attribute_start(self.source,row,self.cli)
        row['blockers'].append('inconsistent_stream_bindings_across_records')
        with self.assertRaisesRegex(ValueError,'unsafe body binding'):
            star.plan(self.source,self.out,row,[],0,self.cli)
