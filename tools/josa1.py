# -*- coding: utf-8 -*-
r"""1편 조사 훅 (2026-11-29, docs §14)
자리: 작은 글꼴(10×10) 그리기 함수 0x80021E80~0x800220CC(592 B) — 유일한 호출 0x80021E24 를 큰 글꼴 0x800220D0 으로 돌리면
      (남의 패치도 같은 처리, 작은 글꼴 칸엔 한글 없음) 본문 전체가 빈다. 참조 전수 확인(jal 1·분기 0·포인터 0, DATA·RAM 0).
훅: 글자 그리기 입구 0x80021DBC(a0 = u16 문자열, 이름이 이미 펼쳐진 줄) → 동굴: 문자열을 훑으며
    조사 표식(M~M+4)을 바로 앞 글자의 받침에 맞는 번호로 바꿈(제자리). «(으)»는 받침 없음·ㄹ 이면 글자를 지우고 뒤를 당김.
받침 판정 = 번호 구간: [A0,A1) 받침 없음 · [A1,A2) 받침 있음 · [A2,A3) ㄹ 받침 (Codec 이 음절을 이 순서로 배정) · 전각 숫자 164~173 = 표.
0x800 이상(제어)은 판정을 안 바꿈.
"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import exepatch as XP

CAVE, CAVE_END = 0x80021E80, 0x800220D0
CALL_SMALL = 0x80021E24
HOOK = 0x80021DBC
JOSA = [('은', '는'), ('이', '가'), ('을', '를'), ('과', '와'), ('으', '')]   # (받침 있음, 없음)
JOSA_TEXT = {('은', '는'): 0, ('는', '은'): 0, ('이', '가'): 1, ('가', '이'): 1, ('을', '를'): 2, ('를', '을'): 2,
             ('과', '와'): 3, ('와', '과'): 3}
DIGIT_FLAG = [1, 2, 0, 1, 0, 0, 1, 2, 2, 0]                   # ０영 １일 ２이 ３삼 ４사 ５오 ６육 ７칠 ８팔 ９구
DIGIT0 = 164


def batchim(ch):
    j = (ord(ch) - 0xAC00) % 28
    return 0 if j == 0 else (2 if j == 8 else 1)


def asm(mark, A, jt):
    """mark = 표식 첫 번호, A = (A0, A1, A2, A3), jt = 5×3 u16(표식 k, 깃발 0/1/2 → 번호, 0 = 지움)"""
    a = XP.Asm(CAVE)
    a.beq('a0', 'zero', 'done'); a.nop()
    a.move('t3', 'a0'); a.move('t4', 'zero')
    a.L('loop'); a.lhu('t5', 0, 't3'); a.beq('t5', 'zero', 'done'); a.nop()
    a.addiu('t6', 't5', -mark & 0xFFFF); a.sltiu('t7', 't6', 5); a.beq('t7', 'zero', 'cls'); a.nop()
    # 표식: 번호 = jt[t6*3 + t4]
    a.sll('t7', 't6', 1); a.addu('t7', 't7', 't6'); a.addu('t7', 't7', 't4'); a.sll('t7', 't7', 1)
    a.la('t8', 0); jt_fix = len(a.code) - 2                         # 표 주소는 뒤에서 채움
    a.addu('t7', 't7', 't8'); a.lhu('t5', 0, 't7')
    a.bne('t5', 'zero', 'put'); a.nop()
    # 지우기: 뒤 글자들을 한 칸 당김(0 포함)
    a.move('t7', 't3')
    a.L('mv'); a.lhu('t9', 2, 't7'); a.sh('t9', 0, 't7'); a.bne('t9', 'zero', 'mv'); a.addiu('t7', 't7', 2)
    a.beq('zero', 'zero', 'loop'); a.nop()
    a.L('put'); a.sh('t5', 0, 't3')
    # 받침 판정
    a.L('cls'); a.sltiu('t7', 't5', 0x800); a.beq('t7', 'zero', 'next'); a.nop()
    a.move('t4', 'zero')
    a.addiu('t6', 't5', -A[0] & 0xFFFF); a.sltiu('t7', 't6', A[3] - A[0]); a.beq('t7', 'zero', 'dig'); a.nop()
    a.sltiu('t7', 't6', A[1] - A[0]); a.bne('t7', 'zero', 'next'); a.nop()
    a.addiu('t4', 'zero', 1); a.sltiu('t7', 't6', A[2] - A[0]); a.bne('t7', 'zero', 'next'); a.nop()
    a.beq('zero', 'zero', 'next'); a.addiu('t4', 'zero', 2)
    a.L('dig'); a.addiu('t6', 't5', -DIGIT0 & 0xFFFF); a.sltiu('t7', 't6', 10); a.beq('t7', 'zero', 'next'); a.nop()
    a.la('t8', 0); dg_fix = len(a.code) - 2
    a.addu('t8', 't8', 't6'); a.lbu('t4', 0, 't8')
    a.L('next'); a.beq('zero', 'zero', 'loop'); a.addiu('t3', 't3', 2)
    a.L('done'); a.addiu('sp', 'sp', -0x28 & 0xFFFF); a.lw('t0', 0x38, 'sp'); a.j(HOOK + 8); a.nop()
    code_len = 4 * len(a.code)
    jt_at = CAVE + code_len; dg_at = jt_at + 2 * len(jt)
    for fix, addr in ((jt_fix, jt_at), (dg_fix, dg_at)):
        hi, lo = XP.hi_lo(addr)
        a.code[fix] = (a.code[fix] & 0xFFFF0000) | hi; a.code[fix + 1] = (a.code[fix + 1] & 0xFFFF0000) | lo
    blob = a.bytes() + struct.pack('<%dH' % len(jt), *jt) + bytes(DIGIT_FLAG)
    assert CAVE + len(blob) <= CAVE_END, ('동굴 넘침', len(blob))
    return blob


def install(exe, mark, A, jt):
    ex = XP.Exe(exe)
    w = ex.r32(CALL_SMALL); assert w == (3 << 26) | ((CAVE >> 2) & 0x3FFFFFF), hex(w)
    ex.w32(CALL_SMALL, (3 << 26) | ((0x800220D0 >> 2) & 0x3FFFFFF))      # 작은 글꼴 → 큰 글꼴
    blob = asm(mark, A, jt); ex.write(CAVE, blob + bytes(CAVE_END - CAVE - len(blob)))
    a = XP.Asm(HOOK); a.j(CAVE); a.nop(); ex.write(HOOK, a.bytes())        # 원래 첫 두 명령은 동굴 끝에서 실행
    return bytes(ex.b), len(blob)
