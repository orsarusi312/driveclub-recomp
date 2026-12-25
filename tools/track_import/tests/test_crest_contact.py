# SPDX-License-Identifier: GPL-2.0-or-later
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import crest_contact as c


class ContactTests(unittest.TestCase):
    def setUp(self):
        self.route = dict(hits={})
        for w,(face,index) in enumerate([(1894,2),(4770,3),(1897,2),(5566,3)]):
            self.route['hits'][f'120/{w}'] = dict(kinds=[4 if index==2 else 0],
                hits=[dict(face=face,material=index,body=35)])
        self.tables = {35:dict(userData=[11,12,99,14],filterInfo=[-1]*4),
                       50:dict(userData=[21,99,23,24,25],filterInfo=[-1]*5)}
        self.stock = []
        for band,d in [('before',-25),('crest',0),('after',40)]:
            for i in range(8):
                self.stock.append(dict(band=band,wheel=i%4,kind=0,station_m=d+i//4,
                    lateral_m=.5,heading=0,above_stock_m=.33,along_mps=40,load_N=3000,
                    hit=dict(body=50 if d<40 else 225,face=i,material=3)))
        self.trial = copy.deepcopy(self.stock)
        for w in self.trial[8:16]:
            w['kind'] = 4

    def test_local_ordinals_are_not_portable(self):
        self.assertEqual(c.choose_material(self.tables,self.route),1)
        for data in ([21,22,23,24,25],[99,99,23,24,25],[21,22,23,99,25]):
            self.tables[50]['userData'] = data
            with self.assertRaises(ValueError):
                c.choose_material(self.tables,self.route)

    def test_filter_conflict_and_ambiguous_split(self):
        self.tables[50]['filterInfo'][1] = 7
        with self.assertRaises(ValueError):
            c.choose_material(self.tables,self.route)
        self.tables[50]['filterInfo'][1] = -1
        self.route['hits']['120/0']['hits'] *= 2
        with self.assertRaises(ValueError):
            c.choose_material(self.tables,self.route)

    def test_only_pinned_bytes(self):
        field = dict(start=10,end=4545)
        raw = bytes(10)+bytes([3])*4535
        indices = list(range(8))
        self.assertEqual(c.edits(field,raw,100,indices,2),[(110+i,b'\x02') for i in indices])
        for bad in (indices+[4535],[-1]+indices,indices+[7],indices[:7]):
            with self.assertRaises(ValueError):
                c.edits(field,raw,100,bad,2)
        with self.assertRaises(ValueError):
            c.edits(field,bytes(len(raw)),100,indices,2)

    def test_triangle_bounds_and_material(self):
        aim = dict(center=[0,1,0],across=[0,1])
        pts = [(0,0,0),(1,0,0),(1,0,1)]
        mesh = (None,pts,[(0,1,2)]*8,[3]*8)
        self.assertEqual(c.plan(mesh,aim,[self.stock]),list(range(8)))
        pts[1] = (15,0,0)
        with self.assertRaises(ValueError):
            c.plan(mesh,aim,[self.stock])
        pts[1] = (1,0,0)
        mesh[3][0] = 1
        with self.assertRaises(ValueError):
            c.plan(mesh,aim,[self.stock])

    def test_only_localized_repeated_switch(self):
        compare = lambda: c.comparison(self.stock,self.trial,range(8))['status']
        self.assertEqual(compare(),'localized_material_response')
        self.assertEqual(c.comparison(self.stock,self.stock,range(8))['status'],'no_observed_switch')
        self.trial[0]['kind'] = 4
        self.assertEqual(compare(),'ambiguous')
        self.trial[0]['kind'] = 0
        self.trial[8]['kind'] = None
        self.assertEqual(compare(),'ambiguous')
        self.trial[8]['hit']['face'] = 9
        self.assertEqual(compare(),'insufficient')

    def test_speed_gate_and_missing_exit(self):
        self.assertEqual(c.comparison(self.stock,self.trial[:-8],range(8))['status'],'insufficient')
        self.trial[-1]['along_mps'] += 3.01
        self.assertEqual(c.comparison(self.stock,self.trial,range(8))['status'],'insufficient')
