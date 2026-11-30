# -*- coding: utf-8 -*-
r"""이름 입력 자모 조합 흉내(2026-11-30): 이름 입력 스테이트 RAM + 새 DATA 6·24 를 올리고 글자 넣기 함수 0x80118464 를 칸마다 호출(로드 지연 흉내 포함)
  python tools/emu_namein.py <ram.bin> "ㅎㅗㅋㅡ" ...   → 이름 버퍼를 글자로"""
import os, sys, struct, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
from unicorn import *
from unicorn.mips_const import *
sys.stdout.reconfigure(encoding='utf-8')
CTX = 0x8012C930


def run(ram_path, seqs):
    slot = json.load(open(os.path.join(ROOT, 'work', 'build', 'slot.json'), encoding='utf-8')); inv = {v: k for k, v in slot.items()}
    d6 = open(os.path.join(ROOT, 'work', 'build', 'data6.bin'), 'rb').read(); d24 = open(os.path.join(ROOT, 'work', 'build', 'data24.bin'), 'rb').read()
    board = struct.unpack_from('<50H', d24, 14)
    out = []
    for seq in seqs:
        ram = bytearray(open(ram_path, 'rb').read())
        ram[0x117790:0x117790 + len(d6)] = d6; ram[0x12B878:0x12B878 + len(d24)] = d24
        mu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 + UC_MODE_LITTLE_ENDIAN); mu.mem_map(0, 0x200000); mu.mem_write(0, bytes(ram))
        mu.mem_map(0x1F800000, 0x1000)
        REGS = [UC_MIPS_REG_0 + i for i in range(32)]; st = {'p': None, 'r': None}
        def ld(uc, addr, size, ud):
            if st['r']:
                r, O, V = st['r']; st['r'] = None
                if uc.reg_read(REGS[r]) == O: uc.reg_write(REGS[r], V)
            if st['p']:
                r, O = st['p']; st['p'] = None; V = uc.reg_read(REGS[r])
                if V != O: uc.reg_write(REGS[r], O); st['r'] = (r, O, V)
            w = int.from_bytes(uc.mem_read(addr & 0x1FFFFFFF, 4), 'little')
            if 0x20 <= w >> 26 <= 0x26 and (w >> 16) & 31: r = (w >> 16) & 31; st['p'] = (r, uc.reg_read(REGS[r]))
        mu.hook_add(UC_HOOK_CODE, ld)
        mu.reg_write(UC_MIPS_REG_GP, 0x800B6C5C)
        c = CTX & 0x1FFFFFFF
        mu.mem_write(c + 0x7B4, bytes(18)); mu.mem_write(c + 0x7C6, struct.pack('<hh', 0, 0)); mu.mem_write(c + 0x7D0, struct.pack('<h', 0))
        stop = 0x80190000; mu.mem_write(0x190000, struct.pack('<II', 0x1000FFFF, 0))
        err = ''
        for ch in seq:
            cell = board.index(slot[ch])
            mu.mem_write(c + 0x7CC, struct.pack('<h', cell))
            mu.reg_write(UC_MIPS_REG_GP, 0x800B6C5C); mu.reg_write(UC_MIPS_REG_A0, CTX); mu.reg_write(UC_MIPS_REG_RA, stop); mu.reg_write(UC_MIPS_REG_SP, 0x801FF000)
            try: mu.emu_start(0x80118464, stop, count=2000000)
            except UcError as e: err = f'err {e} {hex(mu.reg_read(UC_MIPS_REG_PC))}'; break
        n, cur = struct.unpack('<hh', bytes(mu.mem_read(c + 0x7C6, 4)))
        name = struct.unpack('<9H', bytes(mu.mem_read(c + 0x7B4, 18)))
        out.append((seq, ''.join(inv.get(x, '?') if x else '' for x in name[:max(n, 1)]), n, cur, err))
    return out


if __name__ == '__main__':
    for r in run(sys.argv[1], sys.argv[2:]): print(*r, sep='\t')
