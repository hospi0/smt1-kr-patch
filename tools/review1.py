# -*- coding: utf-8 -*-
r"""1편 번역 검수·병합 (2026-11-30, 하스피 «앞서 말한 규칙대로 병합» — 말투·토큰·인물·용어(DS·SH)·줄 폭)
입력 my files/번역/smt1_*.tsv(읽기만) + work/review/manual*.tsv(손 수정, 번호	KO)
★{816}+글자 = DATA 25 사전 문자열 끼우기(0x80069850 → 0x8004B794, 자원 슬롯 0 = DATA 25 / 9번 +16 사본).
  · KO 에 {816}X 를 남기면 번역된 사전 낱말(T25:번호)로 펼쳐짐 — 정상.
  · 번역자가 {816}X 를 지우고 낱말을 풀어 쓴 것도 화면 결과가 같아 허용(빌더 토큰 검사에서 {816}X 는 «원문에 있는 것만» 확인).
  · {816}さ(11번 = «・・・» 점 셋) → 우리 규칙 한국식 «…» 한 칸.
줄 폭: 대사(S) 줄 내용 21칸(원문 최대 21, 자동 줄바꿈 흔적 없음) — 넘치면 같은 쪽({805} 사이) 안에서 {800} 위치만 옮김.
출력 work/tr/ko_merged.tsv(빌더 입력) · work/review/changes.tsv · report.tsv
  python tools/review1.py"""
import os, re, sys, glob, collections
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, '..', 'smt2-kr-patch', 'tools'))
import kpunct
import glossary as GL
RV = os.path.join(ROOT, 'work', 'review')
TOK = re.compile(r'\{816\}.|\{[^}]*\}')
LINE = 21
MAXL = 4                                     # 쪽({805} 사이) 최대 줄 수 = 원문 최대 4
NAMEW = {'{80B}': 8, '{80C}': 8, '{80D}': 8, '{80E}': 8, '{80F}': 8}       # 이름·아이템 끼우기(최대 폭 가정)


def load():
    rows = {}
    for f in sorted(glob.glob(os.path.join(ROOT, 'my files', '번역', 'smt1_*.tsv'))):
        for ln in open(f, encoding='utf-8-sig').read().splitlines()[1:]:
            p = (ln.split('\t') + [''] * 4)[:4]; rows[p[0]] = p
    return rows


def load_manual():
    m = {}
    for f in sorted(glob.glob(os.path.join(RV, 'manual*.tsv'))):
        for ln in open(f, encoding='utf-8').read().splitlines():
            if ln and not ln.startswith('#'): i, ko = ln.split('\t', 1); m[i] = ko
    return m


def dict_widths(rows):
    """T25:번호 → 번역된 사전 낱말 폭(없으면 원문 폭)"""
    out = {}
    for p in rows.values():
        if p[1].startswith('T25:'):
            k = int(p[1].split(':')[1]); s = p[3] or p[2]
            out[k] = len(TOK.sub('', s))
    return out


def width(seg, dw, cm_inv):
    w = 0
    for m in re.split(r'(\{816\}.|\{801\}.|\{[^}]*\})', seg):      # {801}+인자(멈춤)는 0칸
        if not m: continue
        if m.startswith('{816}') and len(m) > 5: w += dw.get(cm_inv.get(m[5], -1), 4)
        elif m.startswith('{'): w += NAMEW.get(m, 0)
        else: w += len(re.sub(r'([은는이가을를과와])[（(]([은는이가을를과와])[）)]|[（(]으[）)]', 'J', m))   # 조사 짝 = 화면 1칸(반각 괄호도)
    return w


def rewrap(page, dw, cm_inv, n=None):
    """한 쪽({805} 사이)의 줄({800})을 n 줄로 다시 흘림 — 띄어쓰기 자리에서만, 줄마다 ≤ LINE"""
    lines = page.split('{800}'); n = n or len(lines)
    words = [w for w in re.split(r'[ 　]', '　'.join(l.strip(' 　') for l in lines)) if w]   # 반각·전각 띄어쓰기 모두
    W = len(words)
    if W < n: return None
    def join(ws):
        r = ''
        for x in ws: r += ('' if not r or (r[-1] in kpunct.PUNCT and r[-1] != '}') else '　') + x
        return r
    INF = 10 ** 9; best = [[INF] * (W + 1) for _ in range(n + 1)]; prv = [[None] * (W + 1) for _ in range(n + 1)]; best[0][0] = 0
    for k in range(1, n + 1):
        for j in range(1, W + 1):
            for i in range(k - 1, j):
                if best[k - 1][i] >= INF: continue
                w = width(join(words[i:j]), dw, cm_inv)
                if w > LINE: continue
                c = best[k - 1][i] + (LINE - w) ** 2
                if c < best[k][j]: best[k][j] = c; prv[k][j] = i
    if best[n][W] >= INF: return None
    out = []; j = W
    for k in range(n, 0, -1): i = prv[k][j]; out.append(join(words[i:j])); j = i
    return '{800}'.join(out[::-1])


# ── qa12 뒤 추가 (2026-11-30, 하스피 «둘다 처리해») ────────────────────────────
JOSA_SET = [('을', '를'), ('이', '가'), ('은', '는'), ('과', '와')]


def _bat(ch):
    if not '가' <= ch <= '힣': return None
    f = (ord(ch) - 0xAC00) % 28; return 0 if f == 0 else (2 if f == 8 else 1)


def fix_dict_josa(ko, dko):
    """{816}X(사전 낱말) 바로 뒤 조사를 낱말 끝 받침에 맞춤 · 낱말이 이미 같은 조사로 끝나면(HP를+를) 뒤 조사를 지움.
    조사 뒤가 한글이면(낱말 일부일 수 있음) 건드리지 않음. dko = {X: 사전 한글}"""
    def rep(m):
        x, j = m.group(1), m.group(2); w = TOK.sub('', dko.get(x, '')).rstrip(' 　')
        if not w: return m.group(0)
        last = w[-1]
        for a, b in JOSA_SET:
            if j in (a, b):
                if last in (a, b): return '{816}' + x                        # 겹친 조사
                bt = _bat(last)
                if bt is None: return m.group(0)
                return '{816}' + x + (b if bt == 0 else a)
        if j in ('로', '으로'):
            if last in ('로',): return '{816}' + x
            bt = _bat(last)
            if bt is None: return m.group(0)
            return '{816}' + x + ('로' if bt in (0, 2) else '으로')
        return m.group(0)
    return re.sub(r'\{816\}(.)(으로|로|[을를이가은는과와])(?![가-힣(（])', rep, ko)


TRIM_WRAP = False                            # 설명문 창 경계 띄어쓰기 지우기(끔 — 두 창이 같은 문장)
DESC = re.compile(r'^T(9b|26):')
ATTACH = '을를이가은는의에와과도로만까으께(（'


def trim_wrap_spaces(ko, W, dko):
    """W칸 글자 단위 자동 줄바꿈에서 줄머리에 오는 띄어쓰기(본문 글자)를 지움. 사전 낱말은 펼친 글자 하나하나로 셈. 반복."""
    while True:
        col = 0; cut = None
        for m in re.finditer(r'\{816\}.|\{[^}]*\}|[은는이가을를과와][（(][은는이가을를과와][）)]|.', ko):
            t = m.group(0)
            if t.startswith('{816}'): chars = list(TOK.sub('', dko.get(t[5], '□□□□')))
            elif t.startswith('{'): continue
            else: chars = ['J'] if len(t) > 1 else [t]
            if chars == [' '] or chars == ['　']:
                if col == W: cut = m.start(); break
            for c in chars:
                if col == W: col = 0
                col += 1
        if cut is None: return ko
        ko = ko[:cut] + ko[cut + 1:]


def infer_width(jp_exp):
    ends = [m.end() for m in re.finditer(r'　+', jp_exp) if m.end() < len(jp_exp)]
    for w in (8, 10, 22):
        if ends and all(e % w == 0 for e in ends): return w
    return None


def relayout(ko, W, dko):
    """설명문(원문이 공백으로 W칸 줄을 맞춘 꼴) → 낱말 단위로 W칸 줄 다시 맞춤. 이름 끼우기 토큰이 있으면 None."""
    if re.search(r'\{(?!816\})[^}]*\}', ko): return None
    ko = kpunct.fix(ko)
    # 사전 낱말 앞뒤 띄어쓰기(원문 일본어는 붙여 써서 번역도 붙은 곳): 뒤가 조사·부호가 아니면 띄움, 앞 글자가 한글·영숫자고 낱말이 조사로 시작 안 하면 띄움
    def sp(m):
        x = m.group(2); w = TOK.sub('', dko.get(x, ''))
        pre = m.group(1); post = m.group(3)
        a = pre + (' ' if pre and re.match(r'[가-힣Ａ-Ｚａ-ｚ０-９A-Za-z0-9）)]', pre) and w and w[0] not in ATTACH else '')
        b = (' ' if post and re.match(r'[가-힣Ａ-Ｚａ-ｚ０-９A-Za-z0-9]', post) and post not in ATTACH else '') + post
        return a + '{816}' + x + b
    ko = re.sub(r'(.?)\{816\}(.)(.?)', sp, ko)
    def sp2(m):                                                          # 사전 낱말 둘이 붙은 곳({816}レ{816}ル = 상태를회복한다)
        w = TOK.sub('', dko.get(m.group(3), ''))
        return m.group(1) + (' ' if w and w[0] not in ATTACH and not TOK.sub('', dko.get(m.group(2), ' ')).endswith((' ', '　')) else '')
    ko = re.sub(r'(\{816\}(.))(?=\{816\}(.))', sp2, ko)
    ko = re.sub(r'(회복|흡수|반사|무효|공격|사용|소환)[ 　]+(한다|하지만|하고|하는|해)', r'\1\2', ko)   # 원문 칸 맞춤(回復　する)을 옮긴 띄어쓰기
    ko = re.sub(r'([가-힣])([Ａ-ＺA-Z])', lambda m: m.group(1) + ' ' + m.group(2), ko)              # 한글에 붙은 영문 상태 이름(쏘아ＰＡＬＹＺＥ)
    # 띄어쓰기 든 사전 낱말은 글자로 펼침(한 덩어리면 창 폭보다 길어 낱말 중간에서 접힘) — 조사로 시작하면 앞 낱말에 붙임
    def ex(m):
        w = dko.get(m.group(1), '')
        return w if re.search(r'[ 　]', TOK.sub('', w)) and not TOK.search(w) else m.group(0)
    ko = re.sub(r'\{816\}(.)', ex, ko)
    words = []
    for w in re.split(r'[ 　]+', ko):                                    # 따로 떨어진 조사는 앞 낱말에 붙임(POISON 의)
        if not w: continue
        if words and w in ('의', '을', '를', '이', '가', '은', '는', '에', '로', '으로', '와', '과'): words[-1] += w
        else: words.append(w)
    def wid(w): return sum(len(TOK.sub('', dko.get(x, '□□□□'))) for x in re.findall(r'\{816\}(.)', w)) + len(re.sub(r'([은는이가을를과와])（([은는이가을를과와])）|([은는이가을를과와])\(([은는이가을를과와])\)', 'J', re.sub(r'\{816\}.', '', w)))
    lines = []; cur = []; cw = 0; split = False
    def nosp(r): return r[-1] in kpunct.PUNCT and not re.search(r'[（(][은는이가을를과와으][）)]$', r)
    def glue(ws):
        r = ''
        for w in ws: r += ('' if not r or nosp(r) else '　') + w
        return r
    for w in words:
        ww = wid(w)
        if ww > W: split = True
        add = ww if not cur else ww + (0 if nosp(glue(cur)) else 1)
        if cur and cw + add > W:
            lines.append(cur); cur = [w]; cw = ww
        else:
            cur.append(w); cw += add
    if cur: lines.append(cur)
    # 줄 끝이 부호 + 채움 1칸이면 빌더 부호 규칙이 그 1칸을 지워 어긋남 → 마지막 낱말을 다음 줄로
    k = 0
    while k < len(lines) - 1:
        g = glue(lines[k]); pad = W - (sum(wid(w) for w in lines[k]) + sum(0 if nosp(glue(lines[k][:n + 1])) else 1 for n in range(len(lines[k]) - 1)))
        if pad == 1 and nosp(g) and len(lines[k]) > 1: lines[k + 1].insert(0, lines[k].pop())
        k += 1
    out = ''
    for n, l in enumerate(lines):
        g = glue(l); used = sum(wid(w) for w in l) + sum(0 if nosp(glue(l[:m + 1])) else 1 for m in range(len(l) - 1))
        out += g + ('　' * (W - used) if n < len(lines) - 1 else '')
    return out, len(lines), split


def main():
    sys.stdout.reconfigure(encoding='utf-8'); os.makedirs(RV, exist_ok=True)
    import smt1text as T
    cm = T.charmap(); cm_inv = {}
    for c, ch in sorted(cm.items()): cm_inv.setdefault(ch, c)
    rows = load(); man = load_manual(); dw = dict_widths(rows)
    dko = {}                                                             # 사전 낱말 한글(손 수정 반영) — {816}X 의 X → 한글
    for i, (no, loc, jp, ko) in rows.items():
        if loc.startswith('T25:'):
            ch = cm.get(int(loc.split(':')[1]))
            if ch: dko[ch] = (man.get(i, ko) or jp).replace('{816}さ', '…')
    dw = {cm_inv.get(ch, -1): len(TOK.sub('', v)) for ch, v in dko.items()} or dw
    descmax = collections.Counter()                                      # (표, 폭) → 원문 최대 줄 수
    def jexp(s): return TOK.sub('', re.sub(r'\{816\}(.)', lambda m: next((r[2] for r in rows.values() if r[1] == 'T25:%d' % cm_inv.get(m.group(1), -1)), '□□□□'), s))
    jcache = {}
    ZONE = collections.defaultdict(set); ZONE_POS8 = collections.defaultdict(list); zone_over = []
    for a_, b_ in (l.split('\t') for l in open(os.path.join(ROOT, 'work', 'tr', 'locs.tsv'), encoding='utf-8').read().splitlines()):
        if a_.startswith('T9b:'):
            k_ = int(a_.split(':')[1]); w_ = 10 if k_ < 570 else (8 if k_ < 752 else 22)
            if w_ != 22: ZONE[b_].add(w_)
            if w_ == 8: ZONE_POS8[b_].append(a_)
    # 쪽 이어짐: 같은 SC02 파일에서 앞 문장이 {805}로 안 끝나면 이 문장 첫 쪽은 앞 쪽에 이어짐, 이 문장이 {805}로 안 끝나면 마지막 쪽이 뒤로 이어짐
    PREV_OPEN, NEXT_JOIN = set(), set(); _S = collections.defaultdict(list)
    for no_, loc_, jp_, ko_ in rows.values():
        if loc_.startswith('S') and ':' in loc_: _S[loc_.split(':')[0]].append((int(loc_.split(':')[1]), no_, jp_))
    for _L in _S.values():
        _L.sort()
        for _k, (_o, _no, _jp) in enumerate(_L):
            if _k > 0 and not _L[_k - 1][2].rstrip().endswith('{805}'): PREV_OPEN.add(_no)
            if _k + 1 < len(_L) and not _jp.rstrip().endswith('{805}'): NEXT_JOIN.add(_no)
    DESC_ROWS = {b_ for a_, b_ in (l.split('	') for l in open(os.path.join(ROOT, 'work', 'tr', 'locs.tsv'), encoding='utf-8').read().splitlines()) if a_.startswith('T9b:')}   # 설명 구획(DATA 9 둘째, 게임이 읽는 것) 위치가 쓰는 줄
    for i, (no, loc, jp, ko) in rows.items():
        if DESC.match(loc) and '{800}' not in jp:
            je = jexp(jp); jcache[i] = je; W = infer_width(je)
            if W: descmax[(loc.split(':')[0], W)] = max(descmax[(loc.split(':')[0], W)], -(-len(je) // W))
    log = []; rep = []; out = {}
    for i, (no, loc, jp, ko) in rows.items():
        if i in man: log.append((i, loc, '손 수정', ko, man[i])); ko = man[i]
        if not ko.strip(): continue
        if ko == jp: log.append((i, loc, '원문과 같음 → 원문 유지', ko, '')); continue
        k2 = ko.replace('{801}큭', '{801}く')                    # {801}+가나 = 글자 사이 멈춤(인자) — 번역자가 «く»를 «큭»으로 바꾼 것 되돌림
        if k2 != ko: log.append((i, loc, '{801} 멈춤 인자 く', ko, k2)); ko = k2
        k2 = ko.replace('{816}さ', '…')
        if k2 != ko: log.append((i, loc, '{816}さ → …', ko, k2)); ko = k2
        g, ch = GL.apply(jp, ko)
        if ch: log.append((i, loc, '용어집', ko, g)); ko = g
        # 토큰: {816}X 빼고 같아야 함 · KO 의 {816}X 는 원문에 있는 것만
        a = collections.Counter(t for t in TOK.findall(jp) if not t.startswith('{816}') and t != '{800}')
        b = collections.Counter(t for t in TOK.findall(ko) if not t.startswith('{816}') and t != '{800}')
        if ko.count('{800}') < jp.count('{800}'): rep.append(('{800} 모자람', i, loc, f'{jp.count("{800}")}>{ko.count("{800}")}', ko))
        ja = {t for t in TOK.findall(jp) if t.startswith('{816}')}; kb = {t for t in TOK.findall(ko) if t.startswith('{816}')}
        if a != b: rep.append(('토큰', i, loc, f'JP-KO {dict(a - b)} KO-JP {dict(b - a)}', ko))
        if kb - ja: rep.append(('{816} 새로 생김', i, loc, str(kb - ja), ko))
        # 줄 폭(대사 S)
        if loc.startswith('S'):
            s = kpunct.fix(ko); parts = re.split(r'(\{805\})', s); changed = False
            for k in range(0, len(parts), 2):
                if all(width(l, dw, cm_inv) <= LINE for l in parts[k].split('{800}')): continue
                n0 = parts[k].count('{800}') + 1; nl = None
                joined = (k == 0 and i in PREV_OPEN) or (k == len(parts) - 1 and i in NEXT_JOIN)
                for n in range(n0, (n0 if joined else MAXL) + 1):   # ★앞·뒤 문장과 이어져 한 쪽을 이루는 쪽은 줄 수 원문 그대로(2026-11-30 꿈 장면 S64:2496 크래시)
                                                                    #  그 밖(문장 안 새 쪽 등)은 전처럼 4줄까지 — 2364 처럼 문제없이 지나간 줄은 그대로(하스피 «무사통과했는데?»)
                    nl = rewrap(parts[k], dw, cm_inv, n)
                    if nl: break
                if nl is None:
                    rep.append(('폭', i, loc, max(width(l, dw, cm_inv) for l in parts[k].split('{800}')), parts[k])); continue
                parts[k] = nl; changed = True
            if changed: n2 = ''.join(parts); log.append((i, loc, '줄 다시 흘림', ko, n2)); ko = n2
        k2 = fix_dict_josa(ko, dko)
        if k2 != ko: log.append((i, loc, '{816} 뒤 조사', ko, k2)); ko = k2
        if i in jcache:
            W = infer_width(jcache[i])
            if not W and loc in DESC_ROWS and not re.search(r'\{(?!816\})[^}]*\}', jp) and (loc in ZONE or not re.search(r'[！？!?]', jp)):                # 원문 맞춤 공백 없음 = 원문이 한 줄에 들어감 → 번역이 10칸 넘으면 10칸(전투 마법창 실측, 2026-11-30 스샷 디아·포즈무디)
                kx = TOK.sub('', re.sub(r'\{816\}(.)', lambda m: dko.get(m.group(1), '□□□□'), ko))
                zw = ZONE.get(loc, {10}); Wz = 8 if 8 in zw else 10       # 두 창이 같이 쓰면 좁은 창(8칸)에 맞춤(하스피 «좁은 창에서 보기좋게»)    # 설명 구획 위치 337~569 = 마법창 10칸 · 570~751 = 아이템·상점창 8칸(2026-11-30 실기 «아군 1명의 H|P를»)
                if TRIM_WRAP and len(kx) > 8:                           # ⛔끔(2026-11-30 하스피): 상점 8칸·전투 10칸이 같은 문장을 써서 한쪽 경계 띄어쓰기를 지우면 다른 창에서 «HP를조금» 붙음
                    base = kpunct.fix(ko)
                    k2 = trim_wrap_spaces(base, Wz, dko)
                    if k2 != ko: log.append((i, loc, f'설명문 {Wz}칸 경계 띄어쓰기 지움', ko, k2)); ko = k2

            if W:
                r = relayout(ko, W, dko)
                if r is None: rep.append(('설명문 이름 토큰', i, loc, W, ko))
                else:
                    k2, nl, split = r
                    if split: rep.append(('설명문 낱말이 창보다 김', i, loc, W, k2))
                    if nl > descmax[(loc.split(':')[0], W)]: rep.append(('설명문 줄 수', i, loc, f'{nl}>{descmax[(loc.split(":")[0], W)]}', k2))
                    if k2 != ko: log.append((i, loc, f'설명문 {W}칸 다시 맞춤', ko, k2)); ko = k2
        out[i] = (no, loc, jp, ko)
    with open(os.path.join(RV, 'zone_overrides.tsv'), 'w', encoding='utf-8', newline='\n') as f:     # 설명 구획 위치별 8칸 판(build1 이 extra_rows 처럼 읽음)
        f.write('번호\t위치\tJP\tKO\n'); [f.write(f'z{n}\t{p_}\t{j_}\t{k_}\n') for n, (p_, j_, k_) in enumerate(zone_over)]
    with open(os.path.join(RV, 'changes.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('번호\t위치\t사유\t전\t후\n'); [f.write('\t'.join(map(str, r)) + '\n') for r in log]
    with open(os.path.join(RV, 'report.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('종류\t번호\t위치\t내용\tKO\n'); [f.write('\t'.join(map(str, r)) + '\n') for r in rep]
    with open(os.path.join(ROOT, 'work', 'tr', 'ko_merged.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('번호\t위치\tJP\tKO\n'); [f.write('\t'.join(v) + '\n') for k, v in sorted(out.items())]
    print('병합', len(out), '· 자동 수정', collections.Counter(r[2] for r in log))
    print('남은 문제', collections.Counter(r[0] for r in rep))


if __name__ == '__main__':
    main()
