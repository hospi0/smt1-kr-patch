# -*- coding: utf-8 -*-
"""MIPS 역어셈블(capstone) — 실행 파일/RAM 덤프.  python tools/mdis.py <exe|ram:이름> 주소 개수"""
import capstone, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CS = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS32 + capstone.CS_MODE_LITTLE_ENDIAN)


def mem(src):
    if src == 'exe': return open(os.path.join(ROOT, 'work', 'SLPS_031.70'), 'rb').read()[0x800:], 0x80010000
    return open(os.path.join(ROOT, 'work', 'mem', src.split(':')[1], 'ram.bin'), 'rb').read(), 0x80000000


def dis(src, a, n):
    b, base = mem(src)
    return ['%08X  %s %s' % (i.address, i.mnemonic, i.op_str) for i in CS.disasm(b[a - base:a - base + 4 * n], a)]


if __name__ == '__main__':
    print('\n'.join(dis(sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3]))))
