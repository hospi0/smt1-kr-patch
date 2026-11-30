# -*- coding: utf-8 -*-
r"""1편 큰 글꼴(12×12) 번호 → 글자 판독표 (2026-11-29)
★(11-29 정정) 본체 평면 = 1·3, 그림자 평면 = 0·2. 번호 1~441 = 시트1 평면1, 442~882 = 시트1 평면3 («来»=452 실증),
883~1323 = 시트2 평면1, 1324~1764 = 시트2 평면3 (가설 — 대사 해독으로 검증). 2편 글꼴(같은 회사 12×12)과 그림 대조:
  정확히 같음(이동 ±1 포함) → 확정, 아니면 해밍 거리 최소 후보 + 거리. 출력 work/charmap.tsv (번호 · 글자 · 거리 · 시트·평면·칸)
  python tools/charmap.py"""
import os, struct, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, '..', 'smt2-kr-patch', 'tools'))
import krcodec as K2

OFFS = [0x14, 0x8134, 0x10354, 0x18560]


def sheets():
    out = open(os.path.join(ROOT, 'work', 'font10.bin'), 'rb').read(); res = []
    for k in range(3):
        d = out[OFFS[k]:OFFS[k + 1]]; q = 8 + struct.unpack_from('<I', d, 8)[0]
        n = min(32768, len(d) - q - 12); raw = np.frombuffer(d, np.uint8, n, q + 12)
        raw = np.concatenate([raw, np.zeros(32768 - n, np.uint8)]).reshape(256, 128)
        idx = np.empty((256, 256), np.uint8); idx[:, 0::2] = raw & 15; idx[:, 1::2] = raw >> 4; res.append(idx)
    return res


def cell(S, plane, n, w=12):
    r, c = divmod(n, 21); return ((S[r * w:r * w + w, c * w:c * w + w] >> plane) & 1).astype(np.uint8)


def smt2_glyphs():
    E2 = open(os.path.join(ROOT, '..', 'smt2-kr-patch', 'work', 'SLPM_869.24'), 'rb').read(); keys = []; arr = []
    for s1 in range(0x81, 0x99):
        for s2 in range(0x40, 0xFD):
            c = (s1 << 8) | s2
            if s2 == 0x7F or c > 0x9872: continue
            try: ch = bytes([s1, s2]).decode('cp932')
            except UnicodeDecodeError: continue
            g = np.array(K2.read_glyph(E2, c), np.uint8)
            if g.sum(): keys.append(ch); arr.append(g)
    return keys, np.stack(arr)


def build():
    S = sheets(); keys, A = smt2_glyphs(); flat = A.reshape(len(A), -1).astype(np.int16)
    rows = []
    for code in range(1, 1765):
        k, n = divmod(code - 1, 441); sh, pl = ((1, 1), (1, 3), (2, 1), (2, 3))[k]
        g = cell(S[sh], pl, n)
        if not g.any(): rows.append((code, '', -1, sh, pl, n)); continue
        best = (999, '')
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                h = np.roll(np.roll(g, dy, 0), dx, 1).reshape(-1).astype(np.int16)
                d = np.abs(flat - h).sum(1); i = int(d.argmin())
                if d[i] < best[0]: best = (int(d[i]), keys[i])
        rows.append((code, best[1], best[0], sh, pl, n))
    return rows


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    rows = build()
    with open(os.path.join(ROOT, 'work', 'charmap.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('번호\t글자\t거리\t시트\t평면\t칸\n')
        for r in rows: f.write('\t'.join(map(str, r)) + '\n')
    import collections
    c = collections.Counter(min(r[2], 20) if r[2] >= 0 else -1 for r in rows); print(sorted(c.items()))
    for k in range(4): print(k, ''.join(r[1] if 0 <= r[2] <= 6 else '□' for r in rows[441 * k:441 * k + 441])[:200])
