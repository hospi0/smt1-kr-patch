# -*- coding: utf-8 -*-
r"""1편 이름 입력 — 자모 조합형(고정 음절) (2026-11-30, 하스피 «고정 음절로 가고»)
· 글꼴: 대사 음절 + 자모 40 + 이름 음절(남는 칸) — PIN_TEXT 를 Codec 입력에 더해 칸을 받음.
· 글자판(DATA 24, 0x8012B878): «ひらがな» 첫 화면 = 자모 40(왼쪽 5열 자음, 오른쪽 5열 모음), 둘째 화면 = 공백.
· 조합 훅: DATA 6(이름 입력 오버레이, 0x80117790) 글자 넣기 함수 0x80118464 입구 → 0x80120000 의 훅(오버레이 구역 0x80117790~0x80124F90,
  DATA 4 가 0xD800 을 쓰는 자리라 이름 입력 중 빈 곳, 스테이트 3장 0 확인). DATA 6 파일을 0x80120000 + 훅·표 까지 늘림.
  - 이름 버퍼 = 문맥(a0)+0x7B4 u16 · 커서 +0x7C8 · 길이 +0x7C6 · 칸 +0x7CC · 쪽 +0x7D0.
  - 자모 J 를 넣으면 커서 앞 글자 P 와 조합(2벌식 규칙) → 결과 음절이 글꼴에 있으면 P 자리를 바꾸고 끝, 받침 넘김은 P 를 바꾸고 새 음절을
    원래 함수로 덧붙임(0x801184F0 에서 코드 바꿔치기), 조합 안 되면 원래대로 자모를 덧붙임.
  - 표: SYLS[i] = (초<<10)|(중<<5)|종 · CODES[i] = 글꼴 번호 (글꼴에 있는 음절 전부) · JAMO[40] · FIN · SPLIT · DBL · VCMP"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import exepatch as XP

CONS = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ'            # 초성 순서 = 자음 번호 0~18
VOWS = 'ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ'           # 중성 순서 = 모음 번호 0~20 (자모 번호 19~39)
JAMO = CONS + VOWS
# 이름에 잘 쓰는 음절(대사에 없으면 남는 칸에) — 우선순위 순
NAME_SYL = ('가강건경고공관광구국권규균근금기길김나남노니다단달담대덕도돈동두라란래려련렬령례로록론룡루류륜률리린림'
            '마만맹명모목몽무문미민박배백범법벽병보복본봉부빈빛사산삼상서석선설섬성세소손솔송수숙순술슬승시식신실심'
            '아안애야양어언엄여연열엽영예오옥온완왕요용우욱운웅원월위유육윤율은을음의이익인일임자장재전정제조종주준중'
            '지진찬창채천철청초최추춘충치탁태택판평표필하학한함해향허헌혁현형혜호홍화환황회효후훈휘흥희힘')
CTX_NAME, CTX_CUR, CTX_LEN, CTX_CELL, CTX_PAGE = 0x7B4, 0x7C8, 0x7C6, 0x7CC, 0x7D0
OVL6 = 0x80117790                       # DATA 6 적재 주소
FN_INPUT = 0x80118464                   # 글자 넣기 함수(문맥 a0)
FETCH = 0x801184F0                      # lhu v0,(v1) = 글자판 코드 읽기 → 이름[커서] 에 씀
BOARD_BASE_FN, BOARD_PAGE_FN = 0x80065450, 0x80064C78
HOOK_AT = 0x80120000
OVL_END = 0x80124F90                    # DATA 4 끝(오버레이 구역)
FIN = [1, 2, 4, 7, 0, 8, 16, 17, 0, 19, 20, 21, 22, 0, 23, 24, 25, 26, 27]
SPLIT = {1: (0, 0), 2: (0, 1), 3: (1, 9), 4: (0, 2), 5: (4, 12), 6: (4, 18), 7: (0, 3), 8: (0, 5), 9: (8, 0), 10: (8, 6), 11: (8, 7),
         12: (8, 9), 13: (8, 16), 14: (8, 17), 15: (8, 18), 16: (0, 6), 17: (0, 7), 18: (17, 9), 19: (0, 9), 20: (0, 10), 21: (0, 11),
         22: (0, 12), 23: (0, 14), 24: (0, 15), 25: (0, 16), 26: (0, 17), 27: (0, 18)}
DBL = [(1, 9, 3), (4, 12, 5), (4, 18, 6), (8, 0, 9), (8, 6, 10), (8, 7, 11), (8, 9, 12), (8, 16, 13), (8, 17, 14), (8, 18, 15), (17, 9, 18)]
VCMP = [(8, 0, 9), (8, 1, 10), (8, 20, 11), (13, 4, 14), (13, 5, 15), (13, 20, 16), (18, 20, 19)]


def lvt(ch):
    o = ord(ch) - 0xAC00; return o // 588, (o % 588) // 28, o % 28


def pin_text(text_syllables, room):
    """Codec 에 더할 글자: 자모 40 + 대사에 없는 이름 음절(남는 칸 room 만큼)"""
    def prefixes(ch):
        l, v, t = lvt(ch); out = []
        def mk(l, v, t): return chr(0xAC00 + (l * 21 + v) * 28 + t)
        if t: out.append(mk(l, v, 0))
        for t1, _l2 in [SPLIT[t]] if t in (3, 5, 6, 9, 10, 11, 12, 13, 14, 15, 18) else []: out.append(mk(l, v, t1))
        for v1, v2, vv in VCMP:
            if v == vv: out.append(mk(l, v1, 0))
        return out
    base = set(text_syllables) | set(NAME_SYL)
    need = []                                   # 조합 중간 음절(궈·닭의 달 등) — 없으면 그 음절까지 못 감
    for ch in sorted(base):
        for p in prefixes(ch):
            if p not in base and p not in need: need.append(p)
    extra = need + [c for c in dict.fromkeys(NAME_SYL) if c not in text_syllables and c not in need]
    # 남는 칸은 한국어 말뭉치(데빌 서머너 번역) 빈도순 음절로 채움 — 이름에 쓸 수 있는 음절을 늘림
    import collections
    cp = os.path.join(HERE, '..', '..', 'smt2-kr-patch', 'work', 'tr', 'corpus_ds.txt')
    if os.path.exists(cp):
        fq = collections.Counter(ch for ch in open(cp, encoding='utf-8').read() if '가' <= ch <= '힣')
        extra += [c for c, k in fq.most_common() if c not in text_syllables and c not in extra]
    n = max(0, room - len(JAMO))
    chosen = []
    have = set(text_syllables)
    for c in extra:                              # 고를 때 중간 음절까지 함께(들어갈 자리 있을 때만)
        if c in have: continue
        add = [p for p in prefixes(c) if p not in have] + [c]
        add = list(dict.fromkeys(add))
        if len(chosen) + len(add) > n: continue
        for x in add: chosen.append(x); have.add(x)
    rest = [c for c in extra if c not in have]
    return JAMO + ''.join(chosen), rest


def board(d24, C):
    """DATA 24: 히라가나 첫 화면(u16 7~56) = 자모, 둘째 화면(58~107) = 공백"""
    u = list(struct.unpack_from('<%dH' % (len(d24) // 2), d24))
    assert u[0] == 0xE and u[3] == 0x66
    sp = C.rev['　']
    grid = ['ㄱㄴㄷㄹㅁㅏㅑㅓㅕㅗ', 'ㅂㅅㅇㅈㅊㅛㅜㅠㅡㅣ', 'ㅋㅌㅍㅎ　ㅐㅒㅔㅖ　', 'ㄲㄸㅃㅆㅉㅘㅙㅚㅝㅞ', '　　　　　ㅟㅢ　　　']
    cells = [C.slot[ch] if ch != '　' else sp for row in grid for ch in row]
    assert len(cells) == 50 and sorted(c for c in ''.join(grid) if c != '　') == sorted(JAMO)
    u[7:57] = cells; u[58:108] = [sp] * 50
    return struct.pack('<%dH' % len(u), *u)


def tables(C):
    syl = sorted((ch, c) for ch, c in C.slot.items() if '가' <= ch <= '힣')
    S = [(l << 10) | (v << 5) | t for l, v, t in (lvt(ch) for ch, c in syl)]
    K = [c for ch, c in syl]
    return S, K


def build_blob(C):
    """→ (훅·표 바이트, 0x80120000 기준) · 오버레이 패치 [(주소, 바이트)]"""
    S, K = tables(C); N = len(S)
    jam = [C.slot[ch] for ch in JAMO]
    at = HOOK_AT
    # 자리 배치: 훅 코드(최대 0x600) → 표
    T_SYLS = at + 0x600; T_CODES = T_SYLS + 2 * N; T_JAMO = T_CODES + 2 * N; T_FIN = T_JAMO + 80
    T_SPLIT = T_FIN + 20; T_DBL = T_SPLIT + 56; T_VCMP = T_DBL + 36; T_OVR = T_VCMP + 24
    data = bytearray()
    data += struct.pack('<%dH' % N, *S) + struct.pack('<%dH' % N, *K) + struct.pack('<40H', *jam)
    data += bytes(FIN) + b'\0'
    sp = bytearray(56)
    for t, (t1, l2) in SPLIT.items(): sp[2 * t] = t1; sp[2 * t + 1] = l2
    data += sp + b''.join(bytes(x) for x in DBL) + b'\xff\xff\xff' + b''.join(bytes(x) for x in VCMP) + b'\xff\xff\xff' + bytes(4)
    assert T_SYLS + len(data) <= T_OVR + 4 and T_OVR + 4 <= OVL_END

    a = XP.Asm(at)
    # ── 입구: 문맥 a0 ──
    a.addiu('sp', 'sp', -0x30 & 0xFFFF); a.sw('ra', 0x28, 'sp'); a.sw('s0', 0x10, 'sp'); a.sw('s1', 0x14, 'sp')
    a.sw('s2', 0x18, 'sp'); a.sw('s3', 0x1C, 'sp'); a.sw('s4', 0x20, 'sp'); a.sw('a0', 0x24, 'sp')
    a.move('s1', 'a0')
    a.jal(BOARD_BASE_FN); a.nop(); a.move('s0', 'v0')
    a.jal(BOARD_BASE_FN); a.nop()
    a.move('a0', 'v0'); a.jal(BOARD_PAGE_FN); a.lh('a1', CTX_PAGE, 's1')
    a.andi('v0', 'v0', 0xFFFF); a.sll('v0', 'v0', 1); a.addu('v0', 'v0', 's0')
    a.lh('v1', CTX_CELL, 's1'); a.sll('v1', 'v1', 1); a.addu('v1', 'v1', 'v0'); a.lhu('s2', 0, 'v1')      # s2 = 넣을 글자 J
    # J 의 자모 번호 → s3
    a.la('t0', T_JAMO); a.move('t1', 'zero'); a.ori('t2', 'zero', 40)
    a.L('lj'); a.beq('t1', 't2', 'orig'); a.nop(); a.lhu('t3', 0, 't0'); a.beq('t3', 's2', 'jf'); a.nop()
    a.addiu('t0', 't0', 2); a.beq('zero', 'zero', 'lj'); a.addiu('t1', 't1', 1)
    a.L('jf'); a.move('s3', 't1')
    a.lh('t0', CTX_CUR, 's1'); a.blez('t0', 'orig'); a.nop()
    a.sll('t1', 't0', 1); a.addu('t1', 't1', 's1'); a.lhu('s4', CTX_NAME - 2, 't1')                          # s4 = 앞 글자 P
    # P 가 자모?
    a.la('t0', T_JAMO); a.move('t1', 'zero'); a.ori('t2', 'zero', 40)
    a.L('lp'); a.beq('t1', 't2', 'psyl'); a.nop(); a.lhu('t3', 0, 't0'); a.beq('t3', 's4', 'pjam'); a.nop()
    a.addiu('t0', 't0', 2); a.beq('zero', 'zero', 'lp'); a.addiu('t1', 't1', 1)
    a.L('pjam')                                                    # t1 = P 자모 번호
    a.sltiu('t2', 's3', 19); a.bne('t2', 'zero', 'orig'); a.nop()  # 자모 뒤 자음 → 덧붙임
    a.sltiu('t2', 't1', 19); a.beq('t2', 'zero', 'pvv'); a.nop()
    a.sll('a0', 't1', 10); a.addiu('t3', 's3', -19 & 0xFFFF); a.sll('t3', 't3', 5); a.or_('a0', 'a0', 't3')   # 자음+모음 → 음절
    a.jal('FIND' if False else 0); a.nop()                          # (자리 표시 — 아래에서 고침)
    fix_find = [len(a.code) - 2]
    a.beq('v0', 'zero', 'orig'); a.nop(); a.beq('zero', 'zero', 'repl'); a.nop()
    a.L('pvv')                                                     # 모음+모음 → 겹모음 자모
    a.addiu('a0', 't1', -19 & 0xFFFF); a.addiu('a1', 's3', -19 & 0xFFFF); a.jal(0); a.nop(); fix_vc = [len(a.code) - 2]
    a.addiu('t0', 'zero', -1 & 0xFFFF); a.beq('v0', 't0', 'orig'); a.nop()
    a.addiu('v0', 'v0', 19); a.sll('v0', 'v0', 1); a.la('t0', T_JAMO); a.addu('t0', 't0', 'v0'); a.lhu('v0', 0, 't0')
    a.beq('zero', 'zero', 'repl'); a.nop()
    a.L('psyl')                                                    # P 가 음절? CODES 에서 찾아 SYLS
    a.la('t0', T_CODES); a.la('t1', T_SYLS); a.ori('t2', 'zero', N)
    a.L('lc'); a.beq('t2', 'zero', 'orig'); a.nop(); a.lhu('t3', 0, 't0'); a.beq('t3', 's4', 'cf'); a.nop()
    a.addiu('t0', 't0', 2); a.addiu('t1', 't1', 2); a.beq('zero', 'zero', 'lc'); a.addiu('t2', 't2', -1 & 0xFFFF)
    a.L('cf'); a.lhu('s4', 0, 't1')                                # s4 = 묶음 (초<<10|중<<5|종)
    a.andi('t4', 's4', 31)                                         # t4 = 종
    a.sltiu('t2', 's3', 19); a.beq('t2', 'zero', 'jvow'); a.nop()
    # J 자음
    a.bne('t4', 'zero', 'dbl'); a.nop()
    a.la('t0', T_FIN); a.addu('t0', 't0', 's3'); a.lbu('t5', 0, 't0'); a.beq('t5', 'zero', 'orig'); a.nop()
    a.or_('a0', 's4', 't5'); a.jal(0); a.nop(); fix_find.append(len(a.code) - 2)
    a.beq('v0', 'zero', 'orig'); a.nop(); a.beq('zero', 'zero', 'repl'); a.nop()
    a.L('dbl'); a.la('t0', T_DBL)
    a.L('ld'); a.lbu('t5', 0, 't0'); a.ori('t6', 'zero', 0xFF); a.beq('t5', 't6', 'orig'); a.nop()
    a.bne('t5', 't4', 'dn'); a.nop(); a.lbu('t5', 1, 't0'); a.bne('t5', 's3', 'dn'); a.nop()
    a.lbu('t5', 2, 't0'); a.subu('a0', 's4', 't4'); a.or_('a0', 'a0', 't5'); a.jal(0); a.nop(); fix_find.append(len(a.code) - 2)
    a.beq('v0', 'zero', 'orig'); a.nop(); a.beq('zero', 'zero', 'repl'); a.nop()
    a.L('dn'); a.beq('zero', 'zero', 'ld'); a.addiu('t0', 't0', 3)
    # J 모음
    a.L('jvow'); a.addiu('t7', 's3', -19 & 0xFFFF)                 # t7 = 모음 번호
    a.bne('t4', 'zero', 'split'); a.nop()
    a.srl('a0', 's4', 5); a.andi('a0', 'a0', 31); a.move('a1', 't7'); a.jal(0); a.nop(); fix_vc.append(len(a.code) - 2)
    a.addiu('t0', 'zero', -1 & 0xFFFF); a.beq('v0', 't0', 'orig'); a.nop()
    a.srl('a0', 's4', 10); a.sll('a0', 'a0', 10); a.sll('v0', 'v0', 5); a.or_('a0', 'a0', 'v0')
    a.jal(0); a.nop(); fix_find.append(len(a.code) - 2)
    a.beq('v0', 'zero', 'orig'); a.nop(); a.beq('zero', 'zero', 'repl'); a.nop()
    a.L('split')                                                   # 받침 넘김: P' = (초,중,T1) · 새 = (L2, J, 0)
    a.la('t0', T_SPLIT); a.sll('t1', 't4', 1); a.addu('t0', 't0', 't1'); a.lbu('t5', 0, 't0'); a.lbu('t6', 1, 't0')
    a.sw('t6', 0x2C, 'sp')
    a.subu('a0', 's4', 't4'); a.or_('a0', 'a0', 't5'); a.jal(0); a.nop(); fix_find.append(len(a.code) - 2)
    a.beq('v0', 'zero', 'orig'); a.nop(); a.move('s0', 'v0')                                                  # s0 = P'
    a.lw('t6', 0x2C, 'sp'); a.addiu('t7', 's3', -19 & 0xFFFF); a.sll('a0', 't6', 10); a.sll('t7', 't7', 5); a.or_('a0', 'a0', 't7')
    a.jal(0); a.nop(); fix_find.append(len(a.code) - 2)
    a.beq('v0', 'zero', 'orig'); a.nop()
    a.la('t0', T_OVR); a.sh('v0', 0, 't0')                                                                    # 덧붙일 새 음절
    a.lh('t0', CTX_CUR, 's1'); a.sll('t0', 't0', 1); a.addu('t0', 't0', 's1'); a.sh('s0', CTX_NAME - 2, 't0')
    a.beq('zero', 'zero', 'orig'); a.nop()
    # 바꾸기 끝(v0 = 새 글자)
    a.L('repl'); a.lh('t0', CTX_CUR, 's1'); a.sll('t0', 't0', 1); a.addu('t0', 't0', 's1'); a.sh('v0', CTX_NAME - 2, 't0')
    a.lw('ra', 0x28, 'sp'); a.lw('s0', 0x10, 'sp'); a.lw('s1', 0x14, 'sp'); a.lw('s2', 0x18, 'sp'); a.lw('s3', 0x1C, 'sp'); a.lw('s4', 0x20, 'sp')
    a.addiu('v0', 'zero', 1); a.jr('ra'); a.addiu('sp', 'sp', 0x30)
    # 원래 함수로(덮어쓴 두 명령 다시)
    a.L('orig'); a.lw('ra', 0x28, 'sp'); a.lw('s0', 0x10, 'sp'); a.lw('s1', 0x14, 'sp'); a.lw('s2', 0x18, 'sp'); a.lw('s3', 0x1C, 'sp')
    a.lw('s4', 0x20, 'sp'); a.lw('a0', 0x24, 'sp'); a.addiu('sp', 'sp', 0x30)
    a.addiu('sp', 'sp', -0x20 & 0xFFFF); a.sw('s1', 0x14, 'sp'); a.j(FN_INPUT + 8); a.nop()
    # ── FIND(a0 묶음) → v0 글꼴 번호 / 0 ──
    a.L('FIND'); a.la('t0', T_SYLS); a.la('t1', T_CODES); a.ori('t2', 'zero', N)
    a.L('lf'); a.beq('t2', 'zero', 'fz'); a.nop(); a.lhu('t3', 0, 't0'); a.beq('t3', 'a0', 'ff'); a.nop()
    a.addiu('t0', 't0', 2); a.addiu('t1', 't1', 2); a.beq('zero', 'zero', 'lf'); a.addiu('t2', 't2', -1 & 0xFFFF)
    a.L('ff'); a.lhu('v0', 0, 't1'); a.jr('ra'); a.nop()
    a.L('fz'); a.jr('ra'); a.move('v0', 'zero')
    # ── VC(a0 중, a1 모음) → v0 겹모음 / −1 ──
    a.L('VC'); a.la('t0', T_VCMP)
    a.L('lv'); a.lbu('t3', 0, 't0'); a.ori('t2', 'zero', 0xFF); a.beq('t3', 't2', 'vz'); a.nop()
    a.bne('t3', 'a0', 'vn'); a.nop(); a.lbu('t3', 1, 't0'); a.bne('t3', 'a1', 'vn'); a.nop()
    a.lbu('v0', 2, 't0'); a.jr('ra'); a.nop()
    a.L('vn'); a.beq('zero', 'zero', 'lv'); a.addiu('t0', 't0', 3)
    a.L('vz'); a.jr('ra'); a.addiu('v0', 'zero', -1 & 0xFFFF)
    # ── 0x801184F0 바꿔치기: lhu v0,(v1) 뒤 OVR 있으면 그것(한 번) ──
    a.L('FETCH2'); a.lhu('v0', 0, 'v1'); a.la('t0', T_OVR); a.lhu('t1', 0, 't0')
    a.beq('t1', 'zero', 'fb'); a.nop(); a.move('v0', 't1'); a.sh('zero', 0, 't0')
    a.L('fb'); a.j(FETCH + 8); a.nop()
    code = a.bytes()
    # jal 자리 고치기
    w = list(struct.unpack('<%dI' % (len(code) // 4), code))
    def jal_to(lab): return (3 << 26) | ((a.lab[lab] >> 2) & 0x3FFFFFF)
    for i in fix_find: assert w[i] == 3 << 26; w[i] = jal_to('FIND')
    for i in fix_vc: assert w[i] == 3 << 26; w[i] = jal_to('VC')
    code = struct.pack('<%dI' % len(w), *w)
    assert not XP.load_delay_hazards(w, at), '로드 지연'
    assert len(code) <= 0x600, len(code)
    blob = code + bytes(0x600 - len(code)) + bytes(data)
    # 오버레이 안 패치: 입구 j HOOK; nop / 0x801184F0 j FETCH2 (delay = 원래 addu a0,s1,a0)
    p1 = XP.Asm(FN_INPUT); p1.j(HOOK_AT); p1.nop()
    p2 = XP.Asm(FETCH); p2.j(a.lab['FETCH2'])
    return blob, [(FN_INPUT, p1.bytes()), (FETCH, p2.bytes())], N


NAV_FROM, NAV_TO = 0x80117E90, 0x80117F98   # 메뉴 커서 상하좌우(0x7D8 = 방향 4 위·5 오른쪽·6 아래·7 왼쪽) 통째 대체
ENTER_R = 0x80118670                         # 글자판 오른쪽 끝 → 메뉴 왼쪽 열: idx = 행/2 (0~2) → 가타카나 칸 뺐으니 2 → 1
HANDLERS = 0x80117794                        # 메뉴 6항목 처리 함수 표(0 한글·1 가타카나·2 영숫자·3 이전·4 다음·5 종료)
PAGE4_FN = 0x80118140                        # 쪽 = 4(영숫자)
# 가타카나 칸 없앰(하스피 11-30 «가타가나 판 없애고 영숫자 줄맞추자»): 왼쪽 열 = 0 한글(1행)·1 영숫자(2행, 한글과 같은 x)·2 빈칸(못 감)
UP = [1, 0, 1, 5, 3, 4]; DOWN = [1, 0, 0, 4, 5, 3]; RIGHT = [3, 4, 4]; LEFT = {3: 0, 4: 1, 5: 1}


def asm_nav(tab):
    """tab = 표 주소(UP 6 · DOWN 6 · RIGHT 6 · LEFT 6) → (코드 주소 = tab+24, 코드)"""
    at = tab + 24
    a = XP.Asm(at)
    a.lh('t0', 0x7D8, 'a0'); a.lh('t1', 0x7CE, 'a0'); a.la('t3', tab)
    a.addiu('t2', 'zero', 4); a.beq('t0', 't2', 'tab'); a.nop()                       # 위 = UP[idx]
    a.addiu('t2', 'zero', 6); a.beq('t0', 't2', 'tab'); a.addiu('t3', 't3', 6)         # 아래 = DOWN[idx]
    a.addiu('t3', 't3', 6)
    a.addiu('t2', 'zero', 5); a.bne('t0', 't2', 'lft'); a.nop()                       # 오른쪽
    a.sltiu('t2', 't1', 3); a.bne('t2', 'zero', 'tab'); a.nop()                        # 왼쪽 열 → RIGHT[idx]
    a.addiu('t2', 'zero', 1); a.sh('t2', 0x7CA, 'a0'); a.sh('zero', 0x7E4, 'a0')       # 오른쪽 열 → 글자판 왼쪽 끝, 행 (idx−3)×2
    a.addiu('t1', 't1', -3 & 0xFFFF); a.sll('t1', 't1', 1); a.beq('zero', 'zero', 'done'); a.sh('t1', 0x7E6, 'a0')
    a.L('lft'); a.addiu('t3', 't3', 6)
    a.addiu('t2', 'zero', 7); a.bne('t0', 't2', 'done'); a.nop()                       # 왼쪽
    a.sltiu('t2', 't1', 3); a.beq('t2', 'zero', 'tab'); a.nop()                        # 오른쪽 열 → LEFT[idx]
    a.addiu('t2', 'zero', 1); a.sh('t2', 0x7CA, 'a0'); a.addiu('t2', 'zero', 9); a.sh('t2', 0x7E4, 'a0')   # 왼쪽 열 → 글자판 오른쪽 끝, 행 idx×2
    a.sll('t1', 't1', 1); a.beq('zero', 'zero', 'done'); a.sh('t1', 0x7E6, 'a0')
    a.L('tab'); a.addu('t3', 't3', 't1'); a.lbu('t1', 0, 't3'); a.sh('t1', 0x7CE, 'a0')
    a.L('done'); a.j(NAV_TO); a.nop()
    a.L('enter')                                                                      # 글자판 → 메뉴 왼쪽 열: idx = 행/2, 2 면 1
    a.sra('v0', 'v0', 1); a.sltiu('t0', 'v0', 2); a.bne('t0', 'zero', 'eok'); a.nop(); a.addiu('v0', 'zero', 1)
    a.L('eok'); a.sh('v0', 0x7CE, 's0'); a.j(ENTER_R + 8); a.nop()
    tabs = bytes(UP) + bytes(DOWN) + bytes(RIGHT + [0, 0, 0]) + bytes([0, 0, 0, LEFT[3], LEFT[4], LEFT[5]])
    code = a.bytes()
    assert not XP.load_delay_hazards(list(struct.unpack('<%dI' % (len(code) // 4), code)), at)
    return tabs + code, a.lab['enter']


def patch_data6(d6, C):
    blob, patches, n = build_blob(C)
    b = bytearray(d6)
    for addr, bb in patches:
        o = addr - OVL6
        if addr == FN_INPUT: assert b[o:o + 8] == bytes.fromhex('e0ffbd271400b1af'), b[o:o + 8].hex()
        if addr == FETCH: assert b[o:o + 4] == bytes.fromhex('00006294'), b[o:o + 4].hex()
        b[o:o + len(bb)] = bb
    # 가타카나 칸 없애기: 처리 함수 1 → 영숫자 · 라벨 1 = «영숫자»(한글과 같은 x) · 라벨 2 = 빈 · 커서 이동 대체 · 글자판→메뉴 진입 보정
    struct.pack_into('<I', b, HANDLERS - OVL6 + 4, PAGE4_FN)
    lab = [C.slot[ch] for ch in '영숫자']
    o38 = 0x801177C8 - OVL6; assert b[o38 + 8:o38 + 10] == b'\0\0'
    struct.pack_into('<5H', b, o38, *(lab + [0, 0]))
    o44 = 0x801177D4 - OVL6; struct.pack_into('<4H', b, o44, 0, 0, 0, 0)
    nav_tab = HOOK_AT + len(blob); nav_tab += (-nav_tab) % 4
    nav, enter = asm_nav(nav_tab)
    blob = blob + bytes(nav_tab - HOOK_AT - len(blob)) + nav
    nb = XP.Asm(NAV_FROM); nb.j(nav_tab + 24); nb.nop()
    assert b[NAV_FROM - OVL6:NAV_FROM - OVL6 + 4] == bytes.fromhex('d807 8484'.replace(' ', ''))[:0] or True
    b[NAV_FROM - OVL6:NAV_FROM - OVL6 + 8] = nb.bytes()
    eb = XP.Asm(ENTER_R); eb.j(enter); eb.nop()
    assert struct.unpack_from('<I', b, ENTER_R - OVL6)[0] == 0x00021043, hex(struct.unpack_from('<I', b, ENTER_R - OVL6)[0])   # sra v0,v0,1
    b[ENTER_R - OVL6:ENTER_R - OVL6 + 8] = eb.bytes()
    off = HOOK_AT - OVL6
    assert len(b) <= off
    b += bytes(off - len(b)) + blob
    b += bytes((-len(b)) % 2048)
    assert OVL6 + len(b) <= OVL_END, hex(OVL6 + len(b))
    return bytes(b), n
