# SPDX-License-Identifier: GPL-2.0-or-later
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_vehicle_marker as runner


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).absolute()
        self.save = self.root/'original'
        self.save.mkdir()
        (self.save/'profile.sav').write_bytes(b'original')
        (self.save/'screenshots').mkdir()
        (self.save/'screenshots/DriveClub_old.png').write_bytes(b'old')
        self.inputs = [self.root/f'input file {i}' for i in range(5)]
        for p in self.inputs[:3]:
            p.write_bytes(p.name.encode())
        for p in self.inputs[3:]:
            p.mkdir()

    def test_read_only_prepared_inputs(self):
        boot, content, patches, update, base = self.inputs
        args = ['ignored.exe',boot,'--content-profile',content,'--patches',patches,
                '--app0',update,'--app0-base',base,'--user','old','--mods','old',
                '--stub-unresolved','--timeout','900']
        launcher = self.root/'launch.cmd'
        text = ' '.join(f'"{v}"' for v in args)+' 1>"stdout" 2>"stderr"'
        launcher.write_text(text)
        with patch.object(runner,'BOOT_HASH',runner.digest(boot)), patch.object(runner,'PATCH_HASH',runner.digest(patches)):
            self.assertEqual(runner.read_inputs(launcher),self.inputs)
            for bad in (text.replace('--app0-base','--mods'),text+'\n'+text,'other '+text):
                launcher.write_text(bad)
                with self.assertRaises(ValueError):
                    runner.read_inputs(launcher)
            launcher.write_text(text)
            patches.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                runner.read_inputs(launcher)

    def test_control_and_marker_keep_saves_separate_and_require_evidence(self):
        hashes = runner.tree_hashes(self.save)
        for case in ('control','marker','no-mount','no-result','stale-shot','error'):
            folder = self.root/case
            pack = folder/'mods'/runner.PACK
            pack.parent.mkdir(parents=True)
            pack.write_bytes(case.encode())

            def fake(command, cwd, env, stdout, stderr):
                self.assertEqual(Path(command[command.index('--user')+1]), folder/'user')
                self.assertEqual(Path(command[command.index('--mods')+1]), folder/'mods')
                self.assertEqual(command.count('--mods'), 1)
                self.assertEqual(env['BB_DMEM_MB'],'8056')
                self.assertIn('view=chase', env['BB_BENCHMARK'])
                self.assertNotIn('BB_MESH_PROBE',env)
                user = Path(env['BB_GPU_USER_DIR'])
                (user/'profile.sav').write_bytes(b'changed clone')
                if case != 'stale-shot':
                    (user/'screenshots/DriveClub_new.png').write_bytes(b'synthetic')
                if case != 'no-mount':
                    stdout.write(('Runtime: replaced by mods folder: /app0/'+runner.PACK+'\n').encode())
                if case != 'no-result':
                    stdout.write(b'Benchmark: racing at 7 s\nBenchmark: result mode=TimeTrial track=canada_road_circuit_02_n car=fe_458 tod=12\nBenchmark: done, exiting\n')
                return SimpleNamespace(returncode=int(case == 'error'))

            with patch.dict(os.environ, BB_MESH_PROBE='stale'), patch.object(runner.subprocess,'run',fake):
                args = (folder,folder/'runtime',self.inputs,self.save,hashes,runner.digest(pack))
                if case in ('control','marker'):
                    runner.launch(*args)
                    self.assertTrue((folder/'DriveClub_new.png').is_file())
                    self.assertFalse((folder/'DriveClub_old.png').exists())
                else:
                    with self.assertRaises(ValueError):
                        runner.launch(*args)
            self.assertEqual(hashes,runner.tree_hashes(self.save))
