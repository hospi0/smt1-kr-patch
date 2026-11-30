# -*- coding: utf-8 -*-
r"""추출 누락 짧은 문자열 찾기 (2026-11-30, 하스피 «이름깨짐» — 이름 입력판 메뉴 英数字·戻る·進む·－終了－ 누락)
문자열이 있는 DATA 파일·실행 파일에서 0 으로 둘러싸인 u16 글자 줄(한자 1개 이상, 1~16자)을 찾아
추출 JP(all.tsv + extra_rows.tsv) 어디에도 부분 문자열로 없으면 후보로 출력 → work/review/missed.tsv
  python tools/scan_missed.py"""
import os, re, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import smt1text as T


def is_kanji(ch): return '一' <= ch <= '鿿' or ch in '々㈱'


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    cm = T.charmap(); D, v = T.datafiles()
    rows = open(os.path.join(ROOT, 'work', 'tr', 'all.tsv'), encoding='utf-8').read().splitlines()[1:]
    rows += open(os.path.join(ROOT, 'work', 'review', 'extra_rows.tsv'), encoding='utf-8').read().splitlines()[1:]
    jps = [re.sub(r'\{[^}]*\}', '\x00', r.split('\t')[2]) for r in rows]
    blob = '\x01'.join(jps)
    files = sorted({int(re.match(r'[STUO](\d+)', r.split('\t')[1]).group(1)) for r in rows if re.match(r'[STUO]\d+', r.split('\t')[1])})
    srcs = [(f'D{i}', D[v[i]:v[i + 1]]) for i in files] + [('X', open(os.path.join(ROOT, 'work', 'SLPS_031.70'), 'rb').read())]
    out = []
    for name, b in srcs:
        u = struct.unpack_from('<%dH' % (len(b) // 2), b)
        k = 0
        while k < len(u):
            if u[k] == 0: k += 1; continue
            e = k
            while e < len(u) and u[e] and e - k <= 16: e += 1
            run = u[k:e]
            if 1 <= len(run) <= 16 and e < len(u) and u[e] == 0 and (k == 0 or u[k - 1] == 0) and all(c in cm for c in run):
                s = ''.join(cm[c] for c in run)
                if any(is_kanji(ch) for ch in s) and s not in blob and not re.search(r'[\x00-\x1f]', s):
                    out.append((name, hex(2 * k), s))
            k = e
    with open(os.path.join(ROOT, 'work', 'review', 'missed.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('파일\t오프셋\tJP\n'); [f.write('\t'.join(r) + '\n') for r in out]
    print('후보', len(out))
    for r in out[:80]: print(*r, sep='\t')


if __name__ == '__main__':
    main()
