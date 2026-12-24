# SPDX-License-Identifier: GPL-2.0-or-later
import importlib.util
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import wheel_fields as wf


@unittest.skipUnless(importlib.util.find_spec('capstone'),'optional offline decoder')
class Tests(unittest.TestCase):
    def decode(self,code):
        return wf.sites(bytes.fromhex('554889e5 '+code),0x1000,wf.native.disassembler())

    def test_stores_with_nearby_call(self):
        row, = self.decode('e800000000 488983e0020000 f30f1183f8020000 c3')
        self.assertTrue(row['both_stored'])
        self.assertEqual(row['preceding_calls'][0]['site'],'0x1004')
        self.assertEqual(row['base'],'rbx')

    def test_do_not_join_registers_frames_or_reads(self):
        self.assertFalse(self.decode('488983e0020000 f30f1187f8020000'))
        self.assertFalse(self.decode('488983e0020000 c3 554889e5 f30f1183f8020000'))
        row, = self.decode('488b83e0020000 f30f1083f8020000')
        self.assertFalse(row['both_stored'])

    def test_vector_store_can_span_pointer_and_weight(self):
        row, = self.decode('4889d8 0f1183f0020000 c3')
        self.assertTrue(row['both_stored'])
        self.assertEqual(row['before_first_store'][-1]['site'],'0x1004')
        load, = self.decode('0f1083f0020000 c3')
        self.assertFalse(load['both_stored'])

    def test_guarded_fragments_preserve_gap(self):
        class Linked:
            def code(self,at,size):
                if at<=500<at+size:
                    raise ValueError('patch intersects')
                return b'x'*size
        skipped = []
        parts = list(wf.guarded_runs(Linked(),0,1100,skipped))
        self.assertEqual(len(parts),2)
        self.assertLessEqual(len(parts[0][1]),500)
        self.assertGreater(parts[1][0],500)
        self.assertEqual(sum(len(code) for at,code in parts)+sum(n for at,n in skipped),1100)

    def test_immediate_clear_and_aligned_bulk_store_are_not_scalar_pairs(self):
        clear, = self.decode('48c783e002000000000000 c783f802000000000000 c3')
        self.assertTrue(clear['only_immediate_clears'])
        self.assertFalse(clear['possible_scalar_pair'])
        store, = self.decode('c5f82983f0020000 c3')
        self.assertTrue(store['both_stored'])
        self.assertFalse(store['possible_scalar_pair'])
        load, = self.decode('c5f82883f0020000 c3')
        self.assertFalse(load['both_stored'])

    def test_unrolled_surface_stores_and_single_array_loop(self):
        pair, = self.decode('488983b0080000 f30f1183c8080000 c3')
        self.assertTrue(pair['possible_scalar_pair'])
        self.assertEqual(pair['stride_multiple'],1)
        self.assertEqual(pair['field_accesses'][0]['offset'],'0x2e0')
        self.assertFalse(self.decode('488983b0080000 f30f1183f8020000 c3'))
        loop, = self.decode('488984cbe0020000 c3')
        self.assertTrue(loop['indexed_scalar_store'])
        self.assertFalse(loop['possible_scalar_pair'])
        self.assertEqual(loop['field_accesses'][0]['index'],'rcx')
