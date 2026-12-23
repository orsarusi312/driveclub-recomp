# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import contact_geometry as cg
import road_resources as road


class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.pts = [(1470.+x,60.,800.+z) for x in range(3) for z in range(2)]
        self.faces = [(0,1,2),(2,1,3),(2,3,4),(4,3,5)]
        self.wheel = dict(position=(1470.4,60.33,800.2),wheel=0,sample=27,
                          load_N=2000,contacts=[dict(kind=0,weight=1)])

    def blob(self,shift=0,header=b'x'):
        return header+b''.join(b''.join(struct.pack('<fff',x,y+shift,z)
                               for x,y,z in (self.pts[i] for i in f))+struct.pack('<I',index)
                               for index,f in enumerate(self.faces))

    def compare(self,**kwargs):
        data = self.blob(**kwargs)
        pts = {o:p for _,o,p in road.coordinates(data)}
        return cg.compare_region(data,pts,[('W',self.wheel)],(self.pts,self.faces))

    def test_zero_load_and_weight_are_not_support(self):
        loaded = dict(self.wheel,contacts=[dict(kind=0,weight=1)])
        report = dict(wire_wheels=[dict(loaded,load_N=0),loaded],
                      sign_draws=[dict(target='Shape2117',sign=[
                          dict(loaded,contacts=[dict(kind=0,weight=0)])])])
        self.assertEqual(cg.wheel_groups(report,'crest'),[('W',loaded)])

    def test_strided_faces_edges_material_candidate_and_wheel_projection(self):
        result = self.compare()
        self.assertEqual(result['hits'],12)
        self.assertEqual(result['distinct'],6)
        self.assertEqual(result['contiguous_12_run_lengths'],{3:4})
        lead = result['face_hypotheses'][0]
        self.assertEqual((lead['stride'],lead['shared_edges'],lead['covered_wheels']),(40,3,1))
        self.assertAlmostEqual(lead['wheels'][0]['wheel_minus_candidate_m'],.33)
        self.assertEqual(lead['wheels'][0]['following_u32'],0)

    def test_isolated_triples_with_variable_trailers(self):
        blob = self.blob(header=b'')
        raw = b''.join(blob[i*40:(i+1)*40]+bytes(i) for i in range(4))
        pts = {o:p for _,o,p in road.coordinates(raw)}
        lead = cg.face_tests(raw,pts,[('W',self.wheel)])[0]
        self.assertIsNone(lead['stride'])
        self.assertEqual(lead['shared_edges'],3)
        self.assertEqual(lead['following_word_by_kind'],{})

    def test_duplicate_records_do_not_pick_the_first_word(self):
        raw = self.blob(header=b'')
        raw += raw[:36]+struct.pack('<I',42)
        pts = {o:p for _,o,p in road.coordinates(raw)}
        result = next(h for h in cg.face_tests(raw,pts,[('W',self.wheel)]) if h['stride']==40)
        self.assertEqual(result['duplicate_sets_excluded'],1)
        self.assertEqual(result['covered_wheels'],0)
        self.assertFalse(result['following_word_by_kind'])

    def test_abutting_corners_and_layers_cannot_prove_one_crossing(self):
        pts = [(0,0,0),(1,0,0),(0,0,1),(-1,0,0),(0,0,-1)]
        faces = {10:(0,1,2),20:(0,3,4)}
        labels,_ = cg.components(faces,pts)
        probes = [(0,(.2,0,.2)),(1,(-.2,0,-.2)),(2,(0,0,0))]
        stats = cg.coverage(pts,faces,labels,probes)
        self.assertEqual(stats['near_visual_points'],2)
        self.assertEqual(stats['best_component_points'],1)
        pts.extend([(x,.02,z) for x,_,z in pts[:3]])
        faces[30] = (5,6,7)
        stats = cg.coverage(pts,faces,cg.components(faces,pts)[0],probes)
        self.assertEqual(stats['near_visual_points'],1)

    def test_full_span_and_loaded_wheels_in_one_component(self):
        raw = self.blob()
        pts = {o:p for _,o,p in road.coordinates(raw)}
        probes = [(d,(1471.+d/17,60.,z)) for d in range(-16,17) for z in (800.2,800.8)]
        matches = cg.face_tests(raw,pts,[('W',self.wheel),('sign',self.wheel)],probes)
        lead = matches[0]
        span = lead['corridors']['0']
        self.assertEqual(span['best_component_points'],66)
        self.assertEqual(lead['unique_plausible_wheels_by_component'][span['best_component_offset']],2)
        self.assertEqual(span['best_component_loaded_by_run'],{'W':1,'sign':1})
        self.assertEqual(lead['following_word_by_kind'][0],{0:2})

    def test_counts_alone_cannot_identify_geometry(self):
        a,b,c = self.compare(),self.compare(shift=.25),self.compare(header=b'longer')
        self.assertEqual(a['hits'],b['hits'])
        self.assertEqual(a['ordered_xyz_sha256'],c['ordered_xyz_sha256'])
        self.assertNotEqual(a['ordered_xyz_sha256'],b['ordered_xyz_sha256'])
        self.assertEqual(b['within_5cm_of_surface'],0)
        self.assertAlmostEqual(b['face_hypotheses'][0]['wheels'][0]['candidate_minus_visual_m'],.25)
        self.assertEqual(b['dominant_nearest_deltas_m'][0],((0,.25,0),6))

    def test_repeated_degenerate_triplets_not_ground(self):
        raw = struct.pack('<3f',*self.pts[0])*20
        points = {o:p for _,o,p in road.coordinates(raw)}
        self.assertFalse(cg.face_tests(raw,points,[('W',self.wheel)]))
