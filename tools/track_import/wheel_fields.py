# SPDX-License-Identifier: GPL-2.0-or-later
"""Local static candidates for writers of the surface slots consumed by tyre update."""
from collections import defaultdict, deque
import re

import inspect_native_caller as native

TYRE = native.BASE+0x7c5a40
FIELDS = (0x2e0,0x2e8,0x2f0,0x2f8,0x2fc,0x300)
# The same 0x5d0 spacing used in dc_track_probe_capture. Compilers may
# unroll an assignment using the simulation base rather than a wheel base.
DISPLACEMENTS = {field+0x5d0*i:(i,field) for i in range(4) for field in FIELDS}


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
        if not any(n.to_bytes(4,'little') in window for n in DISPLACEMENTS):
            continue
        fields = defaultdict(list)
        calls = []
        recent = deque(maxlen=6)
        context = {}
        for ins in decoder.disasm(window,start+offset):
            if ins.mnemonic in ('ud2','int3','ret','retf','hlt'):
                break
            if ins.group(cs.CS_GRP_CALL):
                calls.append(dict(site=hex(ins.address),target=ins.op_str))
            for index,op in enumerate(ins.operands):
                if op.type!=cs.x86.X86_OP_MEM or op.mem.disp not in DISPLACEMENTS:
                    continue
                base = ins.reg_name(op.mem.base)
                if base in ('rsp','rbp','rip',None):
                    continue
                access = ('address' if ins.mnemonic=='lea' else
                          'write' if op.access & cs.CS_AC_WRITE else
                          'read' if op.access & cs.CS_AC_READ else 'unknown')
                # Capstone 5.0.6 labels the memory destination of 0F 11
                # MOVUPS as read. Intel operand order is explicit here.
                if ins.mnemonic.lstrip('v') in ('movups','movupd','movaps','movapd','movdqu','movdqa'):
                    access = 'write' if index==0 else 'read'
                wheel,field = DISPLACEMENTS[op.mem.disp]
                key = base,wheel
                if access=='write' and key not in context:
                    context[key] = list(recent)
                zero = (access=='write' and ins.mnemonic=='mov' and len(ins.operands)==2
                        and ins.operands[1].type==cs.x86.X86_OP_IMM and ins.operands[1].imm==0)
                fields[key].append(dict(site=hex(ins.address),offset=hex(field),displacement=hex(op.mem.disp),
                    size=op.size,access=access,immediate_zero=zero,index=ins.reg_name(op.mem.index),
                    scale=op.mem.scale,instruction=ins.mnemonic+' '+ins.op_str))
            recent.append(dict(site=hex(ins.address),instruction=ins.mnemonic+' '+ins.op_str))
        for (base,wheel),uses in fields.items():
            ptr = [u for u in uses if int(u['offset'],16)<0x2f8]
            wt = [u for u in uses if int(u['offset'],16)>=0x2f8
                  or (u['access']!='address' and int(u['offset'],16)+u['size']>=0x2fc)]
            stores = [u for u in uses if u['access']=='write']
            # Whole-vector stores can cover both ranges in one instruction.
            # Neither these nor explicit clears identify a contact producer.
            other_stores = [u for u in stores if not u['immediate_zero']]
            scalar_pair = (any(u in ptr and u['size']==8 for u in other_stores) and
                           any(u in wt and u['size']==4 for u in other_stores))
            # Retain indexed scalar loops even if they populate only one
            # array. Keep them distinct from candidates storing both.
            indexed = any(u['index'] and u['size']==u['scale']==(8 if u in ptr else 4)
                          for u in other_stores)
            if not (ptr and wt) and not indexed and start+offset!=TYRE:
                continue
            first = int((stores or uses)[0]['site'],16)
            results.append(dict(entry_candidate=hex(start+offset),base=base,
                        stride_multiple=wheel,indexed_scalar_store=indexed,
                        only_immediate_clears=bool(stores and not other_stores),
                        possible_scalar_pair=scalar_pair,
                        both_stored=any(u in stores for u in ptr) and any(u in stores for u in wt),
                        before_first_store=context.get((base,wheel),[]),
                        preceding_calls=[c for c in calls if int(c['site'],16)<first][-4:],
                        nearby_calls=[c for c in calls if first<=int(c['site'],16)<first+256][:4],
                        field_accesses=uses[:32],access_count=len(uses)))
    return results


def guarded_runs(linked,begin,end,skipped):
    """Recover clean fragments of intersecting windows without decoding across gaps."""
    run = bytearray()
    pos = begin
    while pos<end:
        n = min(1024-(pos-begin)%1024,end-pos)
        while True:
            try:
                block = linked.code(pos,n)
            except ValueError:
                if n>16:
                    n //= 2
                    continue
                if run:
                    yield pos-len(run),bytes(run)
                    run.clear()
                skipped.append((pos,n))
            else:
                run.extend(block)
            pos += n
            break
    if run:
        yield end-len(run),bytes(run)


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
        for start,code in guarded_runs(linked,begin,TYRE+65536,skipped):
            findings.extend(sites(code,start,decoder))
    affected = sorted({hex(begin+((at-begin)//1024)*1024) for at,_ in skipped})
    findings.sort(key=lambda f:(not f['possible_scalar_pair'],not f['indexed_scalar_store'],
                                int(f['entry_candidate'],16)!=TYRE,not f['both_stored'],
                                abs(int(f['entry_candidate'],16)-TYRE)))
    return dict(tyre_entry=hex(TYRE),affected_1k_windows=affected,total_groups=len(findings),
                guarded_bytes_skipped=sum(n for _,n in skipped),
                tyre_entry_readable=not any(p<=TYRE<p+n for p,n in skipped),
                tyre_entry_groups=sum(int(f['entry_candidate'],16)==TYRE for f in findings),
                candidates=findings[:16],execution_verified=False,
                scope='Linear frame candidates only. Same register spelling need not mean same object.')
