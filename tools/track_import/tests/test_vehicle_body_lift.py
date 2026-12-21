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

    def build_report_layout(self):
        """Original synthetic data with the reported Ferrari counts and boundaries."""
        self.build(opaque=True)
        folder = self.root/'src'
        file = folder/'pack.json'
        doc = json.loads(file.read_text())
        fmt, pos, attr, index, mesh, _ = doc['resources']
        pos['id'], attr['id'], index['id'] = mesh['deps'] = [
            '000358697e5a4690', '0003bb8ab8d7f798', '0004ba5ff2875f1a']
        fmt['id'] = '000259825123d157'
        attr['deps'] = [fmt['id']]
        for row in (fmt, pos, attr, index):
            path = folder/row['file']
            data = bytearray(path.read_bytes())
            struct.pack_into('<Q', data, 8, int(row['id'], 16))
            if row is not fmt:
                n = 524283 if row is index else 37433
                struct.pack_into('<I', data, 24, n)
                stride, = struct.unpack_from('<H', data, 22)
                if row is attr:
                    struct.pack_into('<I', data, 28+24, 0xc0000000 | (511<<10))
                data = data[:28] + data[28:28+stride]*n
            path.write_bytes(data)
        data = bytearray(3309)
        data[:20] = (folder/mesh['file']).read_bytes()[:20]
        ib = bytearray((folder/index['file']).read_bytes())
        spans = [(0,3,0,3), (3,3,3,3), (6,3,6,3), (10054,328,8322,960),
                 (706,9348,9282,42456), (646,60,51738,204)]
        ids = [int(v,16) for v in mesh['deps']]
        for i, (lo, size, first, count) in enumerate(spans):
            struct.pack_into(f'<{count}H', ib, 28+2*first, *(lo+j%size for j in range(count)))
            for at in ([190,725,1272,2065] if i == 4 else [52+32*i if i < 4 else 2200]):
                if at == 725:  # omit the attribute ID in just one block
                    struct.pack_into('<QQ', data, at-16, ids[0], ids[2])
                elif i not in (1,2,3):
                    struct.pack_into('<QQQ', data, at-24, *ids)
                struct.pack_into('<BBIIII', data, at, 2,3,lo,lo+size-1,first,count)
            struct.pack_into('<5I', data, 2957+(i-4)*20, 3,lo,0,first,count)
        (folder/mesh['file']).write_bytes(data)
        (folder/index['file']).write_bytes(ib)
        file.write_text(json.dumps(doc))
        self.source = self.root/'reported.rpk'
        self.cli('rpk','build',folder,'-o',self.source)

    def test_star_conflicting_attributes_only_changes_exclusive_xyz_and_indices(self):
        self.build_report_layout()
        stock = self.source.read_bytes()
        with patch.object(star, 'attribute_start', side_effect=AssertionError):
            report = lift.prepare(self.exe,self.source,self.out,env=None,star=True)
        slot = json.loads((self.out/'stock-body.json').read_text())['slots'][0]
        self.assertEqual(set(slot['blockers']), {star.INCONSISTENT, star.SHARED})
        self.assertFalse(slot['compatible'])
        self.assertTrue(slot['partial_layout'])
        hints = json.loads((self.out/'binding-records.json').read_text())
        self.assertEqual([h['mentions']['attribute_buffer']['explicit_in_block'] for h in hints],
                         [True,False,True,True])
        self.assertEqual(report['write_mode'], 'xyz-indices')
        self.assertTrue(report['attributes_preserved'])
        self.assertTrue(report['readback_verified'])
        self.assertFalse(report['runtime_verified'])
        self.assertEqual(self.source.read_bytes(),stock)
        self.assertEqual((self.out/'control/mods'/lift.PACK).read_bytes(),stock)
        marker = self.out/'marker/mods'/lift.PACK
        modified = bytearray(marker.read_bytes())
        vb, ib = slot['source_file_spans'][1:]
        start, first = vb['offset']+28+706*12, ib['offset']+28+9282*2
        self.assertEqual(report['edit_spans'], [[start,112176],[first,84912]])
        mesh = star.native_winding(star.glb.read_glb(self.out/'star.glb'))
        self.assertEqual(struct.unpack_from('<42456H',modified,first),
                         tuple(706+i for i in mesh['indices']))
        for at, length in report['edit_spans']:
            self.assertNotEqual(modified[at:at+length],stock[at:at+length])
            modified[at:at+length] = stock[at:at+length]
        self.assertEqual(modified,stock)
        # Inherited shading data differs from the authored normals and UVs.
        exported = star.glb.read_glb(self.out/'readback.glb')
        self.assertEqual(exported['positions'],mesh['positions'])
        self.assertEqual(exported['indices'],mesh['indices'])
        self.assertNotEqual(exported['normals'],mesh['normals'])
        self.assertNotEqual(exported['uvs'],mesh['uvs'])

    def test_conflicting_attributes_still_require_exact_disjoint_geometry(self):
        self.build_report_layout()
        rows = json.loads(self.cli('mesh','scan',self.source))['slots']
        slot = next(r for r in rows if r['target'] == lift.BODY)
        peers = [r for r in rows if r is not slot]
        star.audit_geometry_only(slot,peers)
        for change in [dict(blockers=slot['blockers']+['unmatched_vertex_stream_in_draw_block']),
                       dict(mesh_record_offsets=[190,725]), dict(position_half_float=True),
                       dict(index_buffer='0004000000000012'), dict(index_first=9283)]:
            with self.assertRaisesRegex(ValueError,'unsafe body binding'):
                star.audit_geometry_only(dict(slot,**change),peers)
        with self.assertRaisesRegex(ValueError,'incomplete'):
            star.audit_geometry_only(slot,peers[:-1])
        for change in [dict(vertex_first=10053),dict(index_first=8323),dict(index_first=-1)]:
            altered = [dict(r,**change) if r['index_first']==8322 else r for r in peers]
            with self.assertRaisesRegex(ValueError,'unsafe .* peer'):
                star.audit_geometry_only(slot,altered)
        for at in (725,2957):
            raw = bytearray(self.source.read_bytes())
            raw[slot['source_file_spans'][0]['offset']+at] ^= 1
            damaged = self.root/'damaged.rpk'
            damaged.write_bytes(raw)
            with self.assertRaisesRegex(ValueError,'mismatch'):
                star.check_records(damaged,self.root,slot,peers)

        # If all four blocks name the attribute explicitly the stale report
        # must not authorize this plan.
        raw = bytearray(self.source.read_bytes())
        struct.pack_into('<Q',raw,slot['source_file_spans'][0]['offset']+725-24,
                         int(slot['attribute_buffer'],16))
        damaged.write_bytes(raw)
        with self.assertRaisesRegex(ValueError,'attribute mentions'):
            star.check_records(damaged,self.root,slot,peers)

    def test_report_peer_mix_and_independent_index_limits(self):
        self.build_report_layout()
        slot = json.loads(self.cli('mesh','scan',self.source,'--target',lift.BODY))['slots'][0]
        # 27 share both resources, one shares only XYZ and 209 only the IB.
        # WINDOW_B2's range is valid only against its own, different IB.
        peers = []
        for i in range(237):
            pos = slot['position_buffer'] if i < 28 else 'other-vb'
            peers.append(dict(target=f'peer{i}', position_buffer=pos, relocation_buffers=[pos],
                              vertex_first=3*i, vertex_last=3*i+2, index_buffer=slot['index_buffer'],
                              index_first=3*i, index_count=3))
        peers[27].update(index_buffer='0004a05e344ee4a1',index_first=524280,index_count=6,
                         vertex_first=37427,vertex_last=37432)
        slot['shared_buffer_slots'] = [r['target'] for r in peers[:28]]
        slot['shared_index_buffer_slots'] = [r['target'] for r in peers if r is not peers[27]]
        star.audit_geometry_only(slot,peers)
        peers[-1]['index_first'] = 51737
        with self.assertRaisesRegex(ValueError,'unsafe index peer'):
            star.audit_geometry_only(slot,peers)
        peers[-1]['index_first'] = 51738
        peers[27]['vertex_first'] = 10053
        with self.assertRaisesRegex(ValueError,'unsafe position peer'):
            star.audit_geometry_only(slot,peers)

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
