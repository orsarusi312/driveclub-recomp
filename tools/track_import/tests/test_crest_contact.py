# SPDX-License-Identifier: GPL-2.0-or-later
import copy
from pathlib import Path
import sys
import struct
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import crest_contact as c


def split(sample,loads):
    return dict(wheels=[dict(sample=sample,wheel=i,load_N=n,position=[i*3.,.33,0.])
                        for i,n in enumerate(loads)],
                weighted_contacts=[dict(sample=sample,wheel=i,kind=k,weight=1.)
                                   for i,k in enumerate((4,0,4,0))])


def project(data,geometry_only=()):
    # One bounded synthetic body with a distinct stored triangle per wheel.
    from test_road_indices import number
    obj = {4:'hkpPhysicsSystem',35:c.collision.CLASSES[50],36:c.collision.CLASSES[51],
           37:c.collision.CLASSES[52],38:c.collision.CLASSES[53],39:c.collision.CLASSES[54]}
    links = {4:[('rigidBodies',35)],35:[('shape',36)],36:[('childShape',37),('code',39)],
             37:[('meshstorage',38)]}
    pts = [(i*3+x,0,z) for i in range(4) for x,z in [(-1,-1),(1,-1),(0,1)]]
    indices = b''.join(number(j) for i in range(4) for j in (3*i,3*i+1,3*i+2,0))
    raw = bytearray()
    arrays = []
    for obj_id,key,kind,n,payload in (
            (38,'vertices',4,12,b''.join(struct.pack('<3f',*p) for p in pts)),
            (38,'indices32',2,16,indices),(38,'materialIndices',1,4,bytes((2,3,2,3))),
            (37,'weldingInfo',2,4,bytes(4)),(39,'data',1,4,bytes(4))):
        arrays.append(dict(object=obj_id,member=key,kind=kind,count=n,components=3,
                           start=len(raw),end=len(raw)+len(payload)))
        raw.extend(payload)
    reader = c.Tags(raw,[])
    reader.links,reader.objects,reader.arrays = links,obj,arrays
    return c.collision.route_predictions(reader,raw,data,geometry_only=geometry_only)


class ContactTests(unittest.TestCase):
    def setUp(self):
        self.route = dict(hits={})
        for w,(face,index) in enumerate([(1894,2),(4770,3),(1897,2),(5566,3)]):
            self.route['hits'][f'120/{w}'] = dict(kinds=[4 if index==2 else 0],
                hits=[dict(face=face,material=index,body=35)])
        self.tables = {35:dict(userData=[11,12,99,14],filterInfo=[-1]*4),
                       50:dict(userData=[21,99,23,24,25],filterInfo=[-1]*5)}
        self.raw_stock = split(120,[1008.372,4691.984,2105.218,5207.029])
        self.raw_visual = split(121,[0.,3909.257,0.,5280.813])
        self.visual = project(self.raw_visual,[(121,0),(121,2)])
        self.stock = []
        for band,d in [('before',-25),('crest',0),('after',40)]:
            for i in range(8):
                self.stock.append(dict(band=band,wheel=i%4,kind=0,station_m=d+i//4,
                    lateral_m=.5,heading=0,above_stock_m=.33,along_mps=40,load_N=3000,
                    hit=dict(body=50 if d<40 else 225,face=i,material=3)))
        self.trial = copy.deepcopy(self.stock)
        for w in self.trial[8:16]:
            w['kind'] = 4

    def choose(self):
        return c.choose_material(self.tables,self.route,self.visual,
                                 c.split_telemetry(self.raw_stock,self.raw_visual))

    def test_real_zero_load_and_permuted_material_tables(self):
        self.tables = {35:dict(userData=[63561,63545,63593,63489,63505],filterInfo=[-1]*5),
                       50:dict(userData=[63489,63545,63593,63505,63561],filterInfo=[-1]*5)}
        self.assertEqual(self.choose(),2)
        original = project(self.raw_visual)
        self.assertEqual(original['hits'],self.visual['hits'])
        self.assertEqual(self.visual['loaded'],2)
        self.assertEqual(set(self.visual['hits']),{'121/1','121/3'})
        self.assertEqual(set(self.visual['geometry_only']),{'121/0','121/2'})
        for row in self.visual['geometry_only'].values():
            self.assertFalse(row['contact_eligible'])
            self.assertNotIn('kinds',row)
        self.raw_stock['wheels'][0]['load_N'] = 0.
        with self.assertRaisesRegex(ValueError,'120/0.*positive load'):
            self.choose()

    def test_missing_hit_duplicate_or_wrong_side_fails_with_context(self):
        self.visual = project(self.raw_visual)
        with self.assertRaisesRegex(ValueError,'121/0 geometry_only at 0.0 N missing'):
            self.choose()
        self.visual = project(self.raw_visual,[(121,0),(121,2)])
        self.visual['geometry_only']['121/2']['hits'] *= 2
        with self.assertRaisesRegex(ValueError,'121/2.*found 2'):
            self.choose()
        self.visual['geometry_only']['121/2']['hits'].clear()
        with self.assertRaisesRegex(ValueError,'121/2.*found 0'):
            self.choose()
        self.visual['hits'].pop('121/1')
        with self.assertRaisesRegex(ValueError,'121/1 hits.*missing'):
            self.choose()

    def test_no_unloaded_fallback_for_missing_loaded_hit(self):
        self.raw_visual['wheels'][0]['load_N'] = 1000.
        with self.assertRaisesRegex(ValueError,'121/0 unexpected geometry_only'):
            self.choose()
        with self.assertRaisesRegex(ValueError,'121/0 expected one zero-load wheel'):
            project(self.raw_visual,[(121,0)])
        self.raw_visual['wheels'].pop()
        with self.assertRaisesRegex(ValueError,'121/3 expected one wheel'):
            self.choose()

    def test_loaded_conflict_or_mixed_report_rejected(self):
        self.visual['hits']['122/2'] = dict(kinds=[0],hits=[dict(body=35,material=2)])
        with self.assertRaisesRegex(ValueError,'122/2 conflicting'):
            self.choose()
        self.raw_stock['weighted_contacts'].append(self.raw_stock['weighted_contacts'][0])
        with self.assertRaisesRegex(ValueError,'120/0 expected one unambiguous'):
            self.choose()

    def test_local_ordinals_are_not_portable(self):
        self.assertEqual(self.choose(),1)
        for data in ([21,22,23,24,25],[99,99,23,24,25],[21,22,23,99,25]):
            self.tables[50]['userData'] = data
            with self.assertRaises(ValueError):
                self.choose()

    def test_repeat_split_and_contradiction(self):
        self.raw_visual['wheels'][0]['load_N'] = 1500.
        self.raw_visual['wheels'][2]['load_N'] = 1200.
        self.visual = project(self.raw_visual)
        self.assertEqual(self.choose(),1)
        self.visual['hits']['121/2']['hits'][0]['material'] = 3
        with self.assertRaisesRegex(ValueError,'121/2.*expected body'):
            self.choose()

    def test_filter_conflict_and_ambiguous_split(self):
        self.tables[50]['filterInfo'][1] = 7
        with self.assertRaises(ValueError):
            self.choose()
        self.tables[50]['filterInfo'][1] = -1
        self.route['hits']['120/0']['hits'] *= 2
        with self.assertRaises(ValueError):
            self.choose()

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


class StorageTests(unittest.TestCase):
    def fixture(self,shared=False):
        from test_road_indices import number as n, name, schema, MAGIC
        classes = c.collision.CLASSES
        header = bytes(24)+MAGIC+n(1)+n(4)+name('hk_2013.1.0-r1')
        header += schema('Empty','dummy',2)
        for j,key in enumerate(('rigidBodies','shape','childShape','meshstorage'),49):
            header += schema(classes[j] if j!=49 else classes[4],key,24,classes[j+1])
        header += (n(2)+name('hkpMeshMaterial')+bytes(2)+n(1)+name('filterInfo')+n(2)
                   +n(2)+name(c.MATERIAL)+n(0)+n(6)+n(1)+name('userData')+n(2)
                   +n(2)+name(classes[53])+bytes(2)+n(2)+name('materials')+n(25)+name(c.MATERIAL)
                   +name('materialIndices')+n(17))
        for j in range(1,54):
            if j==4:
                obj = n(2)+b'\1'+n(2)+n(35)+n(50)
            elif j in (35,36,37,50,51,52):
                obj = n(3+(j-35)%15)+b'\1'+n(1)+n(j+1)
            elif j in (38,53):
                obj = (n(8)+b'\3'+n(5)+b'\3'+n(4)+n(-1)*5+n(4)
                       +b''.join(map(n,[63489,63545,63593,63505,63561]))+n(3)+b'\1\2\3')
            elif shared and j==45:
                obj = n(5)+b'\1'+n(1)+n(53)
            else:
                obj = n(1)+b'\0'
            header += n(4)+obj
        return header+n(7)

    def test_columnar_v4_material_table_and_alias(self):
        _,tables = c.inspect_tables(self.fixture())
        self.assertEqual(tables[50]['userData'],[63489,63545,63593,63505,63561])
        self.assertEqual(tables[35]['filterInfo'],[-1]*5)
        with self.assertRaisesRegex(ValueError,'shared'):
            c.inspect_tables(self.fixture(shared=True))
        with self.assertRaises(ValueError):
            c.inspect_tables(self.fixture()[:-1])

    def test_unexpected_mopp_or_extra_assignment_fails(self):
        import contact_trial
        raw = bytes(10)+bytes([3])*4535+b'mopp'
        for index in (-1,45):
            updated = bytearray(raw)
            updated[10:18] = bytes([2])*8
            updated[index] = 1
            with self.assertRaisesRegex(ValueError,'unexpected serialized'):
                contact_trial.validate_copy(raw,updated,dict(start=10,end=4545),list(range(8)),2)

    def test_missing_controls_packaged_without_launch(self):
        import contact_trial
        import tempfile
        import zipfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)/'work'
            work.mkdir()
            env = work/'env.json'
            env.write_text('{}')
            with patch.object(sys,'argv',['trial','--data-root',d,'--environment',str(env)]), \
                    patch.object(contact_trial.vehicle,'launch') as launch:
                self.assertEqual(contact_trial.main(),1)
                launch.assert_not_called()
            with zipfile.ZipFile(next(work.glob('road-contact-*/evidence.zip'))) as z:
                self.assertEqual(set(z.namelist()),{'failure.json','environment.json'})
