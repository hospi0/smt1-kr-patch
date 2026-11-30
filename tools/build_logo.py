# -*- coding: utf-8 -*-
r"""로고만 시험 빌드 (2026-11-29): 원문 그대로 + DATA 37 한글 로고(title1 v4). 크기 같아 DATA 제자리.
  python tools/build_logo.py           → work/build/smt1_logo.bin (+ md5)
  python tools/build_logo.py --install → F: 원래 트랙 덮어쓰기"""
import os, sys, hashlib, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import datapack, title1, img1
ROOT = os.path.dirname(HERE)
sys.stdout.reconfigure(encoding='utf-8')
E = open(os.path.join(ROOT, 'work', 'SLPS_031.70'), 'rb').read(); D = open(os.path.join(ROOT, 'work', 'DATA.BIN'), 'rb').read()
t = datapack.toc(E); allf = datapack.split(D, t)
allf[37] = title1.data37(allf[37])
data, t2 = datapack.rebuild(allf); assert t2 == t and len(data) == len(D)
diff = [i for i in range(len(D)) if False]
ch = sum(1 for a, b in zip(D, data) if a != b)
out_of = sum(1 for k in range(len(D)) if D[k] != data[k] and not (t[37] <= k < t[38]))
print('DATA 바뀐 바이트', ch, '· 37번 밖', out_of)
assert out_of == 0
img, lba = img1.build_image(E, data)
os.makedirs(os.path.join(ROOT, 'work', 'build'), exist_ok=True)
out = os.path.join(ROOT, 'work', 'build', 'smt1_logo.bin'); open(out, 'wb').write(img)
print(out, len(img), hashlib.md5(img).hexdigest(), 'DATA LBA', lba)
if '--install' in sys.argv:
    shutil.copyfile(out, img1.DST_F); print('설치', img1.DST_F, hashlib.md5(open(img1.DST_F, 'rb').read()).hexdigest())
