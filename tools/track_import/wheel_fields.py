# SPDX-License-Identifier: GPL-2.0-or-later
"""Local static candidates for writers of the surface slots consumed by tyre update."""
from collections import defaultdict
import re

import inspect_native_caller as native

TYRE = native.BASE+0x7c5a40
FIELDS = (0x2e0,0x2e8,0x2f0,0x2f8,0x2fc,0x300)


def sites(code,start,decoder):
    """Linear decode from frame candidates. Do not infer register identity across instructions."""
    import capstone as cs
    entries = {m.start() for m in re.finditer(b'\x55\x48\x89\xe5',code)}
    if start<=TYRE<start+len(code):
        entries.add(TYRE-start)
    boundaries = sorted(entries)+[len(code)]
    results = []
    for offset,end in zip(boundaries,boundaries[1:]):
        window = code[offset:min(end,offset+12288)]
        if not any(n.to_bytes(4,'little') in window for n in FIELDS):
            continue
        fields = defaultdict(list)
        calls = []
        for ins in decoder.disasm(window,start+offset):
            if ins.mnemonic in ('ud2','int3','ret','retf','hlt'):
                break
            if ins.group(cs.CS_GRP_CALL):
                calls.append(dict(site=hex(ins.address),target=ins.op_str))
            for op in ins.operands:
                if op.type!=cs.x86.X86_OP_MEM or op.mem.disp not in FIELDS:
                    continue
                base = ins.reg_name(op.mem.base)
                if base in ('rsp','rbp','rip',None):
                    continue
                access = ('address' if ins.mnemonic=='lea' else
                          'write' if op.access & cs.CS_AC_WRITE else
                          'read' if op.access & cs.CS_AC_READ else 'unknown')
                fields[base].append(dict(site=hex(ins.address),offset=hex(op.mem.disp),
                    size=op.size,access=access,instruction=ins.mnemonic+' '+ins.op_str))
        for base,uses in fields.items():
            ptr = [u for u in uses if int(u['offset'],16)<0x2f8]
            wt = [u for u in uses if int(u['offset'],16)>=0x2f8]
            if not (ptr and wt) and start+offset!=TYRE:
                continue
            stores = [u for u in uses if u['access']=='write']
            first = int((stores or uses)[0]['site'],16)
            results.append(dict(entry_candidate=hex(start+offset),base=base,
                        both_stored=any(u in stores for u in ptr) and any(u in stores for u in wt),
                        preceding_calls=[c for c in calls if int(c['site'],16)<first][-4:],
                        nearby_calls=[c for c in calls if first<=int(c['site'],16)<first+256][:4],
                        field_accesses=uses[:32],access_count=len(uses)))
    return results


def inspect(image_path,patch_path):
    decoder = native.disassembler()
    findings = []
    skipped = []
    with image_path.open('rb') as image, patch_path.open('rb') as patches:
        linked = native.Image(image)
        linked.load_patches(patches)
        # Only the 128 KiB tyre neighborhood. Never decode across an
        # unapplied patch, relocation, unmapped page or ambiguous segment.
        begin = TYRE-65536
        run = bytearray()
        for pos in range(begin,TYRE+65536,1024):
            try:
                block = linked.code(pos,1024)
            except ValueError:
                skipped.append(hex(pos))
                if run:
                    findings.extend(sites(bytes(run),pos-len(run),decoder))
                    run.clear()
            else:
                run.extend(block)
        if run:
            findings.extend(sites(bytes(run),TYRE+65536-len(run),decoder))
    findings.sort(key=lambda f:(not f['both_stored'],int(f['entry_candidate'],16)!=TYRE,
                                abs(int(f['entry_candidate'],16)-TYRE)))
    return dict(tyre_entry=hex(TYRE),skipped_1k_windows=skipped,total_groups=len(findings),
                candidates=findings[:16],execution_verified=False,
                scope='Linear frame candidates only. Same register spelling need not mean same object.')
