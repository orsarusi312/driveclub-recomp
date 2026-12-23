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
