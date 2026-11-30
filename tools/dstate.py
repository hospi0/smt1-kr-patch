# -*- coding: utf-8 -*-
r"""DuckStation 세이브스테이트(.sav) → 스샷 · 메인 RAM 2MB · VRAM 1MB (에어컴뱃 tools/ac1state.py 를 옮김, 2026-11-29)
  python tools/dstate.py work/states/smt2_1.sav [이름]  → work/mem/<이름>/{shot.png, ram.bin, vram.bin}
RAM 시작 = 실행 파일(SLPS_031.70) 코드 조각을 몸통에서 찾아 맞춤."""
import os, struct, sys
import numpy as np
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(path):
    d = open(path, 'rb').read()
    assert d[:4] == b'DUCC', '세이브스테이트가 아니다'
    scomp, sw, sh, ssize, soff = struct.unpack_from('<5I', d, 0xB4)
    comp, csize, usize, doff = struct.unpack_from('<4I', d, 0xC8)
    import zstandard as zstd
    dc = zstd.ZstdDecompressor()
    shot = d[soff:soff + ssize]
    if scomp: shot = dc.decompress(shot, max_output_size=1 << 24)
    body = d[doff:doff + csize]
    if comp: body = dc.decompress(body, max_output_size=max(usize, 1 << 26))
    return shot, (sw, sh), body


def split(body):
    exe = open(os.path.join(ROOT, 'work', 'SLPS_031.70'), 'rb').read()
    taddr = struct.unpack_from('<I', exe, 0x18)[0]
    for off in range(0x10000, 0x60000, 0x4000):
        probe = exe[0x800 + off:0x800 + off + 128]
        if probe.count(b'\0') > 64: continue
        k = body.find(probe)
        if k < 0: continue
        ram0 = k - (taddr + off - 0x80000000)
        if ram0 < 0 or ram0 + 0x200000 > len(body): continue
        ram = body[ram0:ram0 + 0x200000]
        tag = struct.pack('<I', 8) + b'GPU-VRAM'; v = body.find(tag); vram = None
        if v >= 0:
            v += len(tag)
            for kk in (0, 4, 8):
                if v + kk + 0x100000 <= len(body): vram = body[v + kk:v + kk + 0x100000]; break
        return ram, vram
    raise SystemExit('RAM 을 못 찾음')


if __name__ == '__main__':
    p = sys.argv[1]; name = sys.argv[2] if len(sys.argv) > 2 else os.path.splitext(os.path.basename(p))[0]
    shot, (w, h), body = load(p)
    out = os.path.join(ROOT, 'work', 'mem', name); os.makedirs(out, exist_ok=True)
    if len(shot) >= w * h * 4: Image.frombytes('RGBA', (w, h), shot[:w * h * 4]).convert('RGB').save(os.path.join(out, 'shot.png'))
    ram, vram = split(body)
    open(os.path.join(out, 'ram.bin'), 'wb').write(ram)
    if vram:
        open(os.path.join(out, 'vram.bin'), 'wb').write(vram)
        a = np.frombuffer(vram, '<u2').reshape(512, 1024)
        rgb = np.stack([(a & 31) << 3, ((a >> 5) & 31) << 3, ((a >> 10) & 31) << 3], -1).astype(np.uint8)
        Image.fromarray(rgb).save(os.path.join(out, 'vram15.png'))
    print(out, 'shot', (w, h), 'ram', len(ram), 'vram', len(vram) if vram else None)
