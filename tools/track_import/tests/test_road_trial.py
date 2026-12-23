# SPDX-License-Identifier: GPL-2.0-or-later
import contextlib
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import road_trial as trial


class TrialTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.samples = [dict(sample=27,center=[1481,60.82,796]),
                        dict(sample=28,center=[1469,61.30,800])]
        pts = [(1451,60,782),(1499,60,782),(1451,60,815),(1499,60,815)]
        self.ground = dict.fromkeys(('crest','mixed'),(pts,[(0,1,2),(1,2,3)]))
        coords = struct.pack('<6f',1470,60,800,1580,55,770)
        self.raw = {'world':coords,'patch':b'header'+coords,'level':coords[:-4]+struct.pack('<f',775)}
        self.sources = {k:(k,()) for k in self.raw}
        self.prior = {k:[dict(id=k,sha256=hashlib.sha256(raw).hexdigest(),
                       float3_box_hits={'crest':1,'mixed':1})] for k,raw in self.raw.items()}
        self.prior['delta'] = dict(main_only_havok=['world'],patch_only_havok=['patch'],road_data='level')
        self.prior['wheel-surfaces'] = dict(wire_wheels=[],sign_draws=[
            dict(target='Shape2117',sign=[]),dict(target='Shape2115',sign=[])])

    def extract(self,cmd,layer,flags,selected,anchors,*,analyze):
        self.assertEqual(selected,{layer})
        return [analyze(dict(id=layer),self.raw[layer])]

    def compare(self):
        with patch.object(trial.road_resources,'extract',self.extract):
            trial.resources(None,self.sources,self.prior,self.ground,self.root,self.samples)

    def test_compare_exact_coordinates_independent_of_header(self):
        self.compare()
        report = json.loads((self.root/'comparison.json').read_text())
        self.assertEqual(report['ordered_xyz_bytes_equal'],{'crest':True,'mixed':True})
        self.assertFalse(report['native_contact_owner_verified'])
        self.assertFalse(report['loaded_provider_verified'])
        self.assertFalse(json.loads((self.root/'level.json').read_text())['owner_verified'])

    def test_changed_provider_or_region_stops(self):
        self.raw['patch'] += b'!'
        with self.assertRaisesRegex(ValueError,'changed road resource patch'):
            self.compare()
        self.assertFalse((self.root/'comparison.json').exists())
        self.raw['patch'] = self.raw['patch'][:-1]
        self.prior['level'][0]['float3_box_hits']['mixed'] = 2
        with self.assertRaisesRegex(ValueError,'coordinate replay differs'):
            self.compare()

    def test_failure_archive_excludes_staging_and_private_assets(self):
        (self.root/'work').mkdir()
        def fail(root,data):
            (root/'private').mkdir()
            (root/'private'/'stock.rpk').write_bytes(b'private')
            (root/'section.glb').touch()
            trial.write_json(root/'lift.json',dict(staged=False))
            raise ValueError('blocked')
        with patch.object(sys,'argv',['road_trial','--data-root',str(self.root)]), \
                patch.object(trial,'run',fail),contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(trial.main(),1)
        archive, = (self.root/'work').glob('road-trial-*/evidence.zip')
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(set(z.namelist()),{'lift.json','failure.json'})
            self.assertEqual(json.loads(z.read('failure.json')),dict(error='blocked'))
