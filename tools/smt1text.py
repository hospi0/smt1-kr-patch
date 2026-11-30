# -*- coding: utf-8 -*-
r"""1편 문장 도구 (2026-11-29, docs §6~7)
  · 번호표 = work/charmap.tsv(자동) + data/charmap_fix.tsv(손 고침). 1~1554 글자, 47 = 전각 공백.
  · 글자 번호 u16: 1~0x7FF 글자(1,764 이하), 0x800 이상 = 제어 → {XXX}, 0 = 문장 끝. 표에 없는 글자 번호 → {G:XXX}
  · DATA.BIN 파일 = work/datatoc.txt
  python tools/smt1text.py   → 모든 SC02 파일 문장 수·글자 수·미판독 집계
"""
import os, struct, sys, re, collections
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)


def charmap():
    cm = {}
    for l in open(os.path.join(ROOT, 'work', 'charmap.tsv'), encoding='utf-8').read().splitlines()[1:]:
        p = l.split('\t'); c = int(p[0])
        if p[1] and c < 1555: cm[c] = p[1]
    for l in open(os.path.join(ROOT, 'data', 'charmap_fix.tsv'), encoding='utf-8').read().splitlines()[1:]:
        p = l.split('\t'); cm[int(p[0])] = p[2]
    for c in (1418, 1419, 1421, 1422, 1424, 1448): cm.pop(c, None)
    return cm


def datafiles():
    D = open(os.path.join(ROOT, 'work', 'DATA.BIN'), 'rb').read()
    v = [int(l.split('\t')[1], 16) for l in open(os.path.join(ROOT, 'work', 'datatoc.txt')).read().splitlines()]
    return D, v


def dec(u, cm):
    out = ''
    for x in u:
        if x >= 0x800: out += '{%X}' % x
        elif x in cm: out += cm[x]
        else: out += '{G:%X}' % x
    return out


class SC02:
    """머리 u32×6: 'SC02', 0x18, b, c, 표, 문장. 표 = u16(첫 값 + 위치들), 문장 = 0 끝 u16 열."""
    def __init__(self, f):
        assert f[:4] == b'SC02'
        self.f = f; h = struct.unpack_from('<6I', f, 0); self.h = h
        self.tab = [struct.unpack_from('<H', f, h[4] + 2 * i)[0] for i in range((h[5] - h[4]) // 2)]
        u = struct.unpack_from('<%dH' % ((len(f) - h[5]) // 2), f, h[5])
        self.msgs = []; s = 0
        for i, x in enumerate(u):
            if x == 0:
                if i > s: self.msgs.append((s, list(u[s:i])))
                s = i + 1
        self.textlen = len(u)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    cm = charmap(); D, v = datafiles()
    tot = 0; chars = 0; unk = collections.Counter(); kinds = collections.Counter(); files = []
    for i in range(len(v) - 1):
        f = D[v[i]:v[i + 1]]
        kinds[f[:4]] += 1
        if f[:4] != b'SC02': continue
        s = SC02(f); files.append(i); tot += len(s.msgs)
        for o, m in s.msgs:
            t = dec(m, cm); chars += len(re.sub(r'\{[^}]*\}', '', t))
            for g in re.findall(r'\{G:([0-9A-F]+)\}', t): unk[g] += 1
    print('SC02 파일', len(files), files[:10], '…', files[-5:])
    print('문장', tot, '글자', chars, '미판독 번호', len(unk), unk.most_common(15))
    print('파일 머리 종류 상위', [(k.hex(), n) for k, n in kinds.most_common(12)])


if __name__ == '__main__':
    main()
