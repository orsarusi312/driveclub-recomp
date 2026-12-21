# SPDX-License-Identifier: GPL-2.0-or-later
import copy
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import vehicle_marker as vm


class HoopTests(unittest.TestCase):
    def test_closed_rings_winding_and_clearance(self):
        mesh = vm.hoops([[-.6, .4, -1], [.6, .8, -.2]])
        self.assertEqual((len(mesh['positions']), len(mesh['indices'])//3), (408, 204))
        self.assertAlmostEqual(max(v[1] for v in mesh['positions']), 1.28)
        self.assertTrue(all(abs(x) < .6 and -1 < z < -.2 for x, y, z in mesh['positions']))
        mapped = vm.native_winding(mesh)
        self.assertNotEqual(mapped['indices'], mesh['indices'])
        self.assertEqual(vm.native_winding(mapped), mesh)
        edges = {}
        for i in range(0, len(mesh['indices']), 3):
            a, b, c = mesh['indices'][i:i+3]
            p, q, r = [mesh['positions'][j] for j in (a,b,c)]
            u, v = [[z[k]-p[k] for k in range(3)] for z in (q,r)]
            n = mesh['normals'][a]
            self.assertGreater(sum(n[k]*(u[k-2]*v[k-1]-u[k-1]*v[k-2]) for k in range(3)), 0)
            for x, y in [(p,q),(q,r),(r,p)]:
                edge = tuple(x), tuple(y)
                edges[edge] = edges.get(edge,0)+1
        self.assertTrue(all(n == 1 and edges.get((b,a)) == 1 for (a,b),n in edges.items()))

    def test_outlier_bounds_and_bad_readback(self):
        for hi in ([.1,1,1], [1,1,0], [2,float('nan'),1], [7,1,1]):
            with self.assertRaises(ValueError):
                vm.hoops([[0,0,0], hi])
        mesh = vm.hoops([[0,0,0], [1,1,1]])
        for field in mesh:
            bad = copy.deepcopy(mesh)
            if field == 'indices':
                bad[field][0] += 1
            else:
                bad[field][0][0] += .1
            with self.assertRaises(ValueError):
                vm.check_roundtrip(mesh, bad, False)


@unittest.skipUnless(os.environ.get('DCMOD') and os.environ.get('TRACK_FIXTURE'), 'requires dcmod fixture')
class VehiclePackTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.exe = os.environ['DCMOD']
        self.source = self.root/'input.rpk'

    def cli(self, *args):
        return subprocess.check_output([self.exe, *map(str,args)], text=True)

    def build(self, half=False, count=240, shared_target=False):
        # Synthetic data at the reported record offsets. Parts 0/1 share
        # mentions, and all five use the same underlying resources here.
        folder = self.root/'src'
        self.cli('rpk', 'extract', os.environ['TRACK_FIXTURE'], '-o', folder)
        file = folder/'pack.json'
        doc = json.loads(file.read_text())
        fmt, pos, attr, index, mesh = doc['resources']
        doc['root'] = mesh['id'] = vm.TARGET[:16]
        mesh['names'] = ['BOOTShape']
        if half:
            pos['deps'] = ['0002874b47ba4c22']
        pos['id'], attr['id'], index['id'] = (vm.STOCK[k] for k in
                                             ('position_buffer', 'attribute_buffer', 'index_buffer'))
        mesh['deps'] = [r['id'] for r in (pos, attr, index)]
        fields = [(5,9,1), (5,9,3), (5,8,0), (2,15,0), (6,19,0), (5,15,6)]
        path = folder/fmt['file']
        path.write_bytes(path.read_bytes()[:20]+bytes([len(fields)])+
                         b''.join(bytes((*f,0,0)) for f in fields))
        indices = bytearray(524283*2)
        indices[235152*2:(235152+3*count)*2] = struct.pack('<3H', 1132,1133,1134)*count
        for row, stride, payload in (
                (pos, 12, b''.join(struct.pack('<3e6x' if half else '<3f', (i-1132)/162, 0, i%2)
                                   for i in range(2652))),
                (attr, 44, struct.pack('<24xffI8s', 0, 0, 511<<10, b'opaque!!')*2652),
                (index, 2, indices)):
            path = folder/row['file']
            path.write_bytes(b'EVOSLITL'+struct.pack('<QIHHI',int(row['id'],16),1,0,stride,len(payload)//stride)+payload)
        data = bytearray(1501)
        data[:20] = b'EVOSLITL'+struct.pack('<QI',int(mesh['id'],16),1)
        blocks = [[66,478,572,877], [97,509,603,1039], [148,313,663,823],
                  [199,364,714,985], [250,415,765,931]]
        for i, offsets in enumerate(blocks):
            lo, hi, first, n = (1132,1293,235152,count*3) if i == 4 else (0,9,i*3,3)
            for at in offsets:
                if at not in (97,509,603) and not (shared_target and at == 250):
                    struct.pack_into('<QQQ', data, at-24, *(int(j,16) for j in mesh['deps']))
                struct.pack_into('<BBIIII', data, at, 2,3,lo,hi,first,n)
            struct.pack_into('<5I', data, [1277,1469,1213,1405,1341][i], 3,lo,0,first,n)
        (folder/mesh['file']).write_bytes(data)
        file.write_text(json.dumps(doc))
        self.cli('rpk','build',folder,'-o',self.source)

    def check_pack(self, half):
        self.build(half)
        before = self.source.read_bytes()
        dest = self.root/'experiment'
        report = vm.prepare(self.exe, self.source, dest)
        self.assertEqual(before, self.source.read_bytes())
        self.assertEqual(before, (dest/'control/mods'/vm.PACK).read_bytes())
        self.assertEqual(report['sibling_slots_checked'], 4)
        self.assertTrue(report['mesh_payload_verified'])
        self.assertFalse(set(report['original_streams']) & set(report['isolated_streams']))
        self.assertFalse(report['runtime_verified'])
        modified = dest/'marker/mods'/vm.PACK
        for label, pack in [('before',self.source),('after',modified)]:
            self.cli('mesh','export',pack,vm.TARGET.replace('_4_', '_0_'),'-o',self.root/f'{label}.glb')
        self.assertEqual((self.root/'before.glb').read_bytes(), (self.root/'after.glb').read_bytes())
        rows = json.loads((dest/'marker-slots.json').read_text())['slots']
        self.assertIn('buffer_mentions_missing_or_shared_with_previous_slot', rows[0]['blockers'])
        self.assertEqual(rows[4]['position_half_float'], half)
        self.assertTrue(rows[4]['partial_layout'])
        self.assertEqual(rows[4]['index_first'], 524283)
        self.assertEqual(modified.read_bytes().count(b'opaque!!'), 2652 + 408)
        original = json.loads((dest/'stock-slots.json').read_text())['slots']
        damaged = bytearray(modified.read_bytes())
        damaged[rows[4]['source_file_spans'][0]['offset']+66] ^= 1
        bad = self.root/'changed.rpk'
        bad.write_bytes(damaged)
        with self.assertRaisesRegex(ValueError, 'unexpected mesh payload edits'):
            vm.check_redirect(self.source, bad, original[4], rows[4], dict(enumerate(original[:4])))
        with self.assertRaises(FileExistsError):
            vm.prepare(self.exe, self.source, dest)

    def test_isolated_float(self):
        self.check_pack(False)

    def test_isolated_half(self):
        self.check_pack(True)

    def test_shared_target_stops_before_import(self):
        self.build(shared_target=True)
        out = self.root/'blocked'
        with self.assertRaisesRegex(ValueError, 'buffer_mentions_missing_or_shared'):
            vm.prepare(self.exe, self.source, out)
        self.assertFalse((out/'candidate.rpk').exists())

    def test_changed_version_and_wrong_slot_stop(self):
        self.build(count=239)
        for label, source in [('counts',self.source), ('slot',os.environ['TRACK_FIXTURE'])]:
            out = self.root/label
            with self.assertRaises(ValueError):
                vm.prepare(self.exe, source, out)
            self.assertFalse((out/'marker').exists())
