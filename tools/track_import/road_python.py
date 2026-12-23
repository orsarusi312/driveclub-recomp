# SPDX-License-Identifier: GPL-2.0-or-later
"""Record wheel compatibility for both the original PATH interpreter and the private decoder."""
import json
import os
import platform
import struct
import sys
import sysconfig
from pathlib import Path


def describe():
    info = dict(implementation=platform.python_implementation(),version=sys.version,
                executable=Path(sys.executable).name,bits=struct.calcsize('P')*8,
                machine=platform.machine(),platform=sysconfig.get_platform(),
                python_platform=sys.platform,msystem=os.environ.get('MSYSTEM'),
                pip_index_override=bool(os.environ.get('PIP_INDEX_URL')),
                pip_no_index=bool(os.environ.get('PIP_NO_INDEX')))
    try:
        from packaging.tags import sys_tags
        tags = [str(t) for t in sys_tags()]
        info.update(first_tags=tags[:10],tag_count=len(tags),platforms=sorted({t.split('-')[-1] for t in tags}),
                    accepts_capstone_wheel='py3-none-win_amd64' in tags)
    except Exception as exc:
        info['tags_unavailable'] = type(exc).__name__
    return info


if __name__=='__main__':
    # In isolated mode the host Python need not have pip, a venv, or packaging.
    sys.path.insert(0,sys.argv[1])
    info = describe()
    if len(sys.argv)>2:
        import capstone
        decoder = capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_64)
        decoder.detail = True
        op, = decoder.disasm(bytes.fromhex('488983e0020000'),0x1000)
        if (capstone.__version__!='5.0.6' or not info.get('accepts_capstone_wheel')
                or op.operands[0].mem.disp!=0x2e0 or not op.operands[0].access & capstone.CS_AC_WRITE):
            raise RuntimeError('decoder or wheel tag self-check failed')
        info.update(capstone=capstone.__version__,decoder_self_check=True)
    print(json.dumps(info))
