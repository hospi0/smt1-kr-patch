# -*- coding: utf-8 -*-
r"""1편 타이틀 로고 한글 (2026-11-29, 하스피 시안 smt2-kr-patch/my files/e9626178-….png «글자 누끼만 따서»)
로고 = DATA 37 시트(4bpp 256×128, CLUT (0,502) 4줄)의 두 조각을 스프라이트로 얹음(화면 대조로 위치 확인):
  왼쪽 조각 시트 (0,64) 176×48 → 화면 (13,32) · 오른쪽 조각 시트 (128,0) 128×64 → 화면 (181,32). 로고 색 = 팔레트 2(번호 1~7 빨강 단계).
처리: 시안 빨강 가림 → 320×240 덮임 비율·색(INTER_AREA) → 세로만 올려 조각 안(y 45~) · x<181 왼쪽 조각, 나머지 오른쪽 조각
      → 조각 안 옛 로고(번호 1~7) 지우고 덮임 비율로 번호 1~7 · 팔레트 2 를 시안 빨강 단계로.
  python tools/title1.py   → work/gfx/미리보기_1편타이틀_원본_한글_3배_v4.png (빌드 안 함)"""
import os, struct
import numpy as np, cv2
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
G = os.path.join(ROOT, 'work', 'gfx')
SHOT = os.path.join(ROOT, '..', 'smt2-kr-patch', 'my files', 'e9626178-2114-4db5-b2d7-01c31f61a1fd.png')
PIECES = [((0, 64, 176, 48), (13, 32)), ((128, 0, 128, 64), (181, 32))]   # (시트 x,y,w,h), 화면 x,y
SPLIT_X = 181; TOP = 45


def read_tim(path):
    d = bytearray(open(path, 'rb').read()); q = 8
    L, cx, cy, cw, ch = struct.unpack_from('<I4H', d, q); clut = np.frombuffer(bytes(d), '<u2', cw * ch, q + 12).reshape(ch, cw).copy()
    co = q + 12; q += L
    L, x, y, w, h = struct.unpack_from('<I4H', d, q); po = q + 12
    raw = np.frombuffer(bytes(d), np.uint8, w * 2 * h, po).reshape(h, w * 2)
    idx = np.empty((h, w * 4), np.uint8); idx[:, 0::2] = raw & 15; idx[:, 1::2] = raw >> 4
    return d, clut, co, idx, po


def write_tim(d, clut, co, idx, po):
    d = bytearray(d); d[co:co + clut.size * 2] = clut.astype('<u2').tobytes()
    raw = (idx[:, 0::2] | (idx[:, 1::2] << 4)).astype(np.uint8); d[po:po + raw.size] = raw.tobytes(); return bytes(d)


def c15(a):
    a = a.astype(np.uint32); return np.stack([(a & 31) << 3, ((a >> 5) & 31) << 3, ((a >> 10) & 31) << 3], -1).astype(np.uint8)


GROUPS = {'L': None, 'JEON': None, 'SAENG': None}     # 시안 연결 성분으로 나눔(make 안에서 x 범위로 판정)
SCALE = 1.25; TOP_Y = 32; JEON_DROP = 17; JEON_LEFT = 7; CENTER_X = 160   # 하스피: 조금 줄여 가운데 · «전» 살짝 왼쪽                   # 하스피 11-29: 전체 크게 · «전» 은 글자 높이 1/3~1/2 아래로(원본 «転» 처럼)


def group_masks(H, sc):
    """시안 빨강 → 성분별 무리: 진·여신(x<185 이고 전·생 아님) / 전(x 185~229 중 생 성분 아님) / 생(가장 오른쪽 큰 성분)"""
    r, g, b = H[..., 0], H[..., 1], H[..., 2]
    m = ((r > 120) & (r > 2.2 * g) & (r > 2.2 * b)).astype(np.uint8); m[:int(40 * sc)] = 0; m[int(140 * sc):] = 0
    n, lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
    out = {k: np.zeros(m.shape, np.float32) for k in ('L', 'JEON', 'SAENG')}
    for k in range(1, n):
        x, y, w, h, area = st[k]; x0, x1 = x / sc, (x + w) / sc
        if x1 > 260 and w / sc > 30: key = 'SAENG'
        elif x0 >= 184: key = 'JEON'
        else: key = 'L'
        out[key][lab == k] = 1
    return out


def make():
    d, clut, co, idx, po = read_tim(os.path.join(G, '타이틀_로고조각_DATA37.tim'))
    H = np.asarray(Image.open(SHOT).convert('RGB')).astype(np.float32); sc = H.shape[1] / 320
    gm = group_masks(H, sc)
    ext = {k: (np.nonzero(v.any(0))[0][[0, -1]] / sc, np.nonzero(v.any(1))[0][[0, -1]] / sc) for k, v in gm.items()}
    top = min(e[1][0] for e in ext.values())
    # 무리 간격은 시안 그대로 × SCALE, 전체(진 왼쪽 ~ 생 오른쪽) 가운데 = CENTER_X, «전»만 JEON_LEFT 왼쪽·JEON_DROP 아래
    x0 = ext['L'][0][0]; x1 = ext['SAENG'][0][1]
    ox = CENTER_X - SCALE * (x0 + x1) / 2; oy = TOP_Y - SCALE * top
    C = np.zeros((240, 320), np.float32); per = {}
    for k, v in gm.items():
        dx = -JEON_LEFT if k == 'JEON' else 0; dy = JEON_DROP if k == 'JEON' else 0
        M = np.float32([[SCALE, 0, (ox + dx) * sc], [0, SCALE, (oy + dy) * sc]])
        w = cv2.warpAffine(v, M, (H.shape[1], H.shape[0]), flags=cv2.INTER_LINEAR)
        per[k] = cv2.resize(w, (320, 240), interpolation=cv2.INTER_AREA); C = np.maximum(C, per[k])
    mm = sum(gm.values()); colsrc = cv2.resize(mm, (320, 240), interpolation=cv2.INTER_AREA)
    col = cv2.resize(H * mm[..., None], (320, 240), interpolation=cv2.INTER_AREA) / np.maximum(colsrc, 1e-6)[..., None]
    red = np.median(col[colsrc > 0.6], 0)
    lv = {k: np.where(p < 0.2, 0, np.clip(np.round(p * 7), 1, 7)).astype(np.uint8) for k, p in per.items()}
    allv = np.maximum.reduce([lv[k] for k in lv])                 # 조각은 x 경계로: x<181 왼쪽 조각, x≥181 오른쪽 조각
    new = idx.copy()
    for (sx, sy, w, h), (px, py) in PIECES:
        reg = new[sy:sy + h, sx:sx + w]; reg[(reg >= 1) & (reg <= 7)] = 0
        part = allv[py:py + h, px:px + w].copy()
        if px == 13: part[:, SPLIT_X - px:] = 0
        assert not ((part > 0) & (reg >= 8)).any(), '다른 팔레트 칸과 겹침'
        reg[part > 0] = part[part > 0]
    covL = np.zeros((240, 320), bool); covL[32:80, 13:SPLIT_X] = True
    covR = np.zeros((240, 320), bool); covR[32:96, SPLIT_X:309] = True
    lost = int(((allv > 0) & ~(covL | covR)).sum())
    clut = clut.copy(); r5, g5, b5 = (np.clip(red / 8, 0, 31)).astype(int)
    for k in range(1, 8):
        t = k / 7; clut[2, k] = 0x8000 | (int(b5 * t) << 10) | (int(g5 * t) << 5) | int(r5 * t)
    info = {k: (np.nonzero(v.any(0))[0][[0, -1]].tolist(), np.nonzero(v.any(1))[0][[0, -1]].tolist()) for k, v in lv.items()}
    return d, clut, co, idx, new, po, lost, info, red


def data37(orig):
    """빌드용: 원본 DATA 37 파일 → 한글 로고(v4) 파일, 크기 같음(제자리)."""
    if os.path.exists(SHOT):
        d, clut, co, idx, new, po, lost, info, red = make()
        assert lost == 0
    else:                                        # 시안 원본이 지워짐(11-29) → 승인된 v4 결과 그대로
        d, clut, co, idx, po = read_tim(os.path.join(G, '타이틀_로고조각_DATA37.tim'))
        new = np.load(os.path.join(G, 't37_new_idx.npy')); clut = np.load(os.path.join(G, 't37_new_clut.npy'))
    assert orig[:len(d)] == bytes(d), 'DATA 37 이 작업 TIM 과 다름'

    b = write_tim(d, clut, co, new, po); return b + orig[len(b):]


def preview(clut0, idx0, clut1, idx1):
    bg = np.asarray(Image.open(os.path.join(G, '타이틀_화면_원본_320x240.png')).convert('RGB')).copy()
    base = np.asarray(Image.open(os.path.join(G, '타이틀_배경_합침_320x240.png')).convert('RGB'))
    outs = []
    for clut, idx, scr in ((clut0, idx0, bg), (clut1, idx1, None)):
        img = scr.copy() if scr is not None else bg.copy()
        if scr is None:                       # 새 화면: 원본 화면에서 옛 로고 화소를 배경으로 되돌린 뒤 새 조각 얹기
            for (sx, sy, w, h), (px, py) in PIECES:
                o = idx0[sy:sy + h, sx:sx + w]; mk = (o >= 1) & (o <= 7)
                region = img[py:py + h, px:px + w]; region[mk] = base[py:py + h, px:px + w][mk]
            pal = c15(clut[2])
            for (sx, sy, w, h), (px, py) in PIECES:
                p = idx[sy:sy + h, sx:sx + w]; mk = (p >= 1) & (p <= 7)
                region = img[py:py + h, px:px + w]; region[mk] = pal[p[mk]]
        outs.append(img)
    W = np.zeros((240, 648, 3), np.uint8); W[:, :320] = outs[0]; W[:, 328:] = outs[1]
    out = os.path.join(G, '미리보기_1편타이틀_원본_한글_3배_v4.png')
    Image.fromarray(W).resize((648 * 3, 720), Image.NEAREST).save(out); return out


if __name__ == '__main__':
    import sys; sys.stdout.reconfigure(encoding='utf-8')
    d, clut, co, idx, new, po, lost, info, red = make()
    print('무리별 화면 범위(x, y)', info, '· 조각 밖으로 잘린 화소', lost, '· 글자 색', red.round())
    print('미리보기', preview(read_tim(os.path.join(G, '타이틀_로고조각_DATA37.tim'))[1], idx, clut, new))
    np.save(os.path.join(G, 't37_new_idx.npy'), new); np.save(os.path.join(G, 't37_new_clut.npy'), clut)
