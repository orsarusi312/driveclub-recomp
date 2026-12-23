# SPDX-License-Identifier: GPL-2.0-or-later
import os
from pathlib import Path
import struct
import subprocess
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import road_resources as road
from inspect_crest import capacity


def binary(stride):
    # Two sections, one finish fixup referring to a class, separate from plain strings.
    start = 64+2*stride
    data = bytearray(start+96)
    data[:8] = road.HK_MAGIC
    struct.pack_into('<I4BI',data,12,11,8,1,0,1,2)
    struct.pack_into('<19sx7I',data,64,b'__classnames__',start,*([48]*6))
    struct.pack_into('<19sx7I',data,64+stride,b'__data__',start+48,32,32,32,48,48,48)
    struct.pack_into('<32s',data,start+5,b'hkpRigidBody\0hkpOtherShape')
    struct.pack_into('<III',data,start+80,0,0,5)
    return data


class RoadTests(unittest.TestCase):
    def test_finish_fixup_vs_class_name(self):
        for stride in (48,64):
            data = b'wrapper'+binary(stride)
            result = road.inspect(data,{})
            record, = result['packfiles']
            self.assertEqual(record['finish_classes'],{'hkpRigidBody':1})
            self.assertEqual(record['offset'],7)
            self.assertIn('hkpOtherShape',result['class_strings_only'])
            self.assertEqual(record['sections'][-1]['offset'],7+64+2*stride+48)

    def test_fixup_target_must_be_exact_and_in_range(self):
        data = binary(48)+bytearray(32)
        struct.pack_into('<6I',data,64+48+24,32,32,48,80,80,80)
        at = 64+96+48+32
        struct.pack_into('<3I',data,at,8,1,16)
        struct.pack_into('<6I',data,at+16,0,0,5,16,0,18)
        links = road.packfile(data,0)['shape_fixup_contexts']
        self.assertEqual(links,[dict(prior_finish='hkpRigidBody',relative_offset=8,
                                     exact_destination='hkpOtherShape',count=1)])
        struct.pack_into('<I',data,at+8,17)
        self.assertEqual(road.packfile(data,0)['shape_fixup_contexts'],[])
        struct.pack_into('<I',data,at+8,32)
        with self.assertRaisesRegex(ValueError,'global fixup'):
            road.packfile(data,0)

    def test_malformed_packfiles_never_confirm_objects(self):
        bad = binary(48)
        struct.pack_into('<I',bad,len(bad)-12,9)
        for data in (bad,binary(48)[:-1],binary(64)[:24]):
            record, = road.inspect(data,{})['packfiles']
            self.assertIn('unsupported',record)
            self.assertNotIn('finish_classes',record)

    def test_coordinate_leads_require_three_exact_float_triplets(self):
        tri = ((1479.,60.,800.),(1481.,60.,800.),(1480.,61.,801.))
        anchors = {'near':{42:tri}}
        raw = b'x'+b''.join(struct.pack('<3fI',*v,0) for v in tri)
        result = road.spatial(raw,anchors)
        self.assertEqual(result['adjacent_spacing_bytes'],{'16':2})
        self.assertEqual(result['face_vertex_sets']['near'],[dict(face=42,offsets=[1,17,33])])
        self.assertFalse(road.spatial(raw[:-8],anchors)['face_vertex_sets']['near'])
        self.assertFalse(road.spatial(raw[:17]*3,anchors)['face_vertex_sets']['near'])

    def test_only_verified_direct_dependencies(self):
        def item(rid,kind,*deps):
            return dict(id=rid,type=kind,deps=deps)
        deps = [str(i) for i in range(61)]
        packs = dict(world=[item(road.MAIN,'world','a',*deps),item('a','havok'),
                           item(road.GROUND,'scene_object','s'),item(road.OVERHEAD,'scene_object','t'),
                           item('s','solids'),item('t','solids')],
                     patch=[item(road.PATCH,'world',road.PATCH_HK,*deps),item(road.PATCH_HK,'havok'),
                            item('p','scene_object','u'),item('u','solids')],
                     level=[item('002be82f4dc6afc9','level_data',road.ROAD),item(road.ROAD,'road_data')],
                     common=[item(i,'havok') for i in deps])
        choices,delta = road.targets(packs)
        self.assertEqual(choices['world'],{'a','s','t'})
        self.assertEqual(delta['main_only_havok'],['a'])
        packs['patch'].append(item('a','havok'))
        with self.assertRaisesRegex(ValueError,'ambiguous'):
            road.targets(packs)
        packs['patch'].pop()
        packs['patch'][0]['deps']=deps
        with self.assertRaisesRegex(ValueError,'delta'):
            road.targets(packs)

    def test_count_fit_is_insufficient_and_slots_cannot_be_reused(self):
        tiles = [dict(role='visual',id=n,positions=[(0,1,2)]*165,indices=[0]*768) for n in 'ab']
        slot = dict(position_buffer='vb',index_buffer='ib',target='mesh',vertex_bounds=[[0]*3,[1,2,3]],
                    vertices=200,triangles=300)
        other = dict(slot,target='other',position_buffer='other-vb')
        for alt in [dict(other,triangles=301),dict(other,vertices=166),
                    dict(other,vertex_bounds=[[0]*3,[1]*3])]:
            self.assertEqual(capacity([slot,alt],tiles,set())['distinct_pairs'],0)
        self.assertEqual(capacity([slot,other],tiles,{'vb'})['distinct_pairs'],0)
        self.assertEqual(capacity([slot,other],tiles,set())['distinct_pairs'],2)

    @unittest.skipUnless(os.environ.get('DCMOD') and os.environ.get('TRACK_FIXTURE'),'needs dcmod')
    def test_dcmod_selected_extraction(self):
        def cmd(*args):
            return subprocess.check_output([os.environ['DCMOD'],*map(str,args)],text=True)
        chosen = {'0003000000000001','0004000000000001'}
        rows = road.extract(cmd,os.environ['TRACK_FIXTURE'],(),chosen,{})
        self.assertEqual({r['id'] for r in rows},chosen)
        self.assertTrue(all('file' not in r and r['payload_id_matches'] for r in rows))
