#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run a private stock/marker comparison using the user's verified pair-draw runtime."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

from vehicle_marker import PACK, check_loader, digest
from vehicle_body_lift import prepare, vehicle_files
from track_import import require

PAIR = 'pair-draw-c84b4c0c50da4fa887e7ed6307439472'
EXTRACTION = 'vehicle-marker-10dunna4'
CLANG64 = Path(r'H:\MSYS2\clang64\bin')
SAVE = 'road742-reader-consumer-123c703077484a289814451bdea22d5e'
EXE = 'DriveClubGame.diagnostics.exe'
EXE_HASH = '4d6e82c964bd06bd866ad8e38da0b5eb2ab9503749bde1bfe8ee69101fe7b2cf'
BOOT_HASH = '839d2995699c9179d6510ba773702b47a44eac8196038f23c27abe2ce3cbb971'
PATCH_HASH = '6c74a934406609495aa36ae0f71ee84a976f6018c37a535790d8af6a0917a761'
RACE = 'track=canada_road_circuit_02_n,car=fe_458,mode=TimeTrial,view=chase,drive=none,tod=12,weather=Clear,warmup=3,seconds=30,timeout=300'


def read_inputs(launcher):
    # Parse only the five input paths. Never execute the old batch file, reuse its
    # output paths or inherit its mod arguments, environment or redirections.
    lines = [line for line in launcher.read_text(encoding='ascii').splitlines() if '--content-profile' in line]
    require(len(lines) == 1, 'missing or ambiguous prior launch command')
    command = lines[0].split(' 1>', 1)[0]
    parts = re.findall(r'"([^"]*)"', command)
    require(' '.join(f'"{v}"' for v in parts) == command and len(parts) == 17 and
            parts[2:14:2] == ['--content-profile','--patches','--app0','--app0-base','--user','--mods']
            and parts[14:16] == ['--stub-unresolved','--timeout'], 'unexpected prior launcher format')
    paths = [Path(parts[i]) for i in (1,3,5,7,9)]
    require(all(p.is_absolute() for p in paths) and all(p.is_file() for p in paths[:3])
            and all(p.is_dir() for p in paths[3:]), 'prepared files or ASCII junctions missing')
    require(digest(paths[0]) == BOOT_HASH and digest(paths[2]) == PATCH_HASH, 'prepared image or patches differ')
    return paths


def tree_hashes(root):
    result = {}
    for p in [root, *root.rglob('*')]:
        flags = getattr(p.lstat(), 'st_file_attributes', 0)
        require(not p.is_symlink() and not flags & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                'save links and junctions are unsupported')
        if p.is_file():
            result[p.relative_to(root)] = digest(p)
    require(any(p.name.lower() == 'profile.sav' for p in result), 'missing profile.sav')
    return result


def child_env(dll_dir):
    require(dll_dir.is_dir(), f'CLANG64 DLL directory unavailable: {dll_dir}')
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith('BB_')}
    env['PATH'] = os.pathsep.join([str(dll_dir)] + ([env['PATH']] if env.get('PATH') else []))
    return env


def stock_pack(repo, root, dcmod, inputs, env):
    cached = repo/'work'/EXTRACTION/'source'/PACK
    args = ['--verify', '--update', str(inputs[3]), '--base', str(inputs[4])]
    if cached.exists():
        # The earlier run stopped before recording a pack hash. Compare the
        # cached extraction with verified archive bytes without writing either.
        with subprocess.Popen([str(dcmod), 'archive', 'cat', PACK, *args], cwd=root,
                              env=env, stdout=subprocess.PIPE) as child:
            archive = hashlib.sha256()
            for block in iter(lambda: child.stdout.read(1024*1024), b''):
                archive.update(block)
            code = child.wait()
        check_loader(code, dcmod)
        require(code == 0 and digest(cached) == archive.hexdigest(),
                'cached Ferrari pack did not match the verified archive')
        print(f'Reusing verified stock pack {cached}', flush=True)
        return cached, archive.hexdigest()
    result = subprocess.run([str(dcmod), 'archive', 'extract', PACK, *args, '-o', str(root/'source')],
                            cwd=root, env=env)
    check_loader(result.returncode, dcmod)
    require(result.returncode == 0, 'Ferrari archive extraction failed')
    source = root/'source'/PACK
    return source, digest(source)


def full_detail(repo, root, inputs, env, dll_dir, *, scenery=False):
    """Use the actual launcher implementation, with no access to its settings directory."""
    compiler = dll_dir/'clang++.exe'
    require(compiler.is_file(), f'CLANG64 compiler missing: {compiler}')
    output = root/'graphics'
    exe = root/'vehicle-detail.exe'
    build = [compiler, '-std=c++20', '-municode', '-O1', '-include', 'cstdlib',
             repo/'tools/track_import/vehicle_detail.cpp', repo/'launcher/graphics.cpp',
             repo/'launcher/datx.cpp', '-o', exe]
    with (root/'detail.log').open('xb') as log:
        for command in (build, [exe, inputs[3], inputs[4], output] + (['--scenery'] if scenery else [])):
            result = subprocess.run(list(map(str,command)), env=env, cwd=root, stdout=log, stderr=log)
            check_loader(result.returncode, command[0])
            require(result.returncode == 0, f'full-detail preparation failed, see {root/"detail.log"}')
    stamp = (output/'stamp.txt').read_text(encoding='ascii')
    require(stamp.startswith('graphics-') and f' car 1 opponents 0 scenery {2 if scenery else 0} reflections 0 ' in stamp
            and (output/'global.rpk').stat().st_size > 0, 'unexpected launcher graphics output')
    return output, digest(output/'global.rpk')


def launch(folder, runtime, inputs, save, hashes, pack_hash, dll_dir, graphics, global_hash,
           *, pack_name=PACK, capture=None):
    image, profile, patches, update, base = inputs
    user, mods = folder/'user', folder/'mods'
    pack = mods/pack_name
    require(digest(pack) == pack_hash, 'unexpected loose pack before launch')
    require(digest(graphics/'global.rpk') == global_hash, 'full-detail pack changed')
    shutil.copytree(save, user)
    require(tree_hashes(user) == hashes, 'cloned user files differ')
    env = child_env(dll_dir)
    env.update(BB_DMEM_MB='8056', BB_BENCHMARK=RACE, BB_GPU_USER_DIR=str(user),
               BB_CONFIG=str(user/'driveclub.ini'), BB_TOGGLE_FILE=str(user/'toggles.txt'),
               BB_CRASH_DIR=str(folder), BB_BENCHMARK_OUT=str(folder/'result.txt'),
               BB_RPK_TRACE_FILE=str(folder/'trace.txt'), VK_LOADER_LAYERS_DISABLE='~implicit~')
    command = [runtime/EXE, image, '--content-profile', profile, '--patches', patches,
               '--app0', update, '--app0-base', base, '--user', user, '--mods', mods,
               '--mods', graphics, '--stub-unresolved', '--timeout', '420']
    if capture is None:
        print(f'{folder.name}: keep the car stationary. Press Print Screen in chase view during the race.', flush=True)
    with (folder/'stdout.log').open('xb') as out, (folder/'stderr.log').open('xb') as err:
        execute = subprocess.run if capture is None else capture
        result = execute(list(map(str, command)), cwd=runtime, env=env, stdout=out, stderr=err)
    (folder/'exit-code.txt').write_text(str(result.returncode), encoding='ascii')
    check_loader(result.returncode, EXE)
    require(digest(pack) == pack_hash and tree_hashes(save) == hashes, 'pack or source save changed')
    require(digest(graphics/'global.rpk') == global_hash, 'full-detail pack changed during launch')
    log = (folder/'stdout.log').read_text(encoding='utf-8', errors='replace')
    require(result.returncode == 0 and 'Benchmark: racing at ' in log and
            'Benchmark: result mode=TimeTrial track=canada_road_circuit_02_n car=fe_458 ' in log
            and 'Benchmark: done, exiting' in log, 'benchmark did not finish the expected race')
    require('Runtime: replaced by mods folder: /app0/'+pack_name in log, 'pack override not confirmed')
    require('Runtime: replaced by mods folder: /app0/global.rpk' in log and ' car_detail=1 ' in log,
            'full-detail graphics override or benchmark setting was not confirmed')
    trace = [line for line in (folder/'stderr.log').read_text(encoding='utf-8', errors='replace').splitlines()
             if 'RpkTrace:' in line]
    (folder/'reads.txt').write_text('\n'.join(trace)+'\n', encoding='utf-8')
    require(not any('MISMATCH' in line for line in trace), 'RPK trace mismatch, inspect reads.txt')
    observed = any('position-prefix=verified' in line for line in trace)
    if capture is not None:
        require(' scenery_detail=2 ' in log, 'scenery detail setting unconfirmed')
        return
    print(f'{folder.name}: expected position prefix observed at file read = {observed}')
    shots = [p for p in (user/'screenshots').glob('DriveClub_*.png')
             if p.relative_to(user) not in hashes and p.stat().st_size > 0]
    require(shots, 'no fresh Print Screen PNG in this run')
    for shot in shots:
        shutil.copyfile(shot, folder/shot.name)
    print(f'{folder.name}: {len(shots)} new screenshot(s). Inspect visually before drawing conclusions.')


def run(repo, pair, save, dll_dir, experiment='star'):
    dcmod = repo/'out/dcmod.exe'
    env = child_env(dll_dir)
    inputs = read_inputs(pair/'launch.cmd')
    exe = next((p for p in (pair/'runtime'/EXE, repo/'out'/EXE)
                if p.is_file() and digest(p) == EXE_HASH), None)
    require(exe, 'expected the verified diagnostics executable in pair/runtime or out')
    hashes = tree_hashes(save)
    root = Path(tempfile.mkdtemp(prefix=f'body-{experiment}-', dir=repo/'work'))
    print(f'Writing only to {root}', flush=True)
    graphics, global_hash = full_detail(repo, root, inputs, env, dll_dir)
    metadata = dict(commit=subprocess.check_output(['git','rev-parse','HEAD'], cwd=repo, text=True).strip(),
                    benchmark=RACE, experiment=experiment, executable=digest(exe), dcmod=digest(dcmod), dll_dir=str(dll_dir),
                    vehicle_packs=vehicle_files(dcmod, env, inputs), global_sha256=global_hash,
                    image=digest(inputs[0]), profile=digest(inputs[1]), patches=digest(inputs[2]))
    (root/'run.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    source, stock_hash = stock_pack(repo, root, dcmod, inputs, env)
    out = root/'comparison'
    report = prepare(dcmod, source, out, env=env, star=experiment == 'star')
    require(report['control_sha256'] == stock_hash, 'stock pack changed during preparation')
    if experiment == 'star':
        print(f"Star verified locally: {report['write_mode']}, {report['peers_checked']} peers checked",
              flush=True)
    for label in ('control','marker'):
        folder = out/label
        local = folder/'runtime'
        local.mkdir()
        # App-local DLLs override PATH on Windows. Copy only the verified EXE.
        shutil.copyfile(exe, local/EXE)
        require(digest(local/EXE) == EXE_HASH, 'runtime executable changed')
        launch(folder, local, inputs, save, hashes, report[label+'_sha256'], dll_dir, graphics, global_hash)
    cue = 'a hollow five-point star between two rings' if experiment == 'star' else 'raised bodywork'
    print(f'Comparison captured in {out}. Look for {cue}.')


if __name__ == '__main__':
    repo = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pair', type=Path, default=repo/'work'/PAIR)
    parser.add_argument('--experiment', choices=('star', 'lift'), default='star')
    parser.add_argument('--dll-dir', type=Path, default=CLANG64)
    parser.add_argument('--save', type=Path, default=repo/'work'/SAVE/'user')
    options = parser.parse_args()
    try:
        require(sys.platform == 'win32', 'requires Windows and the previous local installation')
        run(repo, options.pair.absolute(), options.save.absolute(), options.dll_dir.absolute(), options.experiment)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(f'vehicle-marker stopped: {error}')
