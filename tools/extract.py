# -*- coding: utf-8 -*-
r"""1편 원문 추출 (2026-11-29, docs §8) → work/tr/all.tsv (번호·위치·JP·KO)
위치:
  S{파일}:{u16 위치}   SC02 대사(DATA 48~88) — 위치 = 문장 영역 안 u16 번호
  T{파일}:{번호}       문장표 A(u16 개수 n · 위치 n개 · 문장 = n+위치) — 25·26·27·29·32·33·38~43, 9번 안 구획(0x10·0xA24) 은 «T9a/T9b»
  U{파일}:{번호}       문장표 B(u32 머리 길이 h · 위치(둘째부터) · 문장 = h+위치, 첫 문장 = h) — 30·31
  X{RAM 주소}          실행 파일 u16 문장(32비트 포인터로 참조되는 것, 자료 영역 0x8009E000~)
  O{파일}:{바이트}     오버레이·기타(DATA 1·2·4·6·28) 문장 — 제자리 전용(예산 = 원문 길이), 앞 0·뒤 0·전부 글자인 2자 이상 구간
같은 JP 는 «같은 번역»으로 묶어 첫 줄만 냄(빌더가 같은 JP 전부에 적용) — 9번 사본 등.
  python tools/extract.py
"""
import os, re, struct, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import smt1text as T

TAB_A = [25, 26, 27, 29, 32, 33, 38, 39, 40, 41, 42, 43]
TAB_B = [30, 31]
EXE_BASE = 0x80010000


def tab_a(u, at=0):
    """문장표: 머리 길이 n(u16, 또는 u32) · 둘째 문장부터 위치(n−1 또는 n−2 개) · 문장 #0 = at+n, #k = at+n+위치.
    (2026-11-29 정정: 처음엔 위치 n 개로 읽어 #0 빠뜨리고 마지막 칸을 #0 첫 글자로 잘못 읽었음)"""
    for hw in (1, 2):
        n = u[at] if hw == 1 else u[at] | (u[at + 1] << 16)
        if not hw < n < 5000 or at + n >= len(u): continue
        offs = [0] + list(u[at + hw:at + n]); base = at + n
        if sum(1 for o in offs[1:] if 0 < base + o <= len(u) and u[base + o - 1] == 0) >= 0.9 * (len(offs) - 1):
            return [(i, base + o) for i, o in enumerate(offs)], hw
    return None, None


def read_str(u, p):
    q = p
    while q < len(u) and u[q]: q += 1
    return list(u[p:q])


def collect():
    cm = T.charmap(); D, v = T.datafiles(); rows = []
    def add(loc, codes):
        if not codes: return
        s = T.dec(codes, cm)
        if re.sub(r'\{[^}]*\}', '', s).strip('　'): rows.append((loc, s))
    for i in range(48, 89):
        f = D[v[i]:v[i + 1]]
        if f[:4] != b'SC02': continue
        sc = T.SC02(f)
        for o, m in sc.msgs: add(f'S{i}:{o}', m)
    for i in TAB_A:
        f = D[v[i]:v[i + 1]]; u = struct.unpack_from('<%dH' % (len(f) // 2), f)
        ent, hw = tab_a(u)
        for k, p in ent: add(f'T{i}:{k}', read_str(u, p))
    f = D[v[9]:v[10]]; u = struct.unpack_from('<%dH' % (len(f) // 2), f)
    for tag, at in (('T9a', 0x10 // 2), ('T9b', 0xA24 // 2)):
        ent, hw = tab_a(u, at)
        for k, p in ent: add(f'{tag}:{k}', read_str(u, p))
    for i in TAB_B:
        f = D[v[i]:v[i + 1]]; u = struct.unpack_from('<%dH' % (len(f) // 2), f)
        h = u[0] | (u[1] << 16); offs = [0] + list(u[2:h])
        for k, o in enumerate(offs): add(f'U{i}:{k}', read_str(u, h + o))
    for i in (1, 2, 4, 6, 28):
        f = D[v[i]:v[i + 1]]; u = struct.unpack_from('<%dH' % (len(f) // 2), f); st = None
        for k, x in enumerate(u):
            if x in cm or x in (0x800, 0x805):
                if st is None: st = k
            else:
                if st is not None and x == 0 and k - st >= 3 and st > 0 and u[st - 1] == 0:
                    t = T.dec(list(u[st:k]), cm)
                    if re.search(r'[ぁ-ヾ０-ｚ]', t): add(f'O{i}:{2 * st:X}', list(u[st:k]))   # 가나·전각 영숫자 있는 것만(코드·자료 우연 일치 거름)
                st = None
    # 실행 파일: 32비트 포인터가 가리키는 2바이트 정렬 u16 문장(글자 비율 높은 것)
    E = open(os.path.join(ROOT, 'work', 'SLPS_031.70'), 'rb').read(); B = E[0x800:]; end = EXE_BASE + len(B)
    W = struct.unpack_from('<%dI' % (len(B) // 4), B)
    targets = sorted({w for w in W if 0x8009E000 <= w < end and w % 2 == 0})      # 코드 영역(~0x8009E000) 밖 자료만
    seen = set()
    for a in targets:
        o = a - EXE_BASE; codes = []
        while o + 2 <= len(B):
            x = struct.unpack_from('<H', B, o)[0]
            if x == 0: break
            codes.append(x); o += 2
            if len(codes) > 400: break
        if not codes or len(codes) > 400: continue
        good = sum(1 for x in codes if x in cm or x in (0x800, 0x805)); bad = sum(1 for x in codes if x not in cm and x < 0x800)
        if bad or good < max(1, 0.8 * len(codes)) or (len(codes) < 2 and codes[0] not in cm): continue
        if a in seen: continue
        seen.add(a); add(f'X{a:08X}', codes)
    return rows


def main():
    """all.tsv = 먼저 낸 줄(work/tr/all_v1.tsv, 번호 고정) + 새 원문만 뒤에 덧붙임. locs.tsv = 위치 → 대표 줄(원문 같으면 같은 줄)."""
    sys.stdout.reconfigure(encoding='utf-8')
    rows = collect()
    TAB, NL = chr(9), chr(10)
    v1 = os.path.join(ROOT, 'work', 'tr', 'all_v1.tsv')
    old = [l.split(TAB) for l in open(v1, encoding='utf-8').read().splitlines()[1:]] if os.path.exists(v1) else []
    by_jp = {p[2]: p[1] for p in old}; out = [(p[1], p[2]) for p in old]; added = []
    for loc, s in rows:
        if s not in by_jp: by_jp[s] = loc; out.append((loc, s)); added.append((loc, s))
    with open(os.path.join(ROOT, 'work', 'tr', 'all.tsv'), 'w', encoding='utf-8', newline=NL) as f:
        f.write(TAB.join(['번호', '위치', 'JP', 'KO']) + NL)
        for k, (loc, s) in enumerate(out): f.write(TAB.join([f'{k + 1:05d}', loc, s, '']) + NL)
    with open(os.path.join(ROOT, 'work', 'tr', 'locs.tsv'), 'w', encoding='utf-8', newline=NL) as f:
        for loc, s in rows: f.write(loc + TAB + by_jp[s] + NL)
    c = collections.Counter(l[0] for l, s in rows)
    print('전체 위치', len(rows), dict(c), '· 줄', len(out), '(먼저 낸', len(old), '+ 새', len(added), ')')
    return out, added, len(old)


if __name__ == '__main__':
    main()
