# SPDX-License-Identifier: GPL-2.0-or-later
"""Compact, pose-paired previews of the two crest runs. Originals stay in place."""
import json
import math
from pathlib import PureWindowsPath
import re
import struct
import zipfile
import zlib

from prepare_resource_trace import digest
from track_import import require

WIRE_SHA = '1aad1ba8bc994da619accfd369937a63ad9dc1e33ad8fc10a321c908d7c0e762'
DIAMOND_SHA = '0a91c5057e03ee5c1dc688430a7dd5fe025f285394383c8e252aa347a8cd632d'


def preview(data):
    # Only the runner's own, single IDAT RGB8, unfiltered PNG is supported.
    w,h = struct.unpack_from('>II',data,16)
    require(data[:16]==b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR' and data[24:29]==bytes([8,2,0,0,0])
            and 0<w<=4096 and 0<h<=2160 and data[37:41]==b'IDAT'
            and struct.unpack_from('>I',data,33)[0]==len(data)-57,'unexpected capture encoding')
    stride = 3*w+1
    dec = zlib.decompressobj()
    pixels = dec.decompress(data[41:-16],stride*h+1)
    require(dec.eof and len(pixels)==stride*h and not any(pixels[::stride]),'invalid frame rows')
    step = max(1,math.ceil(w/640),math.ceil(h/360))
    lines = bytearray()
    for y in range(0,h,step):
        row = bytearray(3*math.ceil(w/step))
        for c in range(3):
            row[c::3] = pixels[y*stride+1+c:(y+1)*stride:3*step]
        lines.append(0)
        lines.extend(row)
    def chunk(tag,body):
        return struct.pack('>I',len(body))+tag+body+struct.pack('>I',zlib.crc32(tag+body))
    header = struct.pack('>II',math.ceil(w/step),math.ceil(h/step))+data[24:29]
    return data[:8]+chunk(b'IHDR',header)+chunk(b'IDAT',zlib.compress(lines))+chunk(b'IEND',b'')


def frames(folder, data, label, output, source=None):
    indexed = {}
    if source:
        for member in source.infolist():
            name = PureWindowsPath(member.filename).name
            if name.startswith('output_') and name.endswith('.png'):
                require(name not in indexed,'duplicate frame in prior ZIP')
                indexed[name] = member
    poses = {s['sample']:s['center'] for s in data['samples']}
    result = []
    for request in data['requests'][:18]:
        name = request.get('image','')
        if not re.fullmatch(r'output_[0-9]+_[0-9]+x[0-9]+\.png',name):
            continue
        path = folder/'marker/frames'/name
        item = dict(name=name,trigger_xyz=poses[request['sample']],sample=request['sample'])
        result.append(item)
        try:
            if name in indexed:
                require(indexed[name].file_size<=32*1024**2,'oversize archive frame')
                raw = source.read(indexed[name])
            else:
                require(path.stat().st_size<=32*1024**2,'oversize capture')
                raw = path.read_bytes()
            output.writestr(label+'/'+name,preview(raw))
        except (ValueError,OSError,zlib.error,struct.error,zipfile.BadZipFile,RuntimeError) as error:
            item['unavailable'] = str(error)[:160]
    return result


def comparison(root, *, sign=False):
    before,after = ('wire','sign') if sign else ('diamond','wire')
    baseline = WIRE_SHA if sign else DIAMOND_SHA
    path = root/'comparison.zip'
    with zipfile.ZipFile(path,'x') as out:
        current = []
        approach = root/'marker/approach.json'
        if approach.is_file():
            current = frames(root,json.loads(approach.read_text()),'wire',out)
        old = []
        for folder in root.parent.glob('world-replay-*'):
            archive = folder/'evidence.zip'
            if folder==root or not archive.is_file() or digest(archive)!=baseline:
                continue
            with zipfile.ZipFile(archive) as prior:
                data = json.loads(prior.read('marker/approach.json'))
                checks = {n.split('/')[-1]:prior.read(n) for n in prior.namelist() if n.endswith('.png')}
            # Never extract ZIP paths. Associate a separate capture ZIP only if
            # the four full-size frames in the pinned evidence match verbatim.
            for parent in (folder,root.parent,root.parent.parent):
                captures = parent/'world-frames.zip'
                if not captures.is_file() or not checks:
                    continue
                try:
                    with zipfile.ZipFile(captures) as source:
                        members = {PureWindowsPath(m.filename).name:m
                                   for m in source.infolist()}
                        if all(n in members and members[n].file_size==len(b) and source.read(members[n])==b
                               for n,b in checks.items()):
                            old = frames(folder,data,before,out,source)
                            break
                except (OSError,ValueError,zipfile.BadZipFile,RuntimeError,zlib.error):
                    continue
            if not old:
                old = frames(folder,data,before,out)
            break
        for f in current:
            if old:
                distance,name = min((math.dist(f['trigger_xyz'],p['trigger_xyz']),p['name']) for p in old)
                f['nearest_'+before+'_trigger'] = name
                f['trigger_separation_m'] = distance
        out.writestr('comparison.json',json.dumps(dict({after:current,before:old},
                     poses_are_trigger_estimates=True,visual_confirmation=False),indent=2))
    print(f'Frame previews: {path}',flush=True)
