# SPDX-License-Identifier: GPL-2.0-or-later
import json
import io
import os
from pathlib import Path, PureWindowsPath
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from types import SimpleNamespace
import zipfile
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import run_world_star as runner
import world_star as world
import world_replay as replay
import replay_world_star as offline

PLAYER = runner.PLAYER_SOURCE+'\n'+runner.PLAYER_INSTALLED+'\n'
EXE = b'TrackProbePath: source=%s\0BB_TRACK_PROBE_SOURCE\0BB_FRAME_DUMP_TRIGGER'


def route():
    return [dict(sample=i,epoch=1,us=500000*i,center=(0,50,15*i)) for i in range(21)]


class WorldTests(unittest.TestCase):
    def test_replay_follows_recording_without_extrapolating(self):
        drive = [dict(sample=i,epoch=1,us=i*510000,center=[0,50,26*i]) for i in range(50)]
        trial = list(replay.aims(drive))
        self.assertTrue(any(a['distance_m']>1100 and a['fraction'] for a in trial))
        for aim in trial:
            self.assertEqual(aim['center'][0],8*aim['side'])
            self.assertAlmostEqual(aim['center'][2],aim['distance_m'])
            self.assertLessEqual(aim['distance_m'],26*49-45)
        for bad in (dict(epoch=2),dict(center=[0,50,3000]),dict(sample=15),dict(us=1)):
            broken = drive.copy()
            broken[40] = dict(broken[40],**bad)
            with self.assertRaisesRegex(ValueError,'discontinuous'):
                list(replay.aims(broken))

    def test_marker_winding_and_shared_rows(self):
        for name in ('hollow','diamonds'):
            nv,nt,geometry = world.SHAPES[name]
            xyz,faces = geometry((0,0,0),(1,0))
            self.assertEqual((len(set(xyz)),len(faces)),(nv,nt))
            for i in range(0,nt,2):
                self.assertEqual(faces[i],faces[i+1][::-1])
                a,b,c = (xyz[j] for j in faces[i])
                self.assertGreater(abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])),.01)
            row = dict(target='a',position_buffer='v',index_buffer='i',vertex_first=0,vertex_last=12,
                       triangles=nt,index_first=0)
            for start,first in ((7,100),(8,3*nt-1)):
                peer = dict(row,target='b',vertex_first=start,index_first=first,index_count=3)
                with self.assertRaisesRegex(ValueError,'shared'):
                    world.exclusive(row,[peer],range(nv),range(nt),name)

    def test_identify_old_patch_rejections(self):
        aim = dict(center=(8,5,0),across=(1,0),side=1,distance_m=90)
        points = {i:(8.,5.,0.) for i in range(21)}
        faces = [(i%21,(i+1)%21,(i+2)%21) for i in range(40)]
        log = {}
        self.assertIsNone(world.patch(points,faces[:8],aim,log))
        self.assertIn('40',log['reason'])
        self.assertIsNone(world.patch(points,faces,aim,log))
        self.assertIn('height',log['reason'])
        points.update({i:(8.,6.,0.) for i in range(0,21,2)})
        self.assertIsNone(world.patch(points,faces+faces,aim,log))
        self.assertIn('free rows',log['reason'])

    def test_untrusted_zip_rejected_before_using_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'evidence.zip'
            p.write_bytes(b'wrong experiment')
            with self.assertRaisesRegex(ValueError,'original'):
                offline.recorded(p)

    def test_marker_capture_reserves_budget_for_late_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runtime = root/'runtime'
            runtime.mkdir()
            def poses():
                for i in range(141):
                    trigger = root/'frames/next'
                    if trigger.exists():
                        trigger.unlink()
                    yield (f'TrackProbe: sample={i} epoch=1 us={i*500000} state=A vehicle=B '
                           f'pose_valid=1 center=0,50,{10*i} heading_rad=0\n').encode()
            with patch.object(subprocess,'Popen') as child:
                from itertools import chain
                child.return_value.__enter__.return_value.stdout = chain([b'Benchmark: racing at 2 s\n'],poses())
                runner.capture([],cwd=runtime,env={},stdout=io.BytesIO(),stderr=None,
                               aim=dict(center=(8,53,1100),distance_m=1100))
            requests = json.loads((root/'requests.json').read_text())
            self.assertTrue(4<=len(requests)<=18)
            self.assertGreater(requests[0]['distance_m'],950)
            self.assertGreater(requests[-1]['distance_m'],1120)

    def test_windows_input_keys(self):
        base = PureWindowsPath(r'H:\DC-Track-Test\work\visual-recovery')
        paths = [world.PACK,'global.rpk','worlds/canada_common.rpk']
        with patch.object(runner,'digest',return_value='hash'):
            result = runner.input_hashes(base,[base/p for p in paths])
        self.assertEqual(list(result),paths)
        self.assertEqual(result[world.PACK],'hash')

    def test_stale_pair_runtime_and_changed_binary_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp)/runner.vehicle.EXE
            exe.write_bytes(b'TrackProbe: enabled BB_TRACK_PROBE BB_FRAME_DUMP_TRIGGER')
            with self.assertRaisesRegex(ValueError,'rebuild'):
                runner.verify_runtime(exe,runner.digest(exe))
            exe.write_bytes(EXE)
            with self.assertRaisesRegex(ValueError,'hash mismatch'):
                runner.verify_runtime(exe,'00'*32)

    def test_callback_diagnostics_and_race_deltas(self):
        old = "Runtime: FFB physics: reading the car's simulation\nBenchmark: racing at 14.5 s\n"
        self.assertIn('source unconfirmed',runner.telemetry(old,0)['reason'])
        self.assertIn('installation',runner.telemetry(runner.PLAYER_SOURCE+old,0)['reason'])
        start = PLAYER+old+'TrackProbePath: phase=racing player_calls=10 player_zero=5 ready=2 no_slot=3\n'
        def check(calls,zero,ready,extra=''):
            return runner.telemetry(start+f'TrackProbePath: phase=done player_calls={calls} '
                                    f'player_zero={zero} ready={ready} no_slot=3 no_interface=2\n'+extra,0)
        self.assertIn('no player callback',check(10,5,2)['reason'])
        self.assertIn('player zero',check(12,5,2)['reason'])
        self.assertEqual(check(12,7,2)['reason'],'player lookup stopped at no_interface')
        self.assertIn('invalid wheel',check(12,7,4,'TrackProbe: sample=3 pose_valid=0')['reason'])
        self.assertIn('budget',check(12,7,4,'TrackProbe: sample_limit=600')['reason'])

    def test_failed_control_preserves_reason_in_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'control'
            folder.mkdir()
            (folder/'stdout.log').write_text(PLAYER+'Benchmark: racing at 1 s\n')
            (folder/'requests.json').write_text('[]')
            with self.assertRaisesRegex(ValueError,'incomplete callback'):
                runner.evidence(folder)
            runner.bundle(folder.parent)
            with zipfile.ZipFile(folder.parent/'evidence.zip') as archive:
                self.assertEqual(json.loads(archive.read('control/telemetry.json'))['valid_racing_poses'],0)
                self.assertIn(runner.PLAYER_SOURCE.encode(),archive.read('control/diagnostic-lines.txt'))

    def test_ffb_coverage_independent_of_valid_player_poses(self):
        for end,expected in [((1,1,0),'no FFB callback'), ((2,1,0),'no matching FFB caller'),
                             ((2,2,0),'without active input'), ((2,2,1),'with active input')]:
            log = PLAYER+'TrackProbePath: phase=racing ffb_calls=1 ffb_caller=1 ffb_active=0\n'
            log += 'TrackProbePath: phase=done ffb_calls=%d ffb_caller=%d ffb_active=%d\n' % end
            result = runner.telemetry(log,42)
            self.assertIn(expected,result['ffb_coverage'])
            self.assertEqual(result['reason'],'valid racing poses')

    def test_geometry_and_passage(self):
        aim = list(world.approaches(route()))[0]
        self.assertEqual(aim['center'],(-8,53.5,75))
        points,faces = world.star(aim['center'],aim['across'])
        self.assertEqual((len(points),len(faces)),(20,40))
        self.assertEqual(set(i for f in faces for i in f),set(range(20)))
        for i in range(0,40,2):
            self.assertEqual(faces[i],faces[i+1][::-1])
            a,b,c = [points[j] for j in faces[i]]
            self.assertGreater(abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])),.01)
        self.assertTrue(runner.passage(route(),aim)['passed_planned_coordinate'])
        self.assertFalse(runner.passage(route()[:5],aim)['passed_planned_coordinate'])
        self.assertFalse(runner.passage(route()[::-1],aim)['passed_planned_coordinate'])
        reset = route()
        reset[5]['epoch'] = 2
        self.assertFalse(runner.passage(reset,aim)['passed_planned_coordinate'])

    def test_resets_and_bad_observations(self):
        for change in (dict(epoch=2),dict(us=20000000),dict(center=(0,0,9000))):
            samples = route()
            samples[4].update(change)
            with self.assertRaisesRegex(ValueError,'discontinuous'):
                list(world.approaches(samples))
        with self.assertRaisesRegex(ValueError,'travel'):
            list(world.approaches(route()[:7]))
        for row in ['unrelated', 'TrackProbe: sample=1 epoch=1 us=25 state=A pose_valid=0 center=0,0,0 heading_rad=0']:
            self.assertIsNone(runner.pose(row))

    def test_shared_ranges_and_unrelated_peers(self):
        row = dict(target='a', position_buffer='v',index_buffer='i',vertex_first=30,
                   vertex_last=60,index_first=120,triangles=40)
        peer = dict(row,target='b',relocation_buffers=['v'],vertex_first=0,vertex_last=29,
                    index_first=0,index_count=120)
        world.exclusive(row,[row,peer],range(30,50),range(40))
        for change in [dict(vertex_last=30),dict(index_count=123),dict(position_buffer='other')]:
            with self.assertRaisesRegex(ValueError,'shared'):
                world.exclusive(row,[dict(peer,**change)],range(30,50),range(40))

    def test_no_world_alignment_no_replacement(self):
        points,faces = world.star((0,0,0),(1,0))
        aim = dict(center=(50,20,0),across=(1.,0.),side=1)
        self.assertIsNone(world.patch(dict(enumerate(points)),faces,aim))
        # Each proposed row appears in at least one retained triangle.
        self.assertIsNone(world.patch(dict(enumerate(points)),faces*2,dict(aim,center=(0,0,0))))

    def test_capture_trigger_contact_summary_and_pixels(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runtime = root/'runtime'
            runtime.mkdir()
            child = """
import os,time,pathlib
assert os.environ['BB_TRACK_PROBE']=='1' and 'BB_RPK_TRACE_FILE' not in os.environ
assert os.environ['BB_TRACK_PROBE_SOURCE']=='player'
print('TrackProbePath: source=player schema=1')
print("Runtime: telemetry: reading the player's car every frame")
trigger = pathlib.Path(os.environ['BB_FRAME_DUMP_TRIGGER'])
print('Benchmark: racing at 5.1 s',flush=True)
for i in range(22):
    print(f'TrackProbe: sample={i} epoch=1 us={i*500000} state=A vehicle=B pose_valid=1 center=0,50,{i*13} heading_rad=0',flush=True)
    print(f'TrackProbe: sample={i} wheel=0 position=1,50,{i*13} load_N=3421.0',flush=True)
    print(f'TrackProbe: sample={i} wheel=0 surface_slot=0 ptr=X weight_valid=1 weight=1 valid=1 kind=7 grip_28=1.1 grip_30=1.2',flush=True)
    if i >= 18: continue
    for _ in range(200):
        if trigger.exists(): break
        time.sleep(.005)
    trigger.unlink()
    (trigger.parent/f'output_{i:03}_2x1.raw').write_bytes(bytes([1,2,3,99,4,5,6,99]))
"""
            with (root/'stdout.log').open('wb') as out:
                proc = runner.capture([sys.executable,'-c',child],cwd=runtime,
                                      env=dict(os.environ,BB_RPK_TRACE_FILE='stale'),stdout=out,stderr=None)
            self.assertEqual(proc.returncode,0)
            self.assertEqual(len(runner.evidence(root)),22)
            report = json.loads((root/'approach.json').read_text())
            self.assertEqual(len(report['requests']),18)
            self.assertEqual(report['weighted_contacts'][0]['kind'],7)
            self.assertEqual(report['wheels'][0]['load_N'],3421.)
            png = (root/'frames'/report['requests'][0]['image']).read_bytes()
            self.assertEqual(zlib.decompress(png.split(b'IDAT')[1][:-16]),bytes(range(7)))
            raw = root/'output_000_3x1.raw'
            raw.write_bytes(b'123')
            with self.assertRaisesRegex(ValueError,'frame size'):
                runner.png(raw)


@unittest.skipUnless(os.environ.get('DCMOD') and os.environ.get('TRACK_FIXTURE'),'requires dcmod fixture')
class PackTests(unittest.TestCase):
    def cli(self,*args):
        return subprocess.check_output([os.environ['DCMOD'],*map(str,args)],text=True)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        src = self.root/'src'
        self.cli('rpk','extract',os.environ['TRACK_FIXTURE'],'-o',src)
        doc = json.loads((src/'pack.json').read_text())
        fmt,pos,attr,ib,mesh = doc['resources']
        fid = '00021bb5417fb6e5'
        pos['deps']=[fid]
        doc['resources'].append(dict(fmt,id=fid,order=5,file='xyz.res'))
        (src/'xyz.res').write_bytes(b'EVOSLITL'+struct.pack('<QI',int(fid,16),1)+
                                    bytes([2,1,9,0,0,0,2,15,0,0,0]))
        # Omit the redundant normal in the auxiliary stream.
        path = src/fmt['file']
        path.write_bytes(path.read_bytes()[:20]+bytes([2,5,8,0,0,0,5,15,1,0,0]))
        mesh['names']=['PoleShape']
        data = bytearray((src/mesh['file']).read_bytes()[:20])
        draws = bytearray()
        for lo,hi,start,count in [(0,2,0,3),(3,27,3,123)]:
            data += struct.pack('<QQQ',*(int(v,16) for v in mesh['deps']))
            data += struct.pack('<BB4I',2,3,lo,hi,start,count)
            draws += struct.pack('<5I',3,lo,0,start,count)
        (src/mesh['file']).write_bytes(data+draws)
        xyz = [(20,50,0)]*3 + [(7+i%3,52+i%4,134+i%2) for i in range(22)] + [(40,50,10)]*3
        idx = [0,1,2]+[3+i%22 for i in range(120)]+[25,26,27]
        for row,stride,payload in [
                (pos,16,b''.join(struct.pack('<3fI',*p,0x12345678) for p in xyz)),
                (attr,12,bytes(12*28)), (ib,2,struct.pack('<126H',*idx))]:
            path = src/row['file']
            path.write_bytes(path.read_bytes()[:22]+struct.pack('<HI',stride,len(payload)//stride)+payload)
        (src/'pack.json').write_text(json.dumps(doc))
        self.stock = self.root/'stock.rpk'
        self.cli('rpk','build',src,'-o',self.stock)
        self.rows = json.loads(self.cli('mesh','scan',self.stock))['slots']
        self.assertEqual(len(self.rows),2)
        self.assertIsNone(world.eligible(self.rows[1]),self.rows[1]['blockers'])

    def test_real_dcmod_geometry_only_roundtrip(self):
        row,aim,vertices,faces = world.choose(self.stock,self.rows,route(),self.root/'selection.json')
        original = self.stock.read_bytes()
        marker = self.root/'marker.rpk'
        with self.assertRaisesRegex(ValueError,'missing sharing peers'):
            world.stage(self.stock,marker,row,aim,vertices,faces,[])
        expected = world.stage(self.stock,marker,row,aim,vertices,faces,self.rows)
        self.assertIn('1 packs checked, 0 failed',self.cli('rpk','verify',marker))
        fresh = json.loads(self.cli('mesh','scan',marker))['slots'][1]
        self.assertEqual(world.decode(marker,fresh),expected)
        self.assertEqual(original,self.stock.read_bytes())
        restored = bytearray(marker.read_bytes())
        _,vb,ib = row['source_file_spans']
        self.assertNotEqual(restored,original)
        for v in vertices:
            start = vb['offset']+28+16*v
            restored[start:start+12] = original[start:start+12]
        for j in faces:
            start = ib['offset']+28+2*(3+3*j)
            restored[start:start+6] = original[start:start+6]
        self.assertEqual(restored,original)
        with self.assertRaisesRegex(ValueError,'already exists'):
            world.stage(self.stock,marker,row,aim,vertices,faces,self.rows)

    def test_offline_replay_small_whole_draw_then_marker_only(self):
        # A separate, compact draw sharing storage with the first triangle.
        src = self.root/'src'
        fmt,pos,attr,ib,mesh,_ = json.loads((src/'pack.json').read_text())['resources']
        path = src/mesh['file']
        data = path.read_bytes().replace(struct.pack('<BB4I',2,3,3,27,3,123),
                                         struct.pack('<BB4I',2,3,3,10,3,24))
        path.write_bytes(data.replace(struct.pack('<5I',3,3,0,3,123),struct.pack('<5I',3,3,0,3,24)))
        path = src/ib['file']
        path.write_bytes(path.read_bytes()[:34]+struct.pack('<24H',*[3+i%8 for i in range(24)])+
                         path.read_bytes()[82:])
        work = self.root/'work'
        base = work/'visual-recovery'
        (base/'worlds').mkdir(parents=True)
        self.cli('rpk','build',src,'-o',base/world.PACK)
        for name in ('global.rpk','worlds/canada_common.rpk'):
            (base/name).write_bytes(b'provider')
        files = runner.input_hashes(base,[base/k for k in (world.PACK,'global.rpk','worlds/canada_common.rpk')])
        tool = self.root/'out/dcmod.exe'
        tool.parent.mkdir()
        tool.write_bytes(b'cli')
        (self.root/'graphics').mkdir()
        (self.root/'graphics/stamp.txt').write_bytes(b'full')
        (self.root/'graphics/global.rpk').write_bytes(b'full')
        exe = self.root/'player.exe'
        exe.write_bytes(EXE)
        run = dict(inputs=files,commit='control',graphics=runner.digest(self.root/'graphics/global.rpk'),
                   tool=runner.digest(tool),race=runner.vehicle.RACE,track_probe_source='player',exe=runner.digest(exe))
        drive = route()
        data = dict(samples=drive,requests=[dict(distance_m=270)],weighted_contacts=[],
                    wheels=[dict(sample=s['sample'],position=s['center'],wheel=i) for s in drive for i in range(4)])
        archive = self.root/'evidence.zip'
        with zipfile.ZipFile(archive,'x') as z:
            z.writestr('run.json',json.dumps(run))
            z.writestr('control/approach.json',json.dumps(data))
            z.writestr('selection.json','{"tested":[]}')
            z.writestr('graphics/stamp.txt','full')
        def cli(_,env,*args):
            # The synthetic pack has embedded descriptors.
            args = list(args)
            if '--dependency' in args:
                del args[3:7]
            return self.cli(*args)
        with patch.object(offline,'CONTROL_SHA',runner.digest(archive)), patch.object(offline,'dc',cli), \
             patch.object(runner,'SLOT_COUNT',2),patch.object(runner.vehicle,'CLANG64',tool.parent), \
             patch.object(runner.vehicle,'launch') as launch,patch.object(runner.vehicle,'read_inputs'), \
             patch.object(runner.vehicle,'tree_hashes'),patch.object(runner,'evidence',return_value=drive):
            root = work/'offline'
            root.mkdir()
            offline.replay(root,self.root,archive)
            launch.assert_not_called()
            plan = json.loads((root/'preparation.json').read_text())
            self.assertEqual(plan['aim']['shape'],'diamonds')
            self.assertTrue(plan['aim']['whole_draw'] and plan['readback_verified'])
            self.assertEqual(runner.digest(base/world.PACK),files[world.PACK])
            marker = work/'marker-only'
            marker.mkdir()
            offline.replay(marker,self.root,archive,exe)
            self.assertEqual(launch.call_count,1)
            self.assertEqual(launch.call_args.args[0],marker/'marker')
            (base/'global.rpk').write_bytes(b'drift')
            with self.assertRaisesRegex(ValueError,'hash mismatch'):
                offline.replay(root,self.root,archive,exe)
            self.assertEqual(launch.call_count,1)

    def test_wire_stock_storage_patch_guard_and_readback(self):
        from test_world_wire import tube, route as wire_route
        import world_wire as wire
        from functools import partial

        src = self.root/'src'
        doc = json.loads((src/'pack.json').read_text())
        fmt,pos,attr,ib,mesh,_ = doc['resources']
        points,faces = tube()
        for v,(x,y,z) in points.items():
            t = ((v-3)//4)/4
            points[v] = (x,y-.02*t,z-.02*t)
        path = src/pos['file']
        data = bytearray(path.read_bytes())
        for v,p in points.items():
            struct.pack_into('<3f',data,28+16*v,*p)
        path.write_bytes(data)
        path = src/mesh['file']
        data = path.read_bytes().replace(struct.pack('<BB4I',2,3,3,27,3,123),
                                         struct.pack('<BB4I',2,3,3,22,3,72))
        path.write_bytes(data.replace(struct.pack('<5I',3,3,0,3,123),struct.pack('<5I',3,3,0,3,72)))
        path = src/ib['file']
        path.write_bytes(path.read_bytes()[:34]+b''.join(world.TRI.pack(*f) for f in faces)+path.read_bytes()[178:])
        doc['resources'].append(dict(mesh,id=wire.SCENE,order=6,file='scene.res',deps=[mesh['id']]))
        (src/'scene.res').write_bytes(b'EVOSLITL'+struct.pack('<QI',int(wire.SCENE,16),1))
        (src/'pack.json').write_text(json.dumps(doc))
        stock = self.root/world.PACK
        stock.parent.mkdir()
        self.cli('rpk','build',src,'-o',stock)
        scan,verify = runner.pack_tools(self.cli,[])
        rows = scan(stock)['slots']
        row = rows[1]
        marker = self.root/'marker.rpk'
        original = stock.read_bytes()
        patch_id = pos['id']
        def cli(*args):
            if args[:2]==('track','files'):
                return '  worlds/canada_road_circuit_02_n_patch.rpk'
            if args[:2]==('rpk','list'):
                return 'vertex_buffer  '+patch_id+'  123 test'
            return self.cli(*args[:4])
        choose = partial(wire.choose,cmd=cli,inputs=[None]*5)
        files = {world.PACK:runner.digest(stock)}
        with patch.object(wire,'TARGET',row['target']),patch.object(wire,'POSITION',pos['id']), \
             patch.object(wire,'SIBLINGS',()),patch.object(wire,'PREVIOUS',rows[0]['target']), \
             patch.object(runner,'SLOT_COUNT',2):
            with self.assertRaisesRegex(ValueError,'competing'):
                choose(stock,rows,wire_route(),self.root/'selection.json')
            self.assertFalse(marker.exists())
            patch_id = '0008000000000099'
            with self.assertRaisesRegex(ValueError,'shared wire'):
                wire.validate(row,[dict(rows[0],vertex_last=3),row],points)
            _,aim,_ = runner.prepare(self.root,stock,marker,wire_route(),files,self.root,
                                     scan,verify,choose,stage=wire.stage)
        fresh = scan(marker)['slots'][1]
        self.assertEqual(aim['signature'],fresh['draw_probe_signature'])
        self.assertEqual(world.decode(marker,fresh)[1],faces)
        self.assertEqual(stock.read_bytes(),original)
        restored = bytearray(marker.read_bytes())
        for v in points:
            at = row['source_file_spans'][1]['offset']+28+16*v
            restored[at:at+12] = original[at:at+12]
        self.assertEqual(restored,original)

    def test_guard_failures(self):
        row = self.rows[1]
        for override in [dict(target='id_1_polyRoadShape742'),dict(skinned=True),
                         dict(draw_table_found=False),dict(blockers=['unknown']),dict(position_half_float=True)]:
            self.assertIsNotNone(world.eligible(dict(row,**override)))
        with self.assertRaisesRegex(ValueError,'draw range'):
            world.decode(self.stock,dict(row,mesh_record_offsets=[1]))
        with self.assertRaisesRegex(ValueError,'no exclusive'):
            world.choose(self.stock,self.rows,[dict(s,center=(100,50,s['center'][2])) for s in route()],
                         self.root/'selection.json')

    def test_comparison_with_simulated_drives_and_private_evidence(self):
        vehicle = runner.vehicle
        work = self.root/'work'
        experiment = work/'experiment'
        experiment.mkdir(parents=True)
        save = work/vehicle.SAVE/'user'
        save.mkdir(parents=True)
        (save/'profile.sav').write_bytes(b'original')
        base = work/'visual-recovery'
        (base/'worlds').mkdir(parents=True)
        for name in (world.PACK,'global.rpk','worlds/canada_common.rpk'):
            (base/name).write_bytes(self.stock.read_bytes())
        out = self.root/'out'
        out.mkdir()
        build = self.root/'build'
        (build/'out').mkdir(parents=True)
        exe = build/'out'/vehicle.EXE
        exe.write_bytes(EXE)
        (out/'dcmod.exe').write_bytes(b'cli')
        launches = []

        def detail(repo,root,inputs,env,dll_dir,scenery):
            self.assertTrue(scenery)
            folder = root/'graphics'
            folder.mkdir()
            (folder/'global.rpk').write_bytes(b'graphics')
            return folder,runner.digest(folder/'global.rpk')

        def drive(command,cwd,env,stdout,stderr):
            folder = cwd.parent
            launches.append(folder.name)
            self.assertEqual(env['BB_DMEM_MB'],'8056')
            self.assertEqual((folder/'user/profile.sav').read_bytes(),b'original')
            (folder/'user/profile.sav').write_bytes(b'changed clone')
            for name in (world.PACK,'global.rpk'):
                stdout.write(f'Runtime: replaced by mods folder: /app0/{name}\n'.encode())
            stdout.write(PLAYER.encode()+b'Benchmark: racing at 4 s\n')
            (folder/'frames').mkdir()
            requests = []
            for i in range(18):
                stdout.write(f'TrackProbe: sample={i} epoch=1 us={500000*i} state=X vehicle=Y pose_valid=1 center=0,50,{15*i} heading_rad=0\n'.encode())
                (folder/'frames'/f'output_{i:03}_1x1.raw').write_bytes(bytes(4))
                requests.append(dict(sample=i))
            world.write_json(folder/'requests.json',requests)
            stdout.write(b'Benchmark: result mode=TimeTrial track=canada_road_circuit_02_n car=fe_458 tod=12\n'
                         b'Benchmark: ran car_detail=1 scenery_detail=2 dynres=1\nBenchmark: done, exiting\n')
            return SimpleNamespace(returncode=0)

        def cli(tool,env,*args):
            return self.cli(*args)

        real_popen = subprocess.Popen
        archive = MagicMock()
        def popen(args,*rest,**kwargs):
            if args[1:3] == ['archive','cat']:
                return archive
            if args == ['git','rev-parse','HEAD']:
                args = [sys.executable,'-c','print("synthetic")']
            return real_popen(args,*rest,**kwargs)

        with patch.object(vehicle,'CLANG64',out), \
             patch.object(vehicle,'read_inputs',return_value=[base]*5), patch.object(vehicle,'full_detail',detail), \
             patch.object(runner,'capture',drive), patch.object(runner,'SLOT_COUNT',2), \
             patch.object(runner,'dc',cli), \
             patch.object(subprocess,'Popen',popen):
            archive.__enter__.return_value = SimpleNamespace(stdout=io.BytesIO(self.stock.read_bytes()),returncode=0)
            runner.compare(build,experiment,self.root,runner.digest(exe))
        self.assertEqual(launches,['control','marker'])
        self.assertEqual((save/'profile.sav').read_bytes(),b'original')
        runner.bundle(experiment)
        with zipfile.ZipFile(experiment/'evidence.zip') as z:
            self.assertEqual(sum(n.endswith('.png') for n in z.namelist()),8)
            self.assertTrue(all(n.endswith(('.txt','.json','.png')) for n in z.namelist()))
            self.assertTrue(json.loads(z.read('passage.json'))['passed_planned_coordinate'])
            self.assertFalse(json.loads(z.read('preparation.json'))['visual_confirmation'])
