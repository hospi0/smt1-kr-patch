# -*- coding: utf-8 -*-
r"""DATA 10번 등 RLE (2026-11-29, docs §4)
형식: u32 풀린 크기 · u8 탈출 바이트 E · 이후 바이트열 — E v n = v 를 n 번(1~255), 그 밖은 그대로.
압축: 탈출 = 가장 드문 바이트, 4번 이상 반복(또는 값이 E)이면 E v n."""
import struct
from collections import Counter


def unpack(f):
    size = struct.unpack_from('<I', f, 0)[0]; esc = f[4]; p = 5; out = bytearray()
    while len(out) < size:
        b = f[p]
        if b == esc: out += bytes([f[p + 1]]) * f[p + 2]; p += 3
        else: out.append(b); p += 1
    return bytes(out[:size]), p


def pack(data, esc=None):
    if esc is None:
        c = Counter(data); esc = min(range(256), key=lambda b: (c.get(b, 0), b))
    out = bytearray(struct.pack('<I', len(data))); out.append(esc); i = 0; n = len(data)
    while i < n:
        v = data[i]; j = i + 1
        while j < n and data[j] == v and j - i < 255: j += 1
        run = j - i
        if run >= 4 or v == esc: out += bytes([esc, v, run]); i = j
        else: out += data[i:j]; i = j
    return bytes(out)


if __name__ == '__main__':
    import os, sys
    sys.path.insert(0, os.path.dirname(__file__)); import smt1text as T
    D, v = T.datafiles(); f = D[v[10]:v[11]]
    a, used = unpack(f); b = pack(a); a2, _ = unpack(b)
    print('원본 압축', used, '→ 새 압축', len(b), '왕복', a2 == a, '(파일 칸', len(f), ')')
