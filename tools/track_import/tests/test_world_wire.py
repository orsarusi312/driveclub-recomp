# SPDX-License-Identifier: GPL-2.0-or-later
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import run_world_star as runner
import world_frames as preview
import world_wire as wire


def route():
    return [dict(sample=i,epoch=1,us=i*500000,center=(2048-20*i,61,803)) for i in range(40)]


def tube(n=5):
    points,faces = {},[]
    for i in range(n):
        x,y,z = (a+(b-a)*i/(n-1) for a,b in zip(*wire.EXPECTED))
        for j,(dy,dz) in enumerate([(0,0),(.02,0),(.01,.02),(0,0)]):
            points[3+4*i+j] = (x,y+dy,z+dz)
            if j<3 and i<n-1:
                v = 3+4*i+j
                faces.extend([(v,v+1,v+4),(v+1,v+5,v+4)])
    return points,faces


class WireTests(unittest.TestCase):
    def test_profile_clearance_and_rejected_layouts(self):
        points,faces = tube(17)
        moved,stats = wire.bend(points,faces)
        self.assertEqual(stats['sections'],17)
        self.assertEqual(points.keys(),moved.keys())
        for v in moved:
            self.assertTrue(all(a<=p<=b for a,p,b in zip(wire.EXPECTED[0],moved[v],wire.EXPECTED[1])))
        self.assertGreater(moved[3][1]-moved[19][1],1)
        self.assertEqual(moved[3],moved[6])
        with self.assertRaisesRegex(ValueError,'nonlocal'):
            wire.bend(points,faces+[(3,4,20)])
        with self.assertRaisesRegex(ValueError,'thickness'):
            wire.bend({v:points[v-(v-3)%4] for v in points},faces)
        with self.assertRaisesRegex(ValueError,'bounds'):
            wire.bend({v:(x,y,z+20) for v,(x,y,z) in points.items()},faces)
        with self.assertRaisesRegex(ValueError,'both windings'):
            wire.bend(points,[f for f in faces if (f[0]-3)%4==0]+
                      [f for f in faces if (f[0]-3)%4==1 and f[1]-f[0]==4])

    def test_road_anchor_crossing_and_no_extrapolation(self):
        r = route()
        self.assertTrue(wire.measure(r)['crossing_confirmed'])
        self.assertAlmostEqual(wire.crossing(r)['distance_m'],580)
        self.assertTrue(runner.passage(r,wire.crossing(r))['passed_planned_coordinate'])
        self.assertFalse(wire.measure(r[:27])['crossing_confirmed'])
        self.assertFalse(wire.measure([dict(s,center=(*s['center'][:2],836)) for s in r])['crossing_confirmed'])
        r[29]['epoch']=2
        self.assertFalse(wire.measure(r)['crossing_confirmed'])

    def test_capture_probe_only_on_approach(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {}
            def logs():
                yield b'Benchmark: racing at 2 s\n'
                for i,s in enumerate(route()):
                    self.assertEqual((root/'wire.trigger').exists(),i>23)
                    yield (f'TrackProbe: sample={i} epoch=1 us={s["us"]} state=A pose_valid=1 '
                           f'center={s["center"][0]},61,803 heading_rad=0\n').encode()
            with patch.object(subprocess,'Popen') as child:
                child.return_value.__enter__.return_value.stdout = logs()
                runner.capture([],cwd=root/'runtime',env=env,stdout=io.BytesIO(),stderr=None,
                               aim=wire.crossing(route()),signature='wire')
            self.assertEqual(env['BB_MESH_PROBE'],'wire')
            self.assertEqual(env['BB_MESH_PROBE_TRIGGER'],str(root/'wire.trigger'))

    def test_previews_only_from_known_frame_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for label in ('old','new'):
                folder = root/('world-replay-'+label)/'marker'
                frames = folder/'frames'
                frames.mkdir(parents=True)
                raw = frames/'output_000_1280x2.raw'
                raw.write_bytes(bytes([1,2,3,0,4,5,6,0])*1280)
                _,name = runner.png(raw)
                data = dict(samples=route(),requests=[dict(sample=2,image=name),dict(sample=3,image='../x')])
                (folder/'approach.json').write_text(json.dumps(data))
            prior = root/'world-replay-old/evidence.zip'
            with zipfile.ZipFile(prior,'x') as z:
                z.writestr('marker/approach.json',json.dumps(data))
                z.writestr('marker/'+name,(frames/name).read_bytes())
            with zipfile.ZipFile(root/'world-frames.zip','x') as z:
                z.writestr('nested/'+name,(frames/name).read_bytes())
            (prior.parent/'marker/frames'/name).unlink()
            with patch.object(preview,'DIAMOND_SHA',runner.digest(prior)):
                preview.comparison(folder.parent)
            with zipfile.ZipFile(folder.parent/'comparison.zip') as z:
                self.assertEqual(len(z.namelist()),3)
                self.assertEqual(json.loads(z.read('comparison.json'))['wire'][0]['trigger_separation_m'],0)
                self.assertEqual(zlib.decompress(z.read('diamond/'+name)[41:-16]),b'\0'+bytes([1,2,3])*640)
