# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import crest_section as crest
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

    def test_wrong_course_or_wheel_elevation(self):
        with self.assertRaisesRegex(ValueError,'heading'):
            crest.alignment(self.samples[::-1])
        x,_,z = self.at(-6,3)
        self.wheels[0]['position'] = (x,60.82,z)
        with self.assertRaisesRegex(ValueError,'support'):
            crest.build(self.root,self.samples,self.wheels,self.points,self.faces)
