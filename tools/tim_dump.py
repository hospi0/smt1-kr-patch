# -*- coding: utf-8 -*-
r"""PACKA 파일 안 TIM → PNG (2026-11-29, 타이틀 그림 원본 뽑기)
  python tools/tim_dump.py 1997 [이름]  → work/gfx/<이름>_<n>.png (+ .tim 원본 바이트)"""
import os, struct, sys
import numpy as np
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def packa_file(k):
    exe = open(os.path.join(ROOT, 'work', 'SLPM_869.24'), 'rb').read()
    tab = [struct.unpack_from('<H', exe, x)[0] for x in range(0xd911a, 0xda1e0, 2)]
    with open(os.path.join(ROOT, 'work', 'PACKA.BIN'), 'rb') as f:
        f.seek(tab[k] * 2048); return f.read((tab[k + 1] - tab[k]) * 2048)


def c15(a):
    a = a.astype(np.uint32)
    return np.stack([(a & 31) << 3, ((a >> 5) & 31) << 3, ((a >> 10) & 31) << 3, np.where(a == 0, 0, 255)], -1).astype(np.uint8)


def tim(d, o):
    flag = struct.unpack_from('<I', d, o + 4)[0]; bpp = flag & 3; p = o + 8; clut = None
    if flag & 8:
        L, x, y, w, h = struct.unpack_from('<I4H', d, p); clut = np.frombuffer(d, '<u2', w * h, p + 12).reshape(h, w); p += L
    L, x, y, w, h = struct.unpack_from('<I4H', d, p); raw = np.frombuffer(d, np.uint8, w * h * 2, p + 12)
    if bpp == 0: idx = np.stack([raw & 15, raw >> 4], -1).reshape(h, w * 4)
    elif bpp == 1: idx = raw.reshape(h, w * 2)
    else: return Image.fromarray(c15(raw.view('<u2').reshape(h, w))), p + L, (x, y)
    rgba = c15(clut[0])[idx]
    return Image.fromarray(rgba), p + L, (x, y)


if __name__ == '__main__':
    k = int(sys.argv[1]); name = sys.argv[2] if len(sys.argv) > 2 else 'packa%d' % k
    d = packa_file(k); o = 0; n = 0
    while o + 8 <= len(d) and d[o:o + 4] == b'\x10\0\0\0':
        im, e, pos = tim(d, o)
        out = os.path.join(ROOT, 'work', 'gfx', '%s_%d.png' % (name, n)); im.save(out)
        open(out[:-4] + '.tim', 'wb').write(d[o:e])
        print(out, im.size, 'VRAM', pos, 'bpp', struct.unpack_from('<I', d, o + 4)[0] & 3); o = e; n += 1
    print('TIM %d개, 남은 바이트 %d (0 아님 %d)' % (n, len(d) - o, sum(1 for b in d[o:] if b)))
