# -*- coding: utf-8 -*-
"""1편 조사 훅 흉내(unicorn): 이름+표식 u16 문자열을 0x80021DBC 로 넣고 0x80021DC4 에서 멈춰 결과 확인"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_MODE_LITTLE_ENDIAN
from unicorn.mips_const import UC_MIPS_REG_A0, UC_MIPS_REG_SP
import smt1text as T, build1 as B, josa1


def run(exe, C, cases):
    mu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 + UC_MODE_LITTLE_ENDIAN); mu.mem_map(0, 0x200000)
    mu.mem_write(0x10000, exe[0x800:]); bad = 0
    inv = {c: ch for ch, c in C.rev.items()}
    for name, mark, after, want in cases:
        s = B.normalize(name + mark + after)
        codes = C.encode(s) + [0]; buf = 0x190000
        mu.mem_write(buf, struct.pack('<%dH' % len(codes), *codes) + bytes(8))
        mu.reg_write(UC_MIPS_REG_A0, 0x80000000 | buf); mu.reg_write(UC_MIPS_REG_SP, 0x801FF000)
        mu.mem_write(0x1FF000 + 0x38, bytes(16))
        mu.emu_start(josa1.HOOK, josa1.HOOK + 8, count=5000)
        out = []; k = 0
        while True:
            c = struct.unpack('<H', mu.mem_read(buf + 2 * k, 2))[0]
            if not c: break
            out.append(inv.get(c, '?')); k += 1
        got = ''.join(out); ok = got == want; bad += not ok
        print(f'  {name}{mark} → {got} {"OK" if ok else "⛔ 기대 " + want}')
    return bad


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    texts = ['케르베로스은(는) 픽시이(가) 아수라을(를) 제트과(와) 곰은(는) 술(으)로 밥(으)로 비(으)로 사람을(를) 물과(와) 3은(는) 2이(가) 달']
    C = B.Codec(texts, T.charmap())
    exe, n = josa1.install(open(os.path.join(os.path.dirname(HERE), 'work', 'SLPS_031.70'), 'rb').read(), C.mark, C.A, C.jt)
    print('동굴', n, 'B')
    cases = [('케르베로스', '은(는)', ' 달', '케르베로스는　달'), ('픽시', '이(가)', '', '픽시가'), ('아수라', '을(를)', '', '아수라를'),
             ('제트', '과(와)', '', '제트와'), ('곰', '은(는)', '', '곰은'), ('술', '(으)로', '', '술로'), ('밥', '(으)로', '', '밥으로'),
             ('비', '(으)로', '', '비로'), ('사람', '을(를)', '', '사람을'), ('물', '과(와)', '', '물과'), ('３', '은(는)', '', '３은'), ('２', '이(가)', '', '２가')]
    print('실패', run(exe, C, cases))
