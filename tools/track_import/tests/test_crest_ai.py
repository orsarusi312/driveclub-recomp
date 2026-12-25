# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import crest_ai as ai
from road_tags import MAGIC
import crest_collision as collision
import road_compare as rc
from test_road_indices import number,name,schema


def drive():
    data = dict(samples=[],wheels=[],weighted_contacts=[])
    for i in range(33):
        d = 2*i-32
        y = 60+.04*d
        data['samples'].append(dict(sample=i,epoch=1,us=50000*i,center=(-d,y+.34,-4.8),heading_rad=-1.57))
        for w in range(4):
            data['wheels'].append(dict(sample=i,wheel=w,load_N=2000,position=(-d,y+.34,-4.8+(-.85,.85)[w%2])))
            data['weighted_contacts'].append(dict(sample=i,wheel=w,weight=1))
    return dict(center=(0,60,0),across=(0,1)),data


def ground(at,base=0):
    pts,faces = {},[]
    for d in range(-32,31,2):
        for l in (-6,-2,0,2,6):
            x,_,z = at(d,l)
            i = base+len(pts)
            pts[i]=rc.world.XYZ.unpack(rc.world.XYZ.pack(x,60+.04*(d+4),z))
            if d<30 and l<6:
                faces.extend([(i,i+5,i+1),(i+1,i+5,i+6)])
    return pts,faces


class AiTest(unittest.TestCase):
    def test_fit_is_local_and_stock_coverage_required(self):
        aim,data = drive()
        line,report = ai.fit(aim,data)
        self.assertAlmostEqual(report['offset_m'],-4.8)
        draws = {t:ground(line,200*i) for i,t in enumerate(ai.lift.TARGETS)}
        rows = [dict(target=t,position_buffer=ai.lift.VB,vertex_first=min(p),vertex_last=max(p),
                     source_file_spans=[{},dict(id=ai.lift.VB,size=28+35189*16,offset=0)])
                for t,(p,_) in draws.items()]
        axis,edits,report = ai.plan(draws,rows,line,data,rc.measure,rc.road_signature)
        self.assertIsNotNone(edits,report)
        self.assertEqual(len(edits),4)
        self.assertEqual(report['peak_m'],.16)
        p,f = draws[ai.crest.GROUND]
        origin,at = ai.frame(axis,report['shift_m'],(p,f))
        self.assertAlmostEqual(rc.project(origin,at,(-2,60,-4.8))[1],0)
        obs = rc.measure(data,origin,at,(p,f),(p,f))
        self.assertGreater(len(obs),50)
        self.assertFalse(rc.measure(data,aim['center'],lambda d:(-1,60,0),(p,f),(p,f)))
        for r in obs:
            r['planned_delta_m']=.16
        info = dict(fields=[dict(object=52,member='aabbCenter',first=[0,60,-4.8]),
                            dict(object=52,member='aabbHalfExtents',first=[100,.1,100])])
        result = collision.preview((info,list(p.values()),f,bytes(len(f))),axis,report['shift_m'],.16,(p,f),obs)
        self.assertGreater(result['storage_aabb']['stock_outside'],0)
        self.assertFalse(result['mopp_validated'])
        self.assertEqual(result['original_grade']['best_component_points'],66)
        self.assertTrue(result['affected_faces'])
        data['samples'][14]['epoch']=2
        with self.assertRaisesRegex(ValueError,'discontinuous'):
            ai.fit(aim,data)

    def test_candidate_faces_are_not_contact_keys(self):
        points = [(0,0,0),(1,0,0),(0,0,1),(1,0,1)]
        mesh = ({},points,[(0,1,2),(1,2,3)],bytes([9,13]))
        wheels = [dict(position=(x,.33,x),wheel=i,sample=4,above_stock_m=.32)
                  for i,x in enumerate((.25,.5,.75,2))]
        report = collision.predict(mesh,wheels)
        self.assertEqual([w['intersections'] for w in report['rows']],[1,2,1,0])
        self.assertEqual(report['rows'][2]['first'][0]['material_index'],13)
        self.assertEqual(report['unique_stock_minus_candidate_m']['n'],2)
        self.assertAlmostEqual(report['unique_stock_minus_candidate_m']['median'],.01)
        self.assertFalse(report['runtime_hit_verified'])

    def test_split_reads_overlap_and_unrelated_resource(self):
        def read(off,n):
            return f'RpkTrace: id={collision.WORLD} file-offset={100+off} resource-offset={off} bytes={n}'
        lines = [read(10,10),read(12,12),read(28,8),read(0,100).replace(collision.WORLD,collision.PATCH)]
        report = collision.read_coverage(lines,dict(arrays={'vertices':dict(start=11,end=30)}),100)
        self.assertEqual(report['fields']['vertices'],dict(observed=15,size=19))
        self.assertFalse(report['registration_verified'])

    def test_exact_tag_ownership_and_mopp_reference(self):
        cl = collision.CLASSES
        def cls(i,fields):
            return (number(2)+name(cl[i])+bytes(2)+number(len(fields))+
                    b''.join(name(n)+number(t)+(name(cl[ref]) if ref else b'') for n,t,ref in fields))
        header = (bytes(24)+MAGIC
                  +number(1)+number(4)+name('hk_2013.1.0-r1')
                  +schema('placeholder','a',1)
                  +cls(3,[('systems',24,4)])+cls(4,[('rigidBodies',24,50)])
                  +cls(50,[('shape',8,51)])+cls(51,[('childShape',8,52),('code',8,54)])
                  +cls(52,[('meshstorage',24,53),('weldingInfo',18,0)])
                  +cls(53,[('vertices',20,0),('indices32',18,0),('materialIndices',17,0)])
                  +cls(54,[('data',17,0)]))
        def obj(i,mask=1):
            return number(4)+number(i)+bytes([mask])
        blank = obj(1,0)
        body = (blank*2+obj(2)+number(1)+number(4)+obj(3)+number(1)+number(50)+blank*45+
                obj(4)+number(51)+obj(5,3)+number(52)+number(54))
        rest = (obj(6,3)+number(1)+number(53)+number(4535)+number(4)+bytes(4535)+
                obj(7,7)+number(2323)+number(3)+bytes(2323*12)+number(18140)+number(4)+
                bytes(18140)+number(4535)+bytes(4535)+obj(8)+number(39370)+bytes(39370)+number(7))
        record=dict(wheels=[dict(sample=1,wheel=0,position=[0,.3,0],load_N=100)],
                    weighted_contacts=[dict(sample=1,wheel=0,kind=0,weight=1)])
        info,pts,faces,_ = collision.decode(header+body+rest,record)
        route=info['route']
        self.assertEqual(route['skipped'],[])
        self.assertEqual(collision.compare_route(route,route)['equal_array_sets'],1)
        hit=dict(body=50,material=3,y=0.,face=1)
        route['hits']['1/0']=dict(kinds=[0],hits=[hit])
        other=dict(route,hits={'1/0':dict(kinds=[0],hits=[dict(hit,y=.16)])})
        result=collision.compare_route(route,other)
        self.assertEqual(result['observations']['distinguishable_storage'],1)
        self.assertIsNone(result['active_provider'])
        other['hits']['1/0']['hits'].append(hit)
        self.assertEqual(collision.compare_route(route,other)['examples'],[])
        self.assertEqual((len(pts),len(faces)),(2323,4535))
        self.assertFalse(info['physical_edit'])
        with self.assertRaisesRegex(ValueError,'chain'):
            collision.decode(header+body[:-1]+number(53)+rest)
