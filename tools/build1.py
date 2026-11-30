# -*- coding: utf-8 -*-
r"""1편 빌더 (2026-11-29~, docs §11)
  python tools/build1.py            → 번역 읽기·검사·다시 쓰기·크기 보고 (디스크 안 씀)
  python tools/build1.py --fake     → KO 빈 줄을 실제 한국어 말뭉치로 채워 용량 시험
번역 입력 = my files/tsv/smt1_*.tsv (번호·위치·JP·KO) — 위치는 대표 위치, 같은 JP 모든 위치에 적용(work/tr/locs.tsv).
한글 칸 = 번호 237~1554 중 원래 한자였던 칸(부호·아이콘 제외) — 쓰인 음절을 많이 쓰는 순으로(★이름 입력 음절 고정은 이름 입력 설계 뒤).
적재 규칙: 제어 토큰 개수 같음 · 부호 뒤 공백 삭제 · 반각 → 전각(공백 = 47) · 표에 없는 글자 오류.
"""
import os, re, struct, sys, collections, bisect, random
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import smt1text as T
import extract as X

TOK = re.compile(r'\{[^}]*\}')
ARGTOK = re.compile(r'\{(816|801|82[0-3])\}(.)|\{[^}]*\}')     # 인자 받는 토큰(2026-11-30, 0x80069740 펼치기 분기표)
HANGUL = re.compile(r'[가-힣]')
PUNCT_FW = '、。，．？！…‥'
HALF2FULL = {**{chr(c): chr(c + 0xFEE0) for c in range(0x21, 0x7F)}, ' ': '　', "'": '’', '"': '”', '~': '～'}


def normalize(s):
    s = ''.join(HALF2FULL.get(c, c) if not HANGUL.match(c) else c for c in s)
    s = re.sub(r'｛([^｝]*)｝', lambda m: '{' + m.group(1).translate({k + 0xFEE0: k for k in range(0x21, 0x7F)}) + '}', s)
    sys.path.insert(0, os.path.join(ROOT, '..', 'smt2-kr-patch', 'tools')); import kpunct
    return kpunct.fix(s)        # 우리 부호 규칙: 한국식 말줄임 «…»·표준 목록 부호 뒤 공백 1칸 삭제(하스피 11-29, 1·2편 공용)


def is_kanji(ch): return '一' <= ch <= '鿿' or ch in '々㈱'


def korean_pool(cm):
    """한글로 덮을 칸(번호) — 원래 한자 칸 237~1554, 아이콘 1418~1451 제외"""
    return [c for c in range(237, 1555) if c in cm and is_kanji(cm[c]) and not 1418 <= c <= 1451]


class Codec:
    def __init__(self, texts, cm):
        self.cm = cm; self.rev = {}
        for c in sorted(cm):
            self.rev.setdefault(cm[c], c)
        self.rev['　'] = 47
        import josa1
        texts = [self.josa_marks(t) for t in texts]
        freq = collections.Counter(ch for t in texts for ch in HANGUL.findall(t))
        for y, n in josa1.JOSA:                                   # 조사 바꿀 음절은 늘 있어야 함
            for ch in (y, n):
                if ch: freq[ch] += 0
        # 글꼴에 없는 부호(，♡‘ 등) = 빈 칸에 새로 그림(갈무리11) — 토큰·표식 빼고 셈
        extra = collections.Counter(ch for t in texts for ch in TOK.sub('', t) if not HANGUL.match(ch) and ch not in self.rev and not 0xE000 <= ord(ch) < 0xE005)
        pool = korean_pool(cm)
        # 받침 종류별 구간: [없음][있음][ㄹ] 순서로 이어 배정 → 조사 훅이 번호 구간으로 판정
        cls = {0: [], 1: [], 2: []}
        for ch in sorted(freq, key=lambda c: (-freq[c], c)): cls[josa1.batchim(ch)].append(ch)
        order = cls[0] + cls[1] + cls[2]
        need = len(order) + len(extra) + 5
        if need > len(pool): raise SystemExit(f'⛔ 음절+부호+표식 {need} > 칸 {len(pool)}')
        self.slot = dict(zip(order, pool))
        n0, n1 = len(cls[0]), len(cls[1])
        self.A = (pool[0], pool[n0], pool[n0 + n1], pool[len(order)])   # 구간 경계(번호) — 구간 안 빈 번호는 기호 칸이라 무관
        rest = pool[len(order):]
        for ch, c in zip(sorted(extra), rest): self.slot[ch] = c
        self.mark = rest[len(extra)]
        assert rest[len(extra):len(extra) + 5] == list(range(self.mark, self.mark + 5)), '표식 5칸이 이어지지 않음'
        self.used_pool = len(pool); self.extra = sorted(extra)
        for ch, c in self.slot.items(): self.rev[ch] = c
        self.covered = set(self.slot.values()) | set(range(self.mark, self.mark + 5))
        # 조사 표: 표식 k × 깃발(0 없음·1 있음·2 ㄹ) → 번호(0 = 지움)
        self.jt = []
        for y, n in josa1.JOSA:
            for f in (0, 1, 2):
                ch = n if f == 0 else ('' if (y == '으' and f == 2) else y)
                self.jt.append(self.slot[ch] if ch else 0)
    @staticmethod
    def josa_marks(s):
        """번역문의 «은（는）» 등 → 표식 글자(U+E000~E004). (으)로 → E004+로"""
        import josa1
        s = re.sub('([은는이가을를과와])（([은는이가을를과와])）', lambda m: chr(0xE000 + josa1.JOSA_TEXT[(m.group(1), m.group(2))]) if (m.group(1), m.group(2)) in josa1.JOSA_TEXT else m.group(0), s)
        return s.replace('（으）', chr(0xE004))
    def encode(self, s):
        s = self.josa_marks(s); out = []; k = 0
        for m in ARGTOK.finditer(s):
            out += [self.char(c) for c in s[k:m.start()]]; tok = m.group(0)
            if m.group(1):                     # 인자 받는 토큰({816} 사전·{801} 멈춤·{820}~{823} 이름 번호): 인자 = 원문 글자 «번호» 그대로(화면에 안 찍힘)
                out.append(int(m.group(1), 16)); c = self.rev.get(m.group(2))
                if c is None: raise ValueError(f'인자 글자 {m.group(2)!r} 번호 없음')
                out.append(c)
            else:
                t = tok[1:-1]; out.append(int(t[2:], 16) if t.startswith('G:') else int(t, 16))
            k = m.end()
        out += [self.char(c) for c in s[k:]]
        return out
    def char(self, ch):
        if 0xE000 <= ord(ch) < 0xE005: return self.mark + ord(ch) - 0xE000
        c = self.rev.get(ch)
        if c is None: raise ValueError(f'표에 없는 글자 {ch!r}')
        if c in self.covered and ch not in self.slot: raise ValueError(f'한글이 덮은 칸의 글자 {ch!r}')
        return c


# ── 형식별 다시 쓰기 ────────────────────────────────────────────
def rel_of(val, starts):
    j = bisect.bisect_left(starts, val)
    best = None
    for st in starts[max(0, j - 1):j + 2]:
        r = val - st
        if -1 <= r <= 1 and (best is None or abs(r) < abs(best[1])): best = (st, r)
    return best


def rebuild_sc02(f, new_msgs):
    """new_msgs: {원래 시작(u16): 새 코드 목록}. 표의 각 값 = (가장 가까운 문장 시작, 차이 −1/0/+1) 유지."""
    sc = T.SC02(f); h = sc.h; starts = [o for o, m in sc.msgs]
    text = []; newstart = {}
    u = list(struct.unpack_from('<%dH' % sc.textlen, f, h[5]))
    # 문장 사이 0 개수 보존: 원래 문장 시작 순서대로 다시 깔기
    p = 0; prev_end = 0
    for o, m in sc.msgs:
        text += u[prev_end:o]                         # 앞 0 들(원래 간격)
        newstart[o] = len(text); codes = new_msgs.get(o, m)
        text += codes; prev_end = o + len(m)
    text += u[prev_end:]                              # 꼬리(0 채움)
    tab = list(sc.tab)
    for k in range(1, len(tab)):
        st, r = rel_of(tab[k], starts) or (None, None)
        if st is None: raise ValueError(f'표 값 {tab[k]} 의 문장 못 찾음')
        tab[k] = newstart[st] + r
    out = bytearray(f[:h[4]]) + b''.join(struct.pack('<H', x) for x in tab)
    assert len(out) == h[5]
    out += b''.join(struct.pack('<H', x) for x in text)
    if len(out) % 2048: out += bytes(2048 - len(out) % 2048)
    return bytes(out)


def relay_text(u, t0, t1, new_by_ptr, share=False):
    """u[t0:t1] 문장 영역을 원래 순서·0 간격 그대로 다시 깔기(표가 안 가리키는 문장도 보존). → (새 영역, {원래 시작: 새 시작})
    share=True: 번역 문장이 앞에 이미 깐 문장과 같거나 그 꼬리(접미)면 새로 깔지 않고 그 자리를 가리킴(끝 0 도 공유) — 9번 구획 넘침 줄이기(2026-11-30)"""
    seg = list(u[t0:t1]); out = []; newpos = {}; k = 0; done = []
    while k < len(seg):
        if seg[k] == 0: newpos[t0 + k] = t0 + len(out); out.append(0); k += 1; continue
        e = k
        while e < len(seg) and seg[e]: e += 1
        p = t0 + k; c = new_by_ptr.get(p, seg[k:e])
        if share and p in new_by_ptr and e < len(seg):
            hit = next((q + n - len(c) for q, n, t in done if n >= len(c) and t[n - len(c):] == tuple(c)), None)
            if hit is not None:
                newpos[p] = hit; newpos[t0 + e] = hit + len(c); k = e + 1; continue
        newpos[p] = t0 + len(out); out += c; k = e
        if share and e < len(seg): done.append((t0 + len(out) - len(c), len(c), tuple(c)))
    return out, newpos


def map_pos(p, newpos, u, t0):
    """문장 중간을 가리키는 값 = (그 문장 시작 + 차이). 바뀐 문장이 그보다 짧으면 오류."""
    if p in newpos: return newpos[p]
    st = p
    while st > t0 and u[st - 1]: st -= 1
    if st not in newpos: raise ValueError(f'위치 {p} 못 맞춤')
    return newpos[st] + (p - st)


def rebuild_tab_a(u, at, new_by_ptr, region_end=None, share=False):
    """문장표: 머리 길이 n(u16/u32) · 둘째 문장부터 위치 · 문장 #0 = at+n (= 기준). 문장 영역 = 기준 ~ region_end(기본 파일 끝)."""
    ent, hw = X.tab_a(u, at)
    n = u[at] if hw == 1 else u[at] | (u[at + 1] << 16)
    base = at + n; t1 = len(u) if region_end is None else region_end
    body, newpos = relay_text(u, base, t1, new_by_ptr, share)
    head = list(u[at:base])
    for k, p in ent[1:]: head[hw + k - 1] = map_pos(p, newpos, u, base) - base
    while body and body[-1] == 0 and len(head) + len(body) > t1 - at: body.pop()   # 꼬리 0 만 줄임
    return head + body


def rebuild_tab_b(u, new_by_ptr):
    h = u[0] | (u[1] << 16); offs = [0] + list(u[2:h])
    body, newpos = relay_text(u, h, len(u), new_by_ptr)
    head = list(u[:h])
    for k, o in enumerate(offs[1:], 1): head[1 + k] = map_pos(h + o, newpos, u, h) - h
    return head + body


# ── 전체 ──────────────────────────────────────────────────────
def load_ko(fake=False):
    rep = {}
    for l in open(os.path.join(ROOT, 'work', 'tr', 'locs.tsv'), encoding='utf-8').read().splitlines():
        a, b = l.split('\t'); rep[a] = b
    jp = {}; ko = {}
    for l in open(os.path.join(ROOT, 'work', 'tr', 'all.tsv'), encoding='utf-8').read().splitlines()[1:]:
        p = l.split('\t'); jp[p[1]] = p[2]
    import glob
    for f in [os.path.join(ROOT, 'work', 'tr', 'ko_merged.tsv')]:          # 검수·병합 결과(tools/review1.py ← my files/번역, 2026-11-30)
        for l in open(f, encoding='utf-8').read().splitlines()[1:]:
            p = l.split('\t')
            if len(p) >= 4 and p[3].strip(): ko[p[1]] = p[3]
    # 추출기가 놓친 짧은 UI 문자열(번호 9xxxx) — 이름 입력판 메뉴 등(2026-11-30 하스피 «이름깨짐»: 한자 칸이 한글로 덮여 英数字→英쇄字)
    zf = os.path.join(ROOT, 'work', 'review', 'zone_overrides.tsv')        # 설명 구획 위치별 8칸 판(review1, 2026-11-30)
    for l in open(os.path.join(ROOT, 'work', 'review', 'extra_rows.tsv'), encoding='utf-8').read().splitlines()[1:] + \
             (open(zf, encoding='utf-8').read().splitlines()[1:] if os.path.exists(zf) else []):
        p = l.split('	')
        if len(p) >= 4: rep[p[1]] = p[1]; jp[p[1]] = p[2]; ko[p[1]] = p[3]
    sys.path.insert(0, os.path.join(ROOT, '..', 'smt2-kr-patch', 'tools')); import glossary as GL
    glog = []
    for loc, s in jp.items():                                  # 데빌 서머너·소울 해커즈 용어 그대로(하스피 11-29)
        g, changed = GL.apply(s, ko.get(loc, ''))
        if changed: glog.append((loc, s, ko.get(loc, ''), g)); ko[loc] = g
    with open(os.path.join(ROOT, 'work', 'tr', 'glossary_applied.tsv'), 'w', encoding='utf-8', newline=chr(10)) as f:
        f.write(chr(9).join(['위치', 'JP', '원래 KO', '용어집 KO']) + chr(10))
        for r in glog: f.write(chr(9).join(r) + chr(10))
    print('용어집 적용', len(glog))
    if fake:
        corp = ''.join(c for c in open(os.path.join(ROOT, '..', 'smt2-kr-patch', 'work', 'tr', 'corpus_ds.txt'), encoding='utf-8').read() if HANGUL.match(c) or c in '　.,!?…')
        pos = 0
        for loc, s in jp.items():
            if loc in ko or loc[0] in 'OX': continue                     # 제자리 항목은 가짜로 안 채움(예산 시험은 따로)
            parts = TOK.split(s); toks = TOK.findall(s); out = ''
            for i, pp in enumerate(parts):
                n = len(pp); a = pos % (len(corp) - n - 1); pos = a + n; out += corp[a:a + n] + (toks[i] if i < len(toks) else '')
            ko[loc] = out
    return rep, jp, ko


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    fake = '--fake' in sys.argv
    rep, jp, ko = load_ko(fake)
    cm = T.charmap()
    errs = []; kon = {}
    for loc, s in ko.items():
        s2 = normalize(s)
        # 토큰: {816}+글자(사전 낱말)는 원문에 있는 것만(풀어 써도 됨) · {800} 줄바꿈은 원문보다 많아도 됨(쪽당 4줄 — review1) · 나머지는 같아야
        ja, kb = re.findall(r'\{816\}.', jp[loc]), re.findall(r'\{816\}.', s2)
        a = collections.Counter(t for t in TOK.findall(re.sub(r'\{816\}.', '', jp[loc])) if t != '{800}')
        b = collections.Counter(t for t in TOK.findall(re.sub(r'\{816\}.', '', s2)) if t != '{800}')
        if a != b or set(kb) - set(ja): errs.append(f'{loc} 제어 토큰 다름 {dict(a)} / {dict(b)} · 816 {set(kb) - set(ja)}'); continue
        kon[loc] = s2
    C = Codec(list(kon.values()), cm)
    # 이름 입력 자모 조합(하스피 11-30 «고정 음절»): 남는 칸 = 자모 40 + 이름 음절 — Codec 입력에 고정 글자 더해 다시
    import namein1
    syl = {ch for ch in C.slot if '가' <= ch <= '힣'}
    room = C.used_pool - len(C.slot) - 5
    for r_ in range(room, room - 40, -1):                      # 조사 표식 5칸이 이어져야 해서 꽉 채우면 안 될 수 있음 → 줄여 가며
        pin, left = namein1.pin_text(syl, r_)
        try: C = Codec(list(kon.values()) + [pin], cm); break
        except AssertionError: continue
    print(f'이름 입력 고정 글자: 자모 40 + 이름 음절 {len(pin) - 40} (남는 칸 {room}, 못 넣은 이름 음절 {len(left)})')
    enc = {}
    for loc, s in kon.items():
        try: enc[loc] = C.encode(s)
        except ValueError as e: errs.append(f'{loc} {e}')
    print(f'번역 {len(ko)}줄 · 음절 {len(C.slot) - len(C.extra)} + 새 부호 {C.extra} / 한글 칸 {C.used_pool} · 오류 {len(errs)}')
    for e in errs[:20]: print('  ⛔', e)
    # 위치별 새 코드: 대표 위치의 번역을 같은 JP 모든 위치에
    new = {loc: enc[r] for loc, r in rep.items() if r in enc}
    # 9번 둘째 구획(T9b) 은 자리가 고정 → 사전(T9a = 슬롯 0) 낱말을 {816}X(2칸)로 끼워 줄임 — 원문도 같은 방식(설명·전투 문장에 {816} 다수)
    #   3글자 이상·제어 토큰 없는 낱말만 · 바로 뒤가 조사 표시 «(»면 안 함(조사 훅이 앞 글자 받침을 봄) · 화면 결과는 같음
    dic = {}
    for loc, r in rep.items():
        if loc.startswith('T9a:') and r in kon:
            w = kon[r]
            k9 = int(loc.split(':')[1]) - 1                     # ★T9a 위치 k = 사전 번호 k−1 (위치 0 = 머리 칸) — 2026-11-30 실기 «디아 = 회복한다 조금 회복한다» 하나 밀림 버그
            if '{' not in w and len(w) >= 3 and k9 >= 0: dic.setdefault(k9, w)
    arg = {k: cm[k] for k in dic if k in cm and C.rev.get(cm[k]) == k}
    words = sorted(((w, k) for k, w in dic.items() if k in arg), key=lambda x: -len(x[0]))
    def squeeze(t):
        parts = re.split(r'(\{[^}]*\}.?)', t)            # 토큰(인자 포함)은 그대로
        for i in range(0, len(parts), 2):
            for w, k in words:
                parts[i] = re.sub(re.escape(w) + r'(?![（(])', '\x00' + str(k) + '\x01', parts[i])
            parts[i] = re.sub(r'\x00(\d+)\x01', lambda m: '{816}' + arg[int(m.group(1))], parts[i])
        return ''.join(parts)
    sq = 0
    for loc, r in rep.items():
        if loc.startswith('T9b:') and r in kon and '{816}' in jp.get(r, ''):   # ★원문에 {816} 있는 문장만 — 설정 화면 등은 {816} 을 안 펼치고 찍음(«메시지»→«き», 2026-11-30)
            t = squeeze(kon[r])
            if t != kon[r]:
                try: c2 = C.encode(t)
                except ValueError: continue
                if len(c2) < len(enc[r]): sq += len(enc[r]) - len(c2); new[loc] = c2
    print('9번 사전 끼우기 줄인 칸(위치 합)', sq)
    D, v = T.datafiles(); files = {}
    for i in range(48, 89):
        f = D[v[i]:v[i + 1]]
        if f[:4] != b'SC02': continue
        nm = {int(l.split(':')[1]): c for l, c in new.items() if l.startswith(f'S{i}:')}
        if nm: files[i] = rebuild_sc02(f, nm)
    for i in X.TAB_A + X.TAB_B:
        f = D[v[i]:v[i + 1]]; u = list(struct.unpack_from('<%dH' % (len(f) // 2), f))
        tag = 'T' if i in X.TAB_A else 'U'
        if tag == 'T':
            ent, hw = X.tab_a(u, 0); m = {p: new[f'T{i}:{k}'] for k, p in ent if f'T{i}:{k}' in new}
            if not m: continue
            nu = rebuild_tab_a(u, 0, m)
        else:
            h = u[0] | (u[1] << 16); offs = [0] + u[2:h]; m = {h + o: new[f'U{i}:{k}'] for k, o in enumerate(offs) if f'U{i}:{k}' in new}
            if not m: continue
            nu = rebuild_tab_b(u, m)
        b = b''.join(struct.pack('<H', x) for x in nu)
        if len(b) % 2048: b += bytes(2048 - len(b) % 2048)
        files[i] = b
    # 9번 두 구획(제자리 — 구획 크기 안)
    f = D[v[9]:v[10]]; u = list(struct.unpack_from('<%dH' % (len(f) // 2), f)); nu = list(u); grew = []
    for tag, at, end in (('T9a', 0x10 // 2, 0xA24 // 2), ('T9b', 0xA24 // 2, 0x5820 // 2)):
        ent, hw = X.tab_a(u, at); m = {p: new[f'{tag}:{k}'] for k, p in ent if f'{tag}:{k}' in new}
        if not m: continue
        seg = rebuild_tab_a(u, at, m, end, share=True)
        if at + len(seg) > end: grew.append((tag, at + len(seg) - end)); continue
        nu[at:at + len(seg)] = seg; nu[at + len(seg):end] = [0] * (end - at - len(seg))
    if nu != u: files[9] = b''.join(struct.pack('<H', x) for x in nu)
    print('9번 넘침', grew)
    # 검산: 다시 쓴 파일을 다시 읽어 위치별 코드가 의도와 같은지
    bad = 0
    for i, b in files.items():
        if i == 9:
            uu = struct.unpack_from('<%dH' % (len(b) // 2), b)
            for tag, at in (('T9a', 8), ('T9b', 0xA24 // 2)):
                ent, hw = X.tab_a(uu, at)
                for k, p in ent:
                    want = new.get(f'{tag}:{k}')
                    if want is not None and X.read_str(uu, p) != want: bad += 1; print('  9번 다름', tag, k)
        elif b[:4] == b'SC02':
            sc = T.SC02(b); old = T.SC02(D[v[i]:v[i + 1]])
            got = [m for o, m in sc.msgs]; want = [new.get(f'S{i}:{o}', m) for o, m in old.msgs]
            if got != want: bad += 1; print('  SC02 다름', i)
            # 표 관계 유지
            for k in range(1, len(sc.tab)):
                r0 = rel_of(old.tab[k], [o for o, m in old.msgs])          # 기대값 = 같은 번째 문장의 새 시작 + 같은 차이(짧은 문장 뒤 0 은 양쪽 거리가 같아 rel_of 로는 모호)
                if r0 is None or sc.tab[k] != sc.msgs[[o for o, m in old.msgs].index(r0[0])][0] + r0[1]: bad += 1; print('  SC02 표 관계', i, k, r0, sc.tab[k])
        else:
            uu = struct.unpack_from('<%dH' % (len(b) // 2), b)
            if i in X.TAB_A:
                ent, hw = X.tab_a(uu, 0)
                for k, p in ent:
                    want = new.get(f'T{i}:{k}')
                    if want is not None and X.read_str(uu, p) != want: bad += 1; print('  표 다름', i, k) if bad < 4 else None
            else:
                h = uu[0] | (uu[1] << 16)
                for k, o in enumerate([0] + list(uu[2:h])):
                    want = new.get(f'U{i}:{k}')
                    if want is not None and X.read_str(uu, h + o) != want: bad += 1; print('  U 다름', i, k)
    print('검산', '통과' if not bad else f'⛔ {bad}')
    sizes = [(i, len(D[v[i]:v[i + 1]]), len(b)) for i, b in sorted(files.items())]
    grow = sum(b - a for i, a, b in sizes)
    print(f'다시 쓴 파일 {len(files)}개 · DATA 늘어남 {grow} B · 커진 파일 {[(i, a, b) for i, a, b in sizes if b > a][:12]}')
    exe, data, aerr = assemble(C, files, new)
    for e in aerr[:20]: print('  ⛔', e)
    print(f'조립: 실행 파일 {len(exe)} B · DATA {len(data)} B (원본 {33153024}, {"제자리" if len(data) <= 33153024 else "이미지 끝으로"}) · 조립 오류 {len(aerr)}')
    return C, files, new, errs, exe, data, aerr



# ── 조립: 실행 파일·오버레이 제자리 · 글꼴 · DATA ─────────────────────
EXE_BASE = 0x80010000
FW2ASCII = {chr(c + 0xFEE0): chr(c) for c in range(0x21, 0x7F)}


IMM_CHARS = [(4, 0x69A8, '力', '힘'), (4, 0x69B4, '知', '지'), (4, 0x69C0, '魔', '마'), (4, 0x69CC, '体', '체'), (4, 0x69D8, '速', '속'), (4, 0x69E4, '運', '운')]


def inplace(buf, off, orig_len, codes, what):
    """u16 문장을 원래 길이(글자 수) 안에 제자리로 — 남는 칸 0. 넘치면 오류."""
    if len(codes) > orig_len: raise ValueError(f'{what} 넘침 {len(codes)} > {orig_len}')
    struct.pack_into('<%dH' % orig_len, buf, off, *(codes + [0] * (orig_len - len(codes))))


X_FREE = []          # (남는 바이트, 시작 주소) — 다시 깔고 남은 구역 꼬리(이름 입력 훅·표 자리, 2026-11-30)


def repack_x(exe, E0, new, log=None):
    """exe(bytearray, 파일 바이트) 의 X 문자열을 다시 깐다 → 오류 목록. 모든 X(번역 안 된 것도) 를 대상으로."""
    sys.path.insert(0, os.path.join(ROOT, '..', 'smt2-kr-patch', 'tools')); import exepatch as XP2
    rows = [l.split('\t') for l in open(os.path.join(ROOT, 'work', 'tr', 'all.tsv'), encoding='utf-8').read().splitlines()[1:]]
    addrs = {int(p[1][1:], 16) for p in rows if p[1].startswith('X')}
    # 추출기가 놓친 실행 파일 문자열(extra_rows X, 2026-11-30 실기 «레벨이 올랐다·남은 포인트 원문») — 포인터 없으면 제자리 고정
    extra = {int(p[1][1:], 16) for p in (l.split('	') for l in open(os.path.join(ROOT, 'work', 'review', 'extra_rows.tsv'), encoding='utf-8').read().splitlines()[1:]) if len(p) >= 4 and p[1].startswith('X')}
    addrs = sorted(addrs | extra)
    def ln(a):
        o = a - EXE_BASE + 0x800; n = 0
        while struct.unpack_from('<H', E0, o + 2 * n)[0]: n += 1
        return n
    old = {a: [struct.unpack_from('<H', E0, a - EXE_BASE + 0x800 + 2 * k)[0] for k in range(ln(a))] for a in addrs}
    codes = {a: new.get(f'X{a:08X}', old[a]) for a in addrs}
    # 참조: 4바이트 정렬 워드 = 주소 · lui/addiu 짝
    W = struct.unpack_from('<%dI' % ((len(E0) - 0x800) // 4), E0, 0x800)
    wref = collections.defaultdict(list)
    for k, w in enumerate(W):
        if w in old: wref[w].append(EXE_BASE + 4 * k)
    by_t, by_l = XP2.lui_pairs(XP2.Exe(bytearray(E0)))
    pinned = {a for a in addrs if by_t.get(a)} | {a for a in extra if not wref[a]}
    errs = []
    # 고정: 제자리
    for a in pinned:
        if len(codes[a]) > len(old[a]): errs.append(f'X{a:08X} 코드 참조라 제자리인데 넘침 {len(codes[a])} > {len(old[a])}')
    # 구역: 옮길 수 있는 문자열 칸 [a, a+2n+2) 을 맞붙은 것끼리 합침
    spans = sorted((a, a + 2 * len(old[a]) + 2) for a in addrs if a not in pinned)
    regs = []
    for s, e in spans:
        if regs and s <= regs[-1][1] + 2 and not any(E0[regs[-1][1] - EXE_BASE + 0x800:s - EXE_BASE + 0x800]):
            regs[-1][1] = max(regs[-1][1], e)
        else: regs.append([s, e])
    place = {}; ri = 0; cur = regs[0][0] if regs else 0
    for a in sorted(a for a in addrs if a not in pinned):
        need = 2 * len(codes[a]) + 2
        while ri < len(regs) and cur + need > regs[ri][1]:
            ri += 1; cur = regs[ri][0] if ri < len(regs) else 0
        if ri >= len(regs): errs.append(f'X 다시 깔기 자리 모자람: X{a:08X} 부터'); break
        place[a] = cur; cur += need
    if errs: return errs
    for s, e in regs: exe[s - EXE_BASE + 0x800:e - EXE_BASE + 0x800] = bytes(e - s)
    for a in pinned:
        o = a - EXE_BASE + 0x800; c = codes[a]
        struct.pack_into('<%dH' % len(old[a]), exe, o, *(c + [0] * (len(old[a]) - len(c))))
    for a, na in place.items():
        o = na - EXE_BASE + 0x800; c = codes[a]
        struct.pack_into('<%dH' % (len(c) + 1), exe, o, *(c + [0]))
        for wa in wref[a]: struct.pack_into('<I', exe, wa - EXE_BASE + 0x800, na)
    used = {}
    for a, na in place.items():
        for r_ in regs:
            if r_[0] <= na < r_[1]: used[tuple(r_)] = max(used.get(tuple(r_), r_[0]), na + 2 * len(codes[a]) + 2)
    X_FREE[:] = sorted(((e - used.get((s, e), s), used.get((s, e), s)) for s, e in regs), reverse=True)
    print(f'X 다시 깔기: {len(place)}개(구역 {len(regs)}) · 제자리 고정 {len(pinned)} · 포인터 고침 {sum(len(wref[a]) for a in place)} · 남는 자리 합 {sum(f for f, a in X_FREE)} B (큰 것 {[(f, hex(a)) for f, a in X_FREE[:4]]})')
    return errs


def assemble(C, files, new):
    import font1, datapack
    E0 = open(os.path.join(ROOT, 'work', 'SLPS_031.70'), 'rb').read(); exe = bytearray(E0)
    D, v = T.datafiles(); errs = []
    # 실행 파일 X — 다시 깔기(2026-11-30): 32비트 포인터로만 참조되는 문자열은 원래 문자열 구역(맞붙은 것 합침)에 차례로 다시 깔고 포인터 고침,
    #   코드(lui/addiu)로도 참조되는 것은 제자리 고정(넘치면 오류)
    errs += repack_x(exe, E0, new)
    # 오버레이 O (DATA 파일 안)
    for loc, codes in new.items():
        if loc[0] != 'O': continue
        i, off = loc[1:].split(':'); i = int(i); off = int(off, 16)
        b = bytearray(files.get(i, D[v[i]:v[i + 1]])); n = 0
        while struct.unpack_from('<H', b, off + 2 * n)[0]: n += 1
        try: inplace(b, off, n, codes, loc); files[i] = bytes(b)
        except ValueError as e: errs.append(str(e))
    # 오버레이 코드 즉시값 글자(상점 능력치 한 글자 라벨 力知魔体速運 = DATA 4 «addiu v0,zero,글자»; 2026-11-30 하스피 «한글자짜리 능력치»)
    for i, off, jpch, ko in IMM_CHARS:
        b = bytearray(files.get(i, D[v[i]:v[i + 1]])); w = struct.unpack_from('<I', b, off)[0]
        if (w >> 16) != 0x2402 or T.charmap().get(w & 0xFFFF) != jpch: errs.append(f'즉시값 {i}:{off:X} 원문 다름 {w:08X}'); continue
        c = C.rev.get(ko)
        if c is None: errs.append(f'즉시값 {i}:{off:X} 글꼴에 없는 {ko}'); continue
        struct.pack_into('<I', b, off, (w & 0xFFFF0000) | c); files[i] = bytes(b)
    # 이름 입력 자모 조합(DATA 6 훅·표, DATA 24 자모 글자판)
    import namein1
    files[6], nsyl = namein1.patch_data6(files.get(6, D[v[6]:v[7]]), C)
    files[24] = namein1.board(D[v[24]:v[25]], C)
    print(f'이름 입력: DATA 6 {len(files[6])} B (조합 표 음절 {nsyl}) · DATA 24 자모판')
    os.makedirs(os.path.join(ROOT, 'work', 'build'), exist_ok=True)
    open(os.path.join(ROOT, 'work', 'build', 'data6.bin'), 'wb').write(files[6]); open(os.path.join(ROOT, 'work', 'build', 'data24.bin'), 'wb').write(files[24])
    import json; json.dump({ch: c for ch, c in C.slot.items()}, open(os.path.join(ROOT, 'work', 'build', 'slot.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    # 글꼴 (DATA 10)
    F = font1.Font(D[v[10]:v[11]])
    for ch, code in C.slot.items():
        F.put(code, font1.glyph(FW2ASCII.get(ch, ch)))
    fp = F.packed()
    if len(fp) > v[11] - v[10]: errs.append(f'글꼴 압축 {len(fp)} > 칸 {v[11] - v[10]} (DATA 다시 깔기로 늘어남)')
    files[10] = fp + bytes((-len(fp)) % 2048)
    # 조사 훅(작은 글꼴 함수 자리) + 표식 글자 그림(대체 = 받침 있는 꼴)
    import josa1
    for k, ch in enumerate('은이을과으'): F.put(C.mark + k, font1.glyph(ch))
    import kpunct                                    # 한국식 말줄임: «…»(207) = 원본 «．»(225) 점을 바닥선에 셋 (하스피 11-29)
    F.put(207, kpunct.ellipsis_glyph(F.get(225)))
    files[10] = F.packed(); files[10] += bytes((-len(files[10])) % 2048)
    exe, nb = josa1.install(bytes(exe), C.mark, C.A, C.jt); exe = bytearray(exe)
    # 타이틀 로고 (DATA 37, 하스피 v4 승인 11-29)
    import title1
    files[37] = title1.data37(D[v[37]:v[38]])
    # DATA 다시 깔기
    allf = datapack.split(D, datapack.toc(E0))
    for i, b in files.items(): allf[i] = b
    data, t = datapack.rebuild(allf)
    exe = bytearray(datapack.patch_toc(bytes(exe), t))
    return bytes(exe), data, errs


if __name__ == '__main__':
    r = main()
    if '--write' in sys.argv or '--install' in sys.argv:          # 디스크 이미지: work/build/smt1_kr.bin (+ --install = F: 원래 트랙 덮어쓰기)
        import img1, hashlib, shutil
        C, files, new, errs, exe, data, aerr = r
        if errs or aerr: sys.exit('⛔ 오류가 있어 이미지 안 만듦')
        img, lba = img1.build_image(exe, data)
        out = os.path.join(ROOT, 'work', 'build', 'smt1_kr.bin'); os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, 'wb').write(img); print('결과', out, len(img), hashlib.md5(img).hexdigest(), 'DATA LBA', lba)
        if '--install' in sys.argv:
            shutil.copyfile(out, img1.DST_F); print('설치', img1.DST_F, hashlib.md5(open(img1.DST_F, 'rb').read()).hexdigest())
