# SPDX-License-Identifier: GPL-2.0-or-later
import struct
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import road_indices as idx
from road_tags import MAGIC, Tags


def number(n):
    v = (abs(n)<<1)|(n<0)
    data = bytearray()
    while v>127:
        data.append(128|(v&127))
        v >>= 7
    return bytes(data)+bytes([v])


def name(s):
    return number(len(s))+s.encode()


def schema(cls,field,code,target=None):
    return (number(2)+name(cls)+bytes(2)+number(1)+name(field)+number(code)
            +(name(target) if target else b''))


class TagsTest(unittest.TestCase):
    def test_reference_to_packed_indices(self):
        data = (bytes(24)+MAGIC+number(1)+number(3)
                +schema('hkpPhysicsData','shape',8,'hkpExtendedMeshShape')
                +schema('hkpExtendedMeshShape','indices',18)
                +number(4)+number(1)+b'\x01'+number(2)
                +number(4)+number(2)+b'\x01'+number(12)+number(4)
                +number(223)*12+number(7))
        reader = Tags(data,[])
        result = reader.parse()
        self.assertTrue(result['complete'],result)
        self.assertEqual(result['physics_to_mesh_paths'][0][0][-1],'hkpExtendedMeshShape')
        self.assertEqual(list(idx.streams(data,reader))[-1][2],[223]*12)
        for raw in [data[:-1],data[:-5],data[:33]+number(99),bytes(50)]:
            partial = Tags(raw,[]).parse()
            self.assertFalse(partial['complete'])
            self.assertNotIn('physics_to_mesh_paths',partial)

    def test_independent_unaligned_streams_and_reordered_vertices(self):
        pts = [(x,0.,z) for x in range(4) for z in (0.,1.)]
        faces = [(i,i+1,i+2) for i in range(6)]
        order = [3,6,2,0,7,4,1,5]
        xyz = {53+12*order[i]:p for i,p in enumerate(pts)}
        probes = [(0,(.15,0.,.12)),(1,(2.9,0.,.7))]
        for code in ['H','I']:
            raw = bytes(53)+b''.join(struct.pack('<3f',*xyz[i]) for i in sorted(xyz))+bytes(16)
            raw += b''.join(struct.pack('<3'+code,*(order[v] for v in f)) for f in faces)
            report = idx.find(raw,Tags(raw,[]),xyz,(pts,faces),[],probes)
            lead = report['candidates'][0]
            self.assertEqual(lead['vertex_origin'],53)
            self.assertEqual(lead['shared_edges'],5)
            self.assertEqual(lead['coverage']['best_component_points'],2)
            self.assertFalse(report['registered'])
            self.assertFalse(idx.find(raw[:165],Tags(raw,[]),xyz,(pts,faces),[],probes)['candidates'])

    def test_nonunique_spatial_anchors_excluded(self):
        xyz = {0:(1.,1.,1.),12:(2.,1.,1.),24:(2.,1.,2.)}
        draw = (list(xyz.values()),[(0,1,2)])
        self.assertEqual(idx.anchors(xyz,draw)[1],1)
        xyz[36]=(1.,1.0001,1.)
        self.assertEqual(idx.anchors(xyz,draw)[1],0)
