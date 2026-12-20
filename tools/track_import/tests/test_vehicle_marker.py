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

    def build(self, half=False, count=516):
        # Original synthetic vertices, two parts with independent mentions but shared buffers.
        folder = self.root/'src'
        self.cli('rpk', 'extract', os.environ['TRACK_FIXTURE'], '-o', folder)
        file = folder/'pack.json'
        doc = json.loads(file.read_text())
        _, pos, attr, index, mesh = doc['resources']
        doc['root'] = mesh['id'] = vm.TARGET[:16]
        mesh['names'] = ['BOOTShape']
        if half:
            pos['deps'] = ['0002874b47ba4c22']
        for row, stride, payload in (
                (pos, 12, b''.join(struct.pack('<3e6x' if half else '<3f', i/305, 0, i%2)
                                   for i in range(305))),
                (attr, 12, struct.pack('<Iff', 511<<10, 0, 0)*305),
                (index, 2, struct.pack('<3H', 0,1,2)*(count+1))):
            path = folder/row['file']
            path.write_bytes(path.read_bytes()[:22]+struct.pack('<HI',stride,len(payload)//stride)+payload)
        data = b'EVOSLITL'+struct.pack('<QI',int(mesh['id'],16),1)
        for first, n in [(0,count*3), (count*3,3)]:
            data += struct.pack('<QQQBBIIII', *(int(i,16) for i in mesh['deps']), 2,3,0,304,first,n)
        for first, n in [(0,count*3), (count*3,3)]:
            data += struct.pack('<5I',3,0,0,first,n)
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
        self.assertEqual(report['sibling_slots_checked'], 1)
        self.assertFalse(report['runtime_verified'])
        modified = dest/'marker/mods'/vm.PACK
        for label, pack in [('before',self.source),('after',modified)]:
            self.cli('mesh','export',pack,vm.TARGET.replace('_0_', '_1_'),'-o',self.root/f'{label}.glb')
        self.assertEqual((self.root/'before.glb').read_bytes(), (self.root/'after.glb').read_bytes())
        self.assertEqual(json.loads((dest/'marker-slots.json').read_text())['slots'][0]['position_half_float'], half)
        with self.assertRaises(FileExistsError):
            vm.prepare(self.exe, self.source, dest)

    def test_isolated_float(self):
        self.check_pack(False)

    def test_isolated_half(self):
        self.check_pack(True)

    def test_changed_version_and_wrong_slot_stop(self):
        self.build(count=515)
        for label, source in [('counts',self.source), ('slot',os.environ['TRACK_FIXTURE'])]:
            out = self.root/label
            with self.assertRaises(ValueError):
                vm.prepare(self.exe, source, out)
            self.assertFalse((out/'marker').exists())
