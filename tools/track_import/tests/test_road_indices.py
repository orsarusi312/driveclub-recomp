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
            self.assertFalse(report['registration_verified'])
            self.assertFalse(idx.find(raw[:165],Tags(raw,[]),xyz,(pts,faces),[],probes)['candidates'])

    def test_nonunique_spatial_anchors_excluded(self):
        xyz = {0:(1.,1.,1.),12:(2.,1.,1.),24:(2.,1.,2.)}
        draw = (list(xyz.values()),[(0,1,2)])
        self.assertEqual(idx.anchors(xyz,draw)[1],1)
        xyz[36]=(1.,1.0001,1.)
        self.assertEqual(idx.anchors(xyz,draw)[1],0)

    def test_alternate_topology_from_metric_run_without_shared_faces(self):
        pts = {48+i*12:(1470.+i//2,60.,800.+i%2) for i in range(20)}
        raw = bytes(48)+b''.join(struct.pack('<3f',*p) for p in pts.values())
        raw += bytes(33)+b''.join(struct.pack('<3H',i,i+1,i+2) for i in range(18))
        result = idx.find(raw,Tags(raw,[]),pts,({},[]),[],[(0,(1475.,60.,800.2))])
        self.assertEqual(result['visual_anchor_faces'],0)
        lead = result['candidates'][0]
        self.assertEqual(lead['origin_lead'],'metric-run')
        self.assertEqual(lead['grade_faces'],18)
        self.assertEqual(lead['coverage']['best_component_points'],1)

    def test_v4_sdk_columnar_subparts_and_packed_vec3(self):
        prefix = (bytes(24)+MAGIC+number(1)+number(4)+name('hk_2014.2.0-r1')
                  +schema('Subpart','numVertices',2)
                  +number(2)+name('hkpExtendedMeshShape')+bytes(2)+number(2)
                  +name('parts')+number(25)+number(-3)
                  +name('vertices')+number(20)
                  +number(4)+number(2)+b'\x03'+number(2)+b'\x01'+number(4)
                  +number(12)+number(4)+number(16))
        start = len(prefix)+1
        pts = {start+12*i:(10.,11.,12.) for i in range(16)}
        data = prefix+number(3)+struct.pack('<3f',10.,11.,12.)*16+number(7)
        reader = Tags(data,pts)
        report = reader.parse()
        self.assertTrue(report['complete'],report)
        self.assertEqual(report['subpart_fields'][0]['first'],[12,4])
        self.assertEqual(report['arrays'][0]['coordinate_starts'],16)
        self.assertEqual(idx.array_leads(data,reader,pts)[0],(start,'tag-xyz',set(range(16))))
        for bad in (prefix+number(5)+data[start:],data[:34]+number(-2),data[:-2],
                    prefix[:-4]+number(3)+prefix[-3:]+data[start-1:]):
            result = Tags(bad,[]).parse()
            self.assertFalse(result['complete'])
            self.assertNotIn('mesh_links',result)

    def test_v4_independent_indices_and_shape_link(self):
        header = (bytes(24)+MAGIC+number(1)+number(4)+name('hk_2014.2.0-r1')
                  +schema('hkpPhysicsData','bodies',24,'hkpRigidBody')
                  +schema('hkpRigidBody','shape',8,'hkpExtendedMeshShape')
                  +number(2)+name('hkpExtendedMeshShape')+bytes(2)+number(2)
                  +name('vertices')+number(20)+name('indices16')+number(18)
                  +number(4)+number(1)+b'\x01'+number(1)+number(2)
                  +number(4)+number(2)+b'\x01'+number(3)
                  +number(4)+number(3)+b'\x03'+number(8)+number(3))
        points = {len(header)+12*i:(i//2,0,i%2) for i in range(8)}
        vertices = b''.join(struct.pack('<3f',*p) for p in points.values())
        corners = [j for i in range(6) for j in (i,i+1,i+2)]
        data = header+vertices+number(18)+number(4)+b''.join(map(number,corners))
        for end in (number(7),b'',number(7)+bytes(12)):
            reader = Tags(data+end,points)
            report = reader.parse()
            result = idx.serialized_crest(reader,report,points,[(0,(.3,0,.4)),(1,(2.8,0,.5))])
            if not end:
                self.assertNotIn('arrays',result)
                continue
            self.assertFalse(result['runtime_verified'])
            self.assertEqual(report['physics_to_mesh_paths'][0][-1][1],'hkpRigidBody')
            row, = result['arrays']
            self.assertEqual(row['parents'],[[2,'hkpRigidBody','shape']])
            test, = row['tests']
            self.assertEqual(test['shared_edges'],5)
            self.assertEqual(test['coverage']['best_component_points'],2)
        reader = Tags(data[:-1]+number(8)+number(7),points)
        bad = idx.serialized_crest(reader,reader.parse(),points,[])
        self.assertEqual(bad['arrays'][0]['tests'][0]['status'],'corner out of range')
