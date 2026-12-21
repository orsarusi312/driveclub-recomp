# SPDX-License-Identifier: GPL-2.0-or-later
import io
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

    def test_cached_stock_requires_exact_verified_archive(self):
        stock = self.root/'work'/runner.EXTRACTION/'source'/runner.PACK
        stock.parent.mkdir(parents=True)
        stock.write_bytes(b'stock\x00\n')
        dcmod = self.root/'dcmod.exe'
        env = runner.child_env(self.root)
        for data, code in [(stock.read_bytes(), 0), (b'changed', 0), (stock.read_bytes(), 1)]:
            with patch.object(runner.subprocess, 'Popen') as proc:
                child = proc.return_value.__enter__.return_value
                child.stdout = io.BytesIO(data)
                child.wait.return_value = code
                params = (self.root, self.root, dcmod, self.inputs, env)
                if code or data != stock.read_bytes():
                    with self.assertRaisesRegex(ValueError, 'cached Ferrari'):
                        runner.stock_pack(*params)
                else:
                    self.assertEqual(runner.stock_pack(*params), (stock, runner.digest(stock)))
                self.assertEqual(proc.call_args.args[0][:5],
                                 [str(dcmod), 'archive', 'cat', runner.PACK, '--verify'])
                self.assertIs(proc.call_args.kwargs['env'], env)
        self.assertEqual(stock.read_bytes(), b'stock\x00\n')
        self.assertFalse((self.root/'source').exists())

    def test_dll_paths_and_loader_failures_are_child_only(self):
        cache = self.root/'MSYS2/clang64/bin'
        with self.assertRaisesRegex(ValueError, 'CLANG64'):
            runner.child_env(cache)
        cache.mkdir(parents=True)
        with patch.dict(os.environ, PATH='existing', BB_RPK_DEBUG_OPEN='1'):
            env = runner.child_env(cache)
            paths = env['PATH'].split(os.pathsep)
            self.assertEqual(paths, [str(cache), 'existing'])
            self.assertEqual(paths[-1], 'existing')
            self.assertNotIn('BB_RPK_DEBUG_OPEN', env)
            self.assertEqual(os.environ['PATH'], 'existing')
        for code in (0xC0000135, -1073741515, 0xC000007B, 0xC0000139):
            with self.assertRaisesRegex(ValueError, 'DLL'):
                runner.check_loader(code, 'dcmod')

    def test_full_detail_requires_launcher_stamp_and_pack(self):
        compiler = self.root/'clang++.exe'
        compiler.touch()
        for detail in (0, 1):
            root = self.root/str(detail)
            root.mkdir()
            def fake(command, **kwargs):
                if command[0] == str(compiler):
                    self.assertIn(str(self.root/'launcher/graphics.cpp'), command)
                    self.assertIn(str(self.root/'launcher/datx.cpp'), command)
                else:
                    self.assertEqual(command[1:], list(map(str, [*self.inputs[3:], root/'graphics'])))
                    graphics = root/'graphics'
                    graphics.mkdir()
                    (graphics/'global.rpk').write_bytes(b'test pack')
                    (graphics/'stamp.txt').write_text(
                        f'graphics-2 0 0 car {detail} opponents 0 scenery 0 reflections 0 dynres 1')
                return SimpleNamespace(returncode=0)

            with patch.object(runner.subprocess, 'run', fake):
                params = self.root, root, self.inputs, {}, self.root
                if detail:
                    dest, checksum = runner.full_detail(*params)
                    self.assertEqual(checksum, runner.digest(dest/'global.rpk'))
                else:
                    with self.assertRaisesRegex(ValueError, 'launcher graphics'):
                        runner.full_detail(*params)

    def test_executable_only_without_legacy_dll_cache(self):
        (self.root/'work').mkdir()
        out = self.root/'out'
        out.mkdir()
        (out/'dcmod.exe').write_bytes(b'tool')
        exe = out/runner.EXE
        exe.write_bytes(b'executable')
        prior = self.root/'pair'
        (prior/'runtime').mkdir(parents=True)
        (prior/'runtime'/'stale.dll').write_bytes(b'old')

        def prepare(dcmod, source, folder, env, star):
            self.assertTrue(star)
            for label in ('control','marker'):
                (folder/label).mkdir(parents=True)
            return dict(control_sha256='abc', marker_sha256='def', write_mode='xyz-indices',
                        peers_checked=237)

        with patch.object(runner,'read_inputs',return_value=self.inputs), \
             patch.object(runner,'full_detail',return_value=(out,'test-global')), \
             patch.object(runner,'EXE_HASH',runner.digest(exe)), \
             patch.object(runner,'vehicle_files',return_value=[runner.PACK]), \
             patch.object(runner,'stock_pack',return_value=(None,'abc')), \
             patch.object(runner.subprocess,'check_output',return_value='git-hash'), \
             patch.object(runner,'prepare',prepare), patch.object(runner,'launch') as launch:
            runner.run(self.root,prior,self.save,out)
            self.assertEqual(launch.call_count,2)
            for call in launch.call_args_list:
                self.assertEqual([f.name for f in call.args[1].iterdir()],[runner.EXE])
                self.assertEqual(call.args[-3:],(out,out,'test-global'))

    def test_control_and_marker_keep_saves_separate_and_require_evidence(self):
        hashes = runner.tree_hashes(self.save)
        graphics = self.root/'graphics'
        graphics.mkdir()
        (graphics/'global.rpk').write_bytes(b'global')
        for case in ('control','marker','no-mount','no-detail','no-global','no-result','stale-shot','error','mismatch'):
            folder = self.root/case
            pack = folder/'mods'/runner.PACK
            pack.parent.mkdir(parents=True)
            pack.write_bytes(case.encode())

            def fake(command, cwd, env, stdout, stderr):
                self.assertEqual(Path(command[command.index('--user')+1]), folder/'user')
                self.assertEqual(Path(command[command.index('--mods')+1]), folder/'mods')
                self.assertEqual(command.count('--mods'), 2)
                self.assertIn(str(graphics),command)
                self.assertEqual(env['BB_DMEM_MB'],'8056')
                self.assertIn('view=chase', env['BB_BENCHMARK'])
                self.assertNotIn('BB_MESH_PROBE',env)
                self.assertEqual(env['BB_RPK_TRACE_FILE'],str(folder/'trace.txt'))
                if case == 'mismatch':
                    stderr.write(b'RpkTrace: position-prefix=MISMATCH\n')
                if case == 'marker':
                    stderr.write(b'RpkTrace: position-prefix=verified\n')
                user = Path(env['BB_GPU_USER_DIR'])
                (user/'profile.sav').write_bytes(b'changed clone')
                if case != 'stale-shot':
                    (user/'screenshots/DriveClub_new.png').write_bytes(b'synthetic')
                if case != 'no-mount':
                    stdout.write(('Runtime: replaced by mods folder: /app0/'+runner.PACK+'\n').encode())
                if case != 'no-global':
                    stdout.write(b'Runtime: replaced by mods folder: /app0/global.rpk\n')
                if case != 'no-detail':
                    stdout.write(b'Benchmark: ran render=2048x1152 car_detail=1 opponent_detail=0\n')
                if case != 'no-result':
                    stdout.write(b'Benchmark: racing at 7 s\nBenchmark: result mode=TimeTrial track=canada_road_circuit_02_n car=fe_458 tod=12\nBenchmark: done, exiting\n')
                return SimpleNamespace(returncode=int(case == 'error'))

            with patch.dict(os.environ, BB_MESH_PROBE='stale'), patch.object(runner.subprocess,'run',fake):
                args = (folder,folder/'runtime',self.inputs,self.save,hashes,runner.digest(pack),self.root,
                        graphics,runner.digest(graphics/'global.rpk'))
                if case in ('control','marker'):
                    runner.launch(*args)
                    self.assertTrue((folder/'DriveClub_new.png').is_file())
                    if case == 'marker':
                        self.assertIn('position-prefix=verified', (folder/'reads.txt').read_text())
                    self.assertFalse((folder/'DriveClub_old.png').exists())
                else:
                    with self.assertRaises(ValueError):
                        runner.launch(*args)
            self.assertEqual(hashes,runner.tree_hashes(self.save))
