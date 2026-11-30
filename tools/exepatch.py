# -*- coding: utf-8 -*-
r"""실행 파일 패치 도구 (2026-11-29, docs §17)
  · Exe      : RAM 주소로 읽고 쓰기 (파일 오프셋 = 주소 − 0x80010000 + 0x800)
  · Pool     : 빈 자리 배정(먼저 맞는 곳) — 글꼴 꼬리 남는 칸 + 옮겨서 비운 옛 표 자리
  · luipairs : lui/addiu·메모리 명령 짝 전수 → 표 주소를 옮길 때 짝째 고침(같은 lui 를 다른 대상도 쓰면 거부)
  · 작은 MIPS 어셈블러(asm) — 훅 코드용
"""
import struct
from collections import defaultdict

BASE = 0x80010000
REG = {n: i for i, n in enumerate('zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra'.split())}
LO_OPS = {0x09: 'addiu', 0x0D: 'ori', 0x20: 'lb', 0x21: 'lh', 0x23: 'lw', 0x24: 'lbu', 0x25: 'lhu', 0x28: 'sb', 0x29: 'sh', 0x2B: 'sw',
          0x22: 'lwl', 0x26: 'lwr', 0x2A: 'swl', 0x2E: 'swr'}
WRITES_RT = {0x09, 0x0D, 0x20, 0x21, 0x23, 0x24, 0x25, 0x22, 0x26, 0x0F, 0x0A, 0x0B, 0x0C, 0x0E}


class Exe:
    def __init__(self, data):
        self.b = bytearray(data)
    def off(self, a): return a - BASE + 0x800
    def r32(self, a): return struct.unpack_from('<I', self.b, self.off(a))[0]
    def w32(self, a, v): struct.pack_into('<I', self.b, self.off(a), v & 0xFFFFFFFF)
    def r16(self, a): return struct.unpack_from('<H', self.b, self.off(a))[0]
    def w16(self, a, v): struct.pack_into('<H', self.b, self.off(a), v & 0xFFFF)
    def read(self, a, n): return bytes(self.b[self.off(a):self.off(a) + n])
    def write(self, a, data): self.b[self.off(a):self.off(a) + len(data)] = data
    def end(self): return BASE + len(self.b) - 0x800


class Pool:
    """빈 자리 목록 [(시작, 끝)] — alloc(n, 정렬) 은 먼저 맞는 곳."""
    def __init__(self): self.free = []; self.log = []
    def add(self, a, b, why):
        if b > a: self.free.append([a, b, why])
    def alloc(self, n, align=4, why=''):
        for f in self.free:
            a = (f[0] + align - 1) & ~(align - 1)
            if a + n <= f[1]:
                f[0] = a + n; self.log.append((a, n, why, f[2])); return a
        raise SystemExit(f'⛔ 빈 자리 모자람: {why} {n} B (남은 자리 {[(hex(a), b - a, w) for a, b, w in self.free]})')
    def left(self): return sum(b - a for a, b, w in self.free)


def lui_pairs(ex, lo_addr=0x80010000, hi_addr=None, window=64):
    """→ by_target {주소: [(lui_pc, lo_pc)]}, by_lui {lui_pc: [(lo_pc, 주소)]}"""
    hi_addr = hi_addr or ex.end()
    n = (hi_addr - lo_addr) // 4
    W = struct.unpack_from('<%dI' % n, ex.b, ex.off(lo_addr))
    by_t = defaultdict(list); by_l = defaultdict(list)
    for k, w in enumerate(W):
        if w >> 26 != 0x0F: continue
        rx = (w >> 16) & 31; up = (w & 0xFFFF) << 16
        for j in range(k + 1, min(n, k + 1 + window)):
            v = W[j]; op = v >> 26; rs = (v >> 21) & 31; rt = (v >> 16) & 31; imm = v & 0xFFFF
            if op in LO_OPS and rs == rx:
                a = (up | imm) if op == 0x0D else (up + (imm - 0x10000 if imm & 0x8000 else imm)) & 0xFFFFFFFF
                lp, jp = lo_addr + 4 * k, lo_addr + 4 * j
                by_t[a].append((lp, jp)); by_l[lp].append((jp, a))
            if op in WRITES_RT and rt == rx: break
            if op == 0 and ((v >> 11) & 31) == rx and v: break
    return by_t, by_l


def relocate(ex, pairs, old, size, new, extra_ok=()):
    """[old, old+size) 를 가리키는 lui 짝을 new 기준으로 고침. 같은 lui 가 범위 밖 대상도 쓰면 거부."""
    by_t, by_l = pairs
    hits = [(lp, jp, a) for a, lst in by_t.items() if old <= a < old + size for lp, jp in lst]
    luis = {lp for lp, jp, a in hits}
    for lp in luis:
        for jp, a in by_l[lp]:
            if not (old <= a < old + size) and a not in extra_ok:
                raise SystemExit(f'⛔ lui {lp:08X} 가 범위 밖 {a:08X} 도 씀(lo {jp:08X}) — 옮기기 거부')
    # lui 하나당 새 상위값(모든 lo 가 같은 상위값으로 맞아야 함)
    for lp in luis:
        his = set()
        for jp, a in by_l[lp]:
            na = a - old + new; op = ex.r32(jp) >> 26
            his.add((na >> 16) if op == 0x0D else ((na + 0x8000) >> 16) & 0xFFFF)
        if len(his) != 1: raise SystemExit(f'⛔ lui {lp:08X} 새 상위값 여러 개 {his}')
        hi = his.pop(); w = ex.r32(lp); ex.w32(lp, (w & 0xFFFF0000) | hi)
        for jp, a in by_l[lp]:
            na = a - old + new; v = ex.r32(jp); ex.w32(jp, (v & 0xFFFF0000) | (na & 0xFFFF))
    return sorted(hits)


# ── 작은 어셈블러 ────────────────────────────────────────────
def _r(x): return REG[x] if isinstance(x, str) else x


def _reads(w):
    op = w >> 26; rs = (w >> 21) & 31; rt = (w >> 16) & 31; fn = w & 63
    if w == 0: return set()
    if op == 0:
        if fn in (0, 2, 3): return {rt}
        if fn in (8, 9): return {rs}
        if fn in (0x10, 0x12, 0x0C, 0x0D): return set()
        return {rs, rt}
    if op == 1 or op in (6, 7) or 8 <= op <= 0xE: return {rs}
    if op in (4, 5): return {rs, rt}
    if op in (2, 3, 0xF): return set()
    if op in (0x22, 0x26): return {rs, rt}
    if 0x20 <= op <= 0x26: return {rs}
    if 0x28 <= op <= 0x2E: return {rs, rt}
    return {rs, rt}


def load_delay_hazards(code, at=0):
    """R3000 로드 지연: lb/lh/lw/lbu/lhu/lwl/lwr 바로 다음 명령이 그 대상 레지스터를 읽으면 옛 값 → 위반 주소 목록.
    (unicorn 흉내는 로드 지연을 흉내 내지 않아 통과해 버림 — 2026-11-30 진여신2 FILE1 의 F 깨짐)"""
    bad = []
    for i in range(len(code) - 1):
        w = code[i]; op = w >> 26
        if 0x20 <= op <= 0x26:
            t = (w >> 16) & 31
            if t and t in _reads(code[i + 1]): bad.append(at + 4 * i)
    return bad


class Asm:
    """라벨 지원 순차 어셈블러. at = 시작 주소. emit 후 bytes()."""
    def __init__(self, at): self.at = at; self.code = []; self.lab = {}; self.fix = []
    def pc(self): return self.at + 4 * len(self.code)
    def L(self, name): self.lab[name] = self.pc()
    def raw(self, w):
        w &= 0xFFFFFFFF
        if self.code and 0x20 <= self.code[-1] >> 26 <= 0x26:        # R3000 로드 지연: 바로 다음 명령이 로드 대상을 읽으면 nop 자동 삽입(2026-11-30)
            t = (self.code[-1] >> 16) & 31
            if t and t in _reads(w): self.code.append(0)
        self.code.append(w)
    def I(self, op, rs, rt, imm): self.raw((op << 26) | (_r(rs) << 21) | (_r(rt) << 16) | (imm & 0xFFFF))
    def R(self, fn, rs=0, rt=0, rd=0, sh=0): self.raw((_r(rs) << 21) | (_r(rt) << 16) | (_r(rd) << 11) | (sh << 6) | fn)
    # 명령
    def nop(self): self.raw(0)
    def lui(self, rt, v): self.I(0x0F, 0, rt, v)
    def addiu(self, rt, rs, v): self.I(0x09, rs, rt, v)
    def ori(self, rt, rs, v): self.I(0x0D, rs, rt, v)
    def andi(self, rt, rs, v): self.I(0x0C, rs, rt, v)
    def sltiu(self, rt, rs, v): self.I(0x0B, rs, rt, v)
    def lw(self, rt, off, rs): self.I(0x23, rs, rt, off)
    def sw(self, rt, off, rs): self.I(0x2B, rs, rt, off)
    def lhu(self, rt, off, rs): self.I(0x25, rs, rt, off)
    def lh(self, rt, off, rs): self.I(0x21, rs, rt, off)
    def blez(self, rs, lab): self._br(0x06, rs, 0, lab)
    def sh(self, rt, off, rs): self.I(0x29, rs, rt, off)
    def lbu(self, rt, off, rs): self.I(0x24, rs, rt, off)
    def sb(self, rt, off, rs): self.I(0x28, rs, rt, off)
    def addu(self, rd, rs, rt): self.R(0x21, rs, rt, rd)
    def subu(self, rd, rs, rt): self.R(0x23, rs, rt, rd)
    def sltu(self, rd, rs, rt): self.R(0x2B, rs, rt, rd)
    def or_(self, rd, rs, rt): self.R(0x25, rs, rt, rd)
    def sll(self, rd, rt, sh): self.R(0x00, 0, rt, rd, sh)
    def srl(self, rd, rt, sh): self.R(0x02, 0, rt, rd, sh)
    def sra(self, rd, rt, sh): self.R(0x03, 0, rt, rd, sh)
    def srlv(self, rd, rt, rs): self.R(0x06, rs, rt, rd)
    def move(self, rd, rs): self.addu(rd, rs, 'zero')
    def jr(self, rs): self.R(0x08, rs)
    def j(self, t): self.raw((0x02 << 26) | ((t >> 2) & 0x3FFFFFF))
    def jal(self, t): self.raw((0x03 << 26) | ((t >> 2) & 0x3FFFFFF))
    def _br(self, op, rs, rt, lab): self.I(op, rs, rt, 0); self.fix.append((len(self.code) - 1, lab))
    def beq(self, rs, rt, lab): self._br(0x04, rs, rt, lab)
    def bne(self, rs, rt, lab): self._br(0x05, rs, rt, lab)
    def la(self, rt, addr):                       # lui + addiu (2 명령)
        self.lui(rt, ((addr + 0x8000) >> 16) & 0xFFFF); self.addiu(rt, rt, addr & 0xFFFF)
    def bytes(self):
        for i, lab in self.fix:
            d = (self.lab[lab] - (self.at + 4 * i + 4)) >> 2
            assert -0x8000 <= d < 0x8000; self.code[i] = (self.code[i] & 0xFFFF0000) | (d & 0xFFFF)
        bad = load_delay_hazards(self.code, self.at)
        assert not bad, '⛔ 로드 지연 위반 ' + ', '.join(f'{a:08X}' for a in bad)
        return struct.pack('<%dI' % len(self.code), *self.code)


def hi_lo(addr):
    return ((addr + 0x8000) >> 16) & 0xFFFF, addr & 0xFFFF
