# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import road_compare as road
import road_provider as provider

class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.controls=[]
        self.rows=[]
        self.draws={}
        self.candidates={}
        self.scene=dict(id='0014000000000001',type='scene_object',deps=[provider.PATCH_SOLIDS])
        self.inventory=[self.scene,dict(id=provider.road_resources.PATCH,type='world',
                         deps=[self.scene['id'],provider.road_resources.PATCH_HK])]
        vb='0003000000000001'
        for i,role in enumerate(road.crest_lift.TARGETS):
            points={10:(0.,0.,0.),11:(0.,0.,1.),12:(1.,0.,0.)}
            main=(points,[(10,11,12)]*(9+i))
            self.draws[role]=main
            spec=road.road_signature(role,main,({k:(x,.16,z) for k,(x,_,z) in points.items()},main[1]))
            spec['delta']=-10
            self.controls.append(spec)
            rid='000800000000000'+str(i)
            self.scene['deps'].append(rid)
            name=rid+'_0_alt'
            self.rows.append(dict(target=name,index_count=spec['count'],mesh_resource=rid,skinned=False,
                blockers=[],position_stride=16,position_half_float=False,draw_table_found=True,
                position_buffer=vb,index_buffer='0004000000000001',position_resource_vertices=12,
                local_resource_consumers=[dict(id=self.scene['id'])],shared_buffer_slots=[],
                vertex_streams=[dict(id=vb,format_problem=False,stride=16,vertices=12,
                    format_id='00021bb5417fb6e5',fields=[dict(kind=1,type=9)])]))
            self.candidates[name]=({k-10:v for k,v in points.items()},[(0,1,2)]*(9+i))

    def select(self):
        report=dict(slots=self.rows,reported_slots=len(self.rows),scanned_slots=len(self.rows))
        with patch.object(road.world,'decode',side_effect=lambda pack,r:self.candidates[r['target']]):
            return provider.select(None,report,self.inventory,self.controls,self.draws,{})

    def test_exact_control_rebase_and_full_window_required(self):
        roles,draws=self.select()
        key=self.controls[0]['target']
        self.assertEqual(roles[key],self.rows[0]['target'])
        self.controls[0]['delta']=-9
        self.assertIsNone(self.select())
        self.controls[0]['delta']=-10
        draws[key][1][7]=(0,2,1)
        self.assertIsNone(self.select())
        draws[key][1][7]=(0,1,2)
        draws[key][0][1]=(0.,.001,1.)
        self.assertIsNone(self.select())

    def test_previous_rejection_site_has_its_own_integrity_gate(self):
        s = self.controls[0]
        s['failed'] = (s['index_offset'],provider.hashlib.sha256(s['stock'].encode()).hexdigest())
        self.assertTrue(self.select())
        s['failed'] = (s['index_offset'],'bad')
        with self.assertRaisesRegex(ValueError,'reference changed'):
            self.select()

    def test_ambiguous_or_blocked_update(self):
        alt=dict(self.rows[0],target='other')
        self.candidates['other']=self.candidates[self.rows[0]['target']]
        self.rows.append(alt)
        self.assertIsNone(self.select())
        self.rows.pop()
        self.rows[0]['blockers']=['unsafe']
        with self.assertRaisesRegex(ValueError,'ownership'):
            self.select()

    def test_sampled_bytes_and_snapshot(self):
        control=self.controls[0]
        words=struct.unpack('<9I',bytes.fromhex(control['visual'].split(':')[-2]))
        line='RoadPair: lane=0 slot=0 sampled=1 xz_mask=7 xyz_bits='+','.join(f'{v:08x}' for v in words)
        result=provider.paired_report(['RoadPair: enabled same-draw comparison',line,
            'RoadCounts: lane=0 slot=0 attempts=1 stock=0 visual=0',
            'RoadCounts: lane=0 slot=0 attempts=2 stock=0 visual=1'],self.controls)
        self.assertTrue(result['configured'])
        self.assertEqual(len(result['snapshots']),1)
        self.assertAlmostEqual(result['samples'][0]['y_minus_stock_m'][1],.16)
        self.assertFalse(result['visible_pixels_verified'])
