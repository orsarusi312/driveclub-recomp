# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import crest_section as crest
from inspect_crest import lift_trial, projections
from unittest.mock import patch
from track_package import TrackPackage
from track_import import read_glb


class SectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.samples = [dict(sample=27,center=[1481.479218,60.817325,795.844284]),
                        dict(sample=28,center=[1469.163422,61.302935,799.952972])]
        self.at = crest.alignment(self.samples)
        def xyz(d,l,y):
            x,_,z = self.at(d,l)
            return (x,60.72+.04*d+y,z)
        self.points = [xyz(d,l,0) for d in (-20,20) for l in (-5,5)]
        self.faces = [(0,2,1),(1,2,3)]
        self.wheels = [dict(sample=s,wheel=i,position=xyz(d,(-1)**i,.34))
                       for s,d in [(27,-6),(28,6)] for i in range(4)]

    def test_explicit_collision_and_seam(self):
        report = crest.build(self.root,self.samples,self.wheels,self.points,self.faces)
        self.assertLess(report['max_lattice_error_m'],.001)
        self.assertFalse(report['native_collision_verified'])
        for row in report['sign_wheel_replay']:
            self.assertAlmostEqual(row['predicted_surface_delta_m'],crest.rise(6),places=5)
        for role in ('visual','collision'):
            a,b = [read_glb(self.root/f'{role}-{name}.glb') for name in ('approach','departure')]
            for key in ('positions','normals','uvs'):
                self.assertEqual(a[key][-5:],b[key][:5])
        with TrackPackage(self.root/'crest.json') as road:
            self.assertEqual(len(road.index.triangles),256)
            self.assertEqual(len(road.tiles),4)
            for d in (-15.9,0,15.9):
                x,y,z = self.at(d)
                top = road.index.raycast((x,y+1,z),(0,-1,0),2)
                self.assertAlmostEqual(top['position'][1],60.72+.04*d+crest.rise(d),places=3)
        with self.assertRaises(FileExistsError):
            crest.build(self.root,self.samples,self.wheels,self.points,self.faces)

    def test_no_extrapolation_or_layer_guess(self):
        with self.assertRaisesRegex(ValueError,'ground height'):
            crest.build(self.root,self.samples,self.wheels,self.points,self.faces[:1])
        layers = self.points+[(x,y+.1,z) for x,y,z in self.points]
        with self.assertRaisesRegex(ValueError,'ground height'):
            crest.build(self.root,self.samples,self.wheels,layers,self.faces+[(4,6,5)])
        self.assertFalse(list(self.root.iterdir()))

    def test_counts_do_not_guarantee_grade_or_exclusive_rows(self):
        row = dict(target='slot',position_buffer='xyz')
        points = dict(enumerate(self.points))
        result = lift_trial(row,[row],points,self.faces,self.samples)
        self.assertEqual(result['rows_in_footprint'],0)
        self.assertAlmostEqual(result['max_resolved_error_m'],.16)
        x,_,z = self.at(0)
        points[4] = (x,60.72,z)
        peer = dict(row,target='other',vertex_first=4,vertex_last=7)
        result = lift_trial(row,[row,peer],points,[(0,2,4),(4,2,3),(4,3,1),(4,1,0)],self.samples)
        self.assertEqual(result['rows_in_footprint'],1)
        self.assertEqual(result['range_conflicts'],['other'])
        self.assertEqual(result['unresolved'],0)

    def test_w_reference_and_sign_contacts_stay_separate(self):
        points = dict(enumerate(self.points))
        rows,hits = [],[]
        x,_,z = self.at(0)
        w = [dict(wheel=i,sample=s,position=(x,61.06,z))
             for s in (19,27,28) for i in range(4)]
        for name in (crest.MIXED,crest.GROUND,*crest.LODS):
            rows.append(dict(target=name,position_buffer='v',index_buffer='i',skinned=False,
                             position_half_float=False,draw_table_found=True,local_resource_consumers=[],
                             triangles=2,vertex_first=0,vertex_last=3,vertices=4,index_first=0,
                             index_count=6,vertex_bounds=[],blockers=[]))
            for wheel in w:
                if (name==crest.MIXED)==(wheel['sample']==19):
                    hits.append(dict(target=name,face=0,wheel_minus_visual_y=.34,
                                     sample=wheel['sample'],wheel=wheel['wheel']))
        reference = dict(wheels=w,visual_proximity_only=hits)
        sign = dict(samples=self.samples,wheels=[dict(item,load_N=3400) for item in self.wheels],
                    weighted_contacts=[])
        with patch('inspect_crest.world_star.decode',return_value=(points,self.faces)):
            anchors,draws,_ = projections(None,rows,reference,sign)
            self.assertEqual(len(anchors[crest.GROUND]),2)
            self.assertEqual(len(draws[1]['sign']),8)
            self.assertEqual(draws[0]['sign'],[])
            hits[0]['wheel_minus_visual_y']+=.01
            with self.assertRaisesRegex(ValueError,'W grade'):
                projections(None,rows,reference,sign)

    def test_wrong_course_or_wheel_elevation(self):
        with self.assertRaisesRegex(ValueError,'heading'):
            crest.alignment(self.samples[::-1])
        x,_,z = self.at(-6,3)
        self.wheels[0]['position'] = (x,60.82,z)
        with self.assertRaisesRegex(ValueError,'support'):
            crest.build(self.root,self.samples,self.wheels,self.points,self.faces)
