# SPDX-License-Identifier: GPL-2.0-or-later
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import road_compare as road


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.at = lambda d:(-d-4,0,0)
        self.origin = (0,0,0)
        self.surfaces = [({0:(-40,h,-10),1:(40,h,-10),2:(0,h,10)},[(0,1,2)]) for h in (0,.16)]

    def record(self,y=.35,speed=20,side=0):
        poses = [dict(sample=i,center=[(1-i)*speed*.5,y,side],epoch=1,us=500000*i,
                      heading_rad=-1.57) for i in range(3)]
        wheels = [dict(sample=1,wheel=i,position=[0,y,side],load_N=3000) for i in range(4)]
        return dict(samples=poses,wheels=wheels,weighted_contacts=[dict(sample=1,wheel=i,weight=1)
                                                                    for i in range(4)])

    def measure(self,record):
        return road.measure(record,self.origin,self.at,*self.surfaces)

    def test_visual_only_and_physical_signal_are_distinct(self):
        stock = self.measure(self.record())
        self.assertAlmostEqual(stock[0]['above_visual_m'],.19)
        for delta in (0,.16):
            result = road.pairing(stock,self.measure(self.record(.35+delta)))
            self.assertEqual(result['coverage'],'paired')
            self.assertAlmostEqual(result['median_wheel_delta_grade_corrected_m'],delta)
            self.assertFalse(result['native_collision_verified'])

    def test_speed_lateral_unloaded_or_missing_do_not_validate(self):
        stock = self.measure(self.record())
        for data in (self.record(speed=27),self.record(side=1)):
            self.assertFalse(road.pairing(stock,self.measure(data))['pairs'])
        data = self.record()
        data['wheels'][1]['load_N']=0
        data['weighted_contacts'][2]['weight']=0
        result = road.pairing(stock,self.measure(data))
        self.assertEqual(result['matched_high_rise_pairs'],2)
        self.assertIsNone(result['median_wheel_delta_grade_corrected_m'])
        self.assertEqual(result['coverage'],'insufficient')
        data['samples'][1]['epoch']=2
        with self.assertRaisesRegex(ValueError,'discontinuous'):
            self.measure(data)

    def test_capture_pairing_and_private_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = {}
            for label in road.LABELS:
                path = root/label/'frames'
                path.mkdir(parents=True)
                raw = path/'output_0_2x1.raw'
                raw.write_bytes(bytes(8))
                _,name = road.runner.png(raw)
                frames[label] = [dict(station=-20,side=0,heading=0,name=name)]
                (root/label/'stock.rpk').touch()
                (root/label/'profile.sav').touch()
            pairs = road.nearest_frames(frames)
            self.assertEqual(len(pairs),1)
            frames['visual'][0]['station']=-50
            self.assertFalse(road.nearest_frames(frames))
            road.write_json(root/'frame-pairs.json',pairs)
            road.archive(root)
            with zipfile.ZipFile(root/'evidence.zip') as z:
                self.assertTrue(all(p.endswith(('.png','.json')) for p in z.namelist()))
                self.assertIn('visual/pair-0.png',z.namelist())
                self.assertIn('stock/preview/output_0_2x1.png',z.namelist())

    def test_baseline_excludes_profile_bleed_and_mismatched_pairs(self):
        row = self.measure(self.record())[0]
        observations = [dict(row,station_m=d,planned_delta_m=dy)
                        for d,dy in [(-22,0),(-17,.012),(0,.16),(18,0)]]
        result = road.pairing(observations,observations)
        for section in ('before','after'):
            self.assertEqual(result['outside_rise'][section],dict(pairs=1,median_m=0))

    def test_archive_hash_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/'evidence.zip'
            with zipfile.ZipFile(file,'w') as z:
                z.writestr('run.json',json.dumps({}))
            with self.assertRaisesRegex(ValueError,'archive differs'):
                road.reference(file)

    def test_grade_check_cannot_create_pairs(self):
        stock = self.measure(self.record())
        raised = self.measure(self.record(side=2.11))
        ref = dict(raised[2],station_m=17,planned_delta_m=0,above_visual_m=.35)
        result = road.pairing(stock,raised+[ref])
        self.assertEqual(result['coverage'],'insufficient')
        self.assertAlmostEqual(result['minimum_same_wheel_lateral_within_4m'],2.11)
        entry = result['independent_grade_checks']['visual']['high_minus_outside_medians'][2]
        self.assertEqual((entry['high'],entry['before'],entry['after']),(1,0,1))
        self.assertAlmostEqual(entry['above_stock_m'],0)
        self.assertAlmostEqual(entry['above_visual_m'],-.16)
        self.assertNotIn('above_stock_m',road.grade_check(raised)['high_minus_outside_medians'][2])

    def test_changed_triangle_probe_checks_order_indices_and_y_only(self):
        before = {1:(0,0,0),5:(1,0,0),4:(0,0,1),9:(2,0,1)}
        after = {v:(x,.15 if v!=9 else 0,z) for v,(x,y,z) in before.items()}
        faces = [(1,4,9)]+[(4,5,1)]*8
        report = road.road_signature('draw',(before,faces),(after,faces))
        self.assertEqual(report['index_offset'],3)
        self.assertEqual(report['stock'].split(':')[-1],'040005000100'*8)
        self.assertNotEqual(report['stock'],report['visual'])
        xyz = bytes.fromhex(report['visual'].split(':')[-2])
        self.assertEqual(xyz,b''.join(road.world.XYZ.pack(*after[v]) for v in (4,5,1)))
        for invalid in ((before,faces),(after,faces[::-1]),({**after,1:(2,.15,0)},faces)):
            with self.assertRaises(ValueError):
                road.road_signature('draw',(before,faces),invalid)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            log = ('RoadDraw: configured 4 slots, test\nRoadDraw: lane=0 armed\n'
                   'RoadDraw: lane=0 slot=0 count=27 offset=3 matched=1 serial=5\n')
            (p/'stderr.log').write_text(log)
            draw = road.draw_report(p,[report])
            self.assertTrue(draw['armed'])
            self.assertEqual(draw['matched_draws'][0]['target'],'draw')
            self.assertFalse(draw['visible_pixels_verified'])
            with self.assertRaises(ValueError):
                road.draw_report(p,[dict(report,count=24)])

    def test_road_trigger_uses_ai_and_excludes_manual_probe(self):
        import io
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch.object(road.subprocess,'Popen') as child:
                child.return_value.__enter__.return_value.stdout = [
                    b'Benchmark: racing at 2 s\n',
                    b'TrackProbe: sample=1 epoch=1 us=40000 state=A vehicle=B pose_valid=1 center=1,2,3 heading_rad=0\n']
                env = {}
                road.runner.capture([],cwd=folder/'runtime',env=env,stdout=io.BytesIO(),stderr=None,
                                    aim=dict(center=(1,2,3),distance_m=0),road_draws='four',
                                    road_pair=('reference','prior'))
                self.assertEqual(env['BB_ROAD_DRAW'],'four')
                self.assertEqual(env['BB_ROAD_REFERENCE'],'reference')
                self.assertEqual(env['BB_ROAD_ANCHOR'],'prior')
                self.assertIn('drive=ai',env['BB_BENCHMARK'])
                self.assertEqual(env['BB_TRACK_PROBE_CREST'],'1')
                self.assertNotIn('BB_MESH_PROBE',env)
                self.assertTrue(Path(env['BB_MESH_PROBE_TRIGGER']).exists())
