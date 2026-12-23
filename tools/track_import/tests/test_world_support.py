# SPDX-License-Identifier: GPL-2.0-or-later
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import world_support as support
import world_frames as preview
import world_wire as wire
import run_world_star as runner


class SupportTests(unittest.TestCase):
    def test_resource_links_keep_direction_and_ambiguous_providers(self):
        def row(name,kind,*deps):
            return dict(id=name,type=kind,deps=deps,names=[])
        packs = {'world':[row('s','scene_object','b'),row('b','rigid_body_bindings','h','missing'),
                          row('h','havok')],'level':[row('r','road_system','s')]}
        report = support.dependencies(packs,{'s'})
        self.assertEqual(report['unresolved_from_physics'],1)
        self.assertEqual(len(report['direct_edge_counts']),3)
        self.assertEqual(report['examples']['world/rigid_body_bindings -> world/havok'][0]['destination'],'h')
        packs['patch'] = [row('h','havok')]
        report = support.dependencies(packs,{'s'})
        self.assertEqual(report['ambiguous_edges'],1)
        self.assertNotIn('world/rigid_body_bindings -> world/havok',report['examples'])
        self.assertFalse(report['native_contact_owner_verified'])

    def test_wheel_support_is_just_visual_overlap(self):
        points = [(0,10,0),(1,11,0),(0,10,1)]
        hits = list(support.vertical_gaps(points,[(0,1,2),(2,1,0)],(.25,10.5,.25)))
        self.assertEqual([r['wheel_minus_visual_y'] for r in hits],[.25,.25])
        for query in ((.25,13,.25),(.9,10,.9)):
            self.assertEqual(list(support.vertical_gaps(points,[(0,1,2)],query)),[])
        self.assertEqual(list(support.vertical_gaps(points,[(1,1,1)],(.25,10,.25))),[])

    def test_capacity_rejects_index_and_indirect_vertex_aliases(self):
        row = dict(target='large',vertices=500,triangles=300,vertex_first=400,vertex_last=899,
                   position_buffer='p',relocation_buffers=['p'],index_buffer='ib',index_first=50,
                   index_count=900,position_stride=12,vertex_bounds=[[0]*3,[1]*3],
                   local_resource_consumers=[{'id':wire.SCENE}])
        with patch.object(support.world,'eligible',return_value=None):
            self.assertEqual(support.capacity([row])['largest'][0]['target'],'large')
            for peer in [dict(row,vertices=20,index_first=949,vertex_first=900),
                         dict(row,vertices=20,position_buffer='other',index_first=960)]:
                self.assertFalse(support.capacity([row,peer])['largest'])

    def test_sign_preview_never_overwrites_wire_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name,colour in [('old',b'\0'),('new',b'\xff')]:
                root = Path(tmp)/('world-replay-'+name)
                frames = root/'marker/frames'
                frames.mkdir(parents=True)
                raw = frames/'output_000_2x1.raw'
                raw.write_bytes(colour*8)
                _,file = runner.png(raw)
                data = dict(samples=[dict(sample=19,center=[1,2,3])],requests=[dict(sample=19,image=file)])
                (frames.parent/'approach.json').write_text(json.dumps(data))
                if name=='old':
                    archive = root/'evidence.zip'
                    with zipfile.ZipFile(archive,'x') as out:
                        out.writestr('marker/approach.json',json.dumps(data))
            with patch.object(preview,'WIRE_SHA',runner.digest(archive)):
                preview.comparison(root,sign=True)
            with zipfile.ZipFile(root/'comparison.zip') as out:
                self.assertNotEqual(out.read('wire/'+file),out.read('sign/'+file))
                self.assertEqual(json.loads(out.read('comparison.json'))['sign'][0]['nearest_wire_trigger'],file)
