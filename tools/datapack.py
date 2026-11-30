# -*- coding: utf-8 -*-
r"""DATA.BIN 다시 깔기 (2026-11-29, docs §10)
게임은 ISO 디렉터리에서 «\DATA.BIN;1» 로 위치를 찾고(실행 파일 0xB89 문자열), 파일 위치는 실행 파일 0x8F140 u32 표(1,228칸)
→ 파일을 원래 순서대로 2048 정렬로 이어 붙이고 표만 새로. 커지면 이미지 끝에 새 DATA.BIN(남의 패치도 같은 방식: LBA 56311).
  rebuild(파일들) → (data, 새 표) · 무변경 = 원본 왕복 검사."""
import struct

TOC_OFF = 0x8F140; N = 1228


def toc(exe):
    return [struct.unpack_from('<I', exe, TOC_OFF + 4 * i)[0] for i in range(N)]


def split(D, t):
    return [D[t[i]:t[i + 1]] for i in range(N - 1)]


def rebuild(files):
    out = bytearray(); t = []
    for f in files:
        t.append(len(out)); out += f
        if len(out) % 2048: out += bytes(2048 - len(out) % 2048)
    t.append(len(out)); return bytes(out), t


def patch_toc(exe, t):
    exe = bytearray(exe)
    for i, x in enumerate(t): struct.pack_into('<I', exe, TOC_OFF + 4 * i, x)
    return bytes(exe)


if __name__ == '__main__':
    import os
    R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    E = open(os.path.join(R, 'work', 'SLPS_031.70'), 'rb').read(); D = open(os.path.join(R, 'work', 'DATA.BIN'), 'rb').read()
    t = toc(E); d2, t2 = rebuild(split(D, t))
    print('무변경 다시 깔기 = 원본', d2 == D, t2 == t, len(d2))
