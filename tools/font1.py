# -*- coding: utf-8 -*-
r"""1편 큰 글꼴(12×12) 한글 칸 채우기 (2026-11-29, docs §10)
DATA 10번 = RLE(묶음: u32 개수 3 · u32 오프셋 · TIM 4bpp 256×256 ×3). 번호 → (TIM, 본체 평면, 칸):
  1~441 TIM1 비트1 · 442~882 TIM1 비트3 · 883~1323 TIM2 비트1 · 1324~1764 TIM2 비트3 (그림자 = 비트−1)
칸 = 21×21, 12×12. 원본 잉크 = 행 0~10·열 0~10, 그림자 = 본체 (1,1) 밀기 AND NOT 본체.
글리프 = 갈무리11 BDF(2편 krcodec.bdf) — 바닥선 위 11행 = 행 0~10.
"""
import os, struct, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, '..', 'smt2-kr-patch', 'tools'))
import rle
import krcodec as K2

PLANES = ((1, 1), (1, 3), (2, 1), (2, 3))       # (TIM, 본체 비트)


class Font:
    def __init__(self, packed):
        self.raw, _ = rle.unpack(packed)
        n = struct.unpack_from('<I', self.raw, 0)[0]
        self.offs = [struct.unpack_from('<I', self.raw, 4 + 4 * i)[0] for i in range(n + 1)]
        self.img = {}; self.pix = {}
        for k in range(n):
            d = self.raw[self.offs[k]:self.offs[k + 1]]; q = 8 + struct.unpack_from('<I', d, 8)[0]
            L, x, y, w, h = struct.unpack_from('<I4H', d, q)
            po = self.offs[k] + q + 12; nb = min(w * 2 * h, len(self.raw) - po)
            a = np.frombuffer(self.raw, np.uint8, nb, po)
            a = np.concatenate([a, np.zeros(w * 2 * h - nb, np.uint8)]).reshape(h, w * 2)
            img = np.empty((h, w * 4), np.uint8); img[:, 0::2] = a & 15; img[:, 1::2] = a >> 4
            self.img[k] = img; self.pix[k] = (po, nb)
    @staticmethod
    def where(code):
        t, cell = divmod(code - 1, 441); tim, bit = PLANES[t]; r, c = divmod(cell, 21)
        return tim, bit, r * 12, c * 12
    def get(self, code):
        tim, bit, y, x = self.where(code); return (self.img[tim][y:y + 12, x:x + 12] >> bit) & 1
    def put(self, code, g):
        """g = 12×12 0/1 본체(행 0~10·열 0~10 안). 그림자 자동."""
        g = np.asarray(g, np.uint8)
        assert not g[11].any() and not g[:, 11].any(), '잉크가 11번째 행·열에 닿음'
        sh = np.zeros_like(g); sh[1:, 1:] = g[:-1, :-1]; sh &= 1 - g
        tim, bit, y, x = self.where(code); cell = self.img[tim][y:y + 12, x:x + 12]
        cell &= ~np.uint8((1 << bit) | (1 << (bit - 1))) & 0xF
        cell |= (g << bit) | (sh << (bit - 1))
    def packed(self):
        out = bytearray(self.raw)
        for k, img in self.img.items():
            po, nb = self.pix[k]; a = (img[:, 0::2] | (img[:, 1::2] << 4)).astype(np.uint8).tobytes()
            out[po:po + nb] = a[:nb]
        return rle.pack(bytes(out))


def glyph(ch):
    """갈무리11 → 12×12 (행 0~10, 열 0~10). 바닥선 아래로 내려가는 부호(쉼표 등)는 넘친 만큼 위로."""
    bbx, rows = K2.bdf()[ord(ch)]; w, h, x, y = bbx; pts = []
    for k, v in enumerate(rows):
        r = 11 - y - h + k
        for c in range(w):
            if v >> (w - 1 - c) & 1: pts.append((r, x + c))
    if not pts: return np.zeros((12, 12), np.uint8)
    up = max(0, max(r for r, c in pts) - 10)
    g = np.zeros((12, 12), np.uint8)
    for r, c in pts:
        r -= up
        if not (0 <= r < 11 and 0 <= c < 11): raise ValueError(f'{ch} 잉크 범위 밖 ({r},{c})')
        g[r, c] = 1
    return g


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    import smt1text as T
    D, v = T.datafiles(); f0 = D[v[10]:v[11]]
    F = Font(f0)
    # 1) 무변경 재조립 = 원본
    same = rle.unpack(F.packed())[0] == F.raw
    # 2) 그림자 규칙이 원본 칸을 재현하는지 (본체 다시 넣기)
    bad = 0
    for code in range(237, 1324):
        g = F.get(code)
        if g[11].any() or g[:, 11].any(): continue
        tim, bit, y, x = F.where(code); before = F.img[tim][y:y + 12, x:x + 12].copy(); F.put(code, g)
        if not (F.img[tim][y:y + 12, x:x + 12] == before).all(): bad += 1; F.img[tim][y:y + 12, x:x + 12] = before
    print('무변경 재조립 = 원본', same, '· 본체 다시 넣기로 그림자 재현 안 되는 칸', bad)
    # 3) 한글로 1,300칸 채웠을 때 압축 크기
    syl = K2.SYL; codes = [c for c in range(237, 1555) if not 1418 <= c <= 1451][:1300]
    for c, ch in zip(codes, syl): F.put(c, glyph(ch))
    p = F.packed(); print('한글 1,300칸 채운 압축', len(p), 'B (원래 칸', len(f0), 'B)')
