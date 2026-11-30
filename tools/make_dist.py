# -*- coding: utf-8 -*-
r"""배포 묶음 — dist/<PKG>/ (xdelta + xdelta.exe + readme.txt + 패치적용.bat) + zip   (1·2편 공용, 2026-11-30)

  python tools/make_dist.py 1     # 진 여신전생   — work/build/smt1_kr.bin
  python tools/make_dist.py 2     # 진 여신전생 II — ../smt2-kr-patch/work/out/...bin

규칙(크로노 크로스 make_dist 형식): 해시 MD5 대문자 · 한국어 문서 CP949(CRLF) · 버전 v0.9 · bat 의 if 블록 안 echo 에 괄호 금지
readme «패치md5» = 결과 .bin MD5(xdelta 파일 MD5 아님) — 만든 뒤 xdelta 로 원본에 되짚어 바이트 대조."""
import hashlib, os, shutil, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); PROJ = os.path.dirname(ROOT)
XDELTA = r'C:\claude\utils\xdelta.exe'
SRC = r'D:\hospi\My Documents\한글패치\PS1\ps'
VER = 'v0.9'
GAMES = {
    '1': dict(root=ROOT, pkg='ShinMegamiTensei_KR_' + VER, title='진 여신전생 (PS1 일본판)',
              name='Shin Megami Tensei (Japan).bin', src=os.path.join(SRC, 'Shin Megami Tensei (Japan)', 'Shin Megami Tensei (Japan).bin'),
              out=os.path.join(ROOT, 'work', 'build', 'smt1_kr.bin'), src_md5='59e8eb95',
              changes="""■ 대사 전체(이벤트·마을·던전), 악마 교섭 대화
■ 메뉴·상점·병원·설정·세이브 화면, 전투 메시지
■ 아이템·마법·악마·지명 이름과 설명
■ 타이틀 로고(한글)
■ 이름 입력(한글 자모 조합)
■ 이름 뒤 조사(은/는·이/가·을/를 등)를 받침에 맞춰 자동으로 바꿈""",
              known="""■ 시험판입니다. 전체 플레이 검증을 마치지 않았습니다.
■ 아이템·마법 설명창은 칸이 좁아 일부 줄이 낱말 중간에서 접히거나 공백으로 시작할 수 있습니다.
■ 일부 메뉴(작은 글꼴로 찍던 곳)는 영문을 한글로 바꿨고, 아이템 개수 표시 끝이 조금 잘릴 수 있습니다."""),
    '2': dict(root=os.path.join(PROJ, 'smt2-kr-patch'), pkg='ShinMegamiTensei2_KR_' + VER, title='진 여신전생 II (PS1 일본판 Rev 1)',
              name='Shin Megami Tensei II (Japan) (Rev 1).bin',
              src=os.path.join(SRC, 'Shin Megami Tensei II (Japan) (Rev 1)', 'Shin Megami Tensei II (Japan) (Rev 1).bin'),
              out=os.path.join(PROJ, 'smt2-kr-patch', 'work', 'out', 'Shin Megami Tensei II (Japan) (Rev 1).bin'), src_md5='5082e5b1',
              changes="""■ 대사 전체, 전투 메시지
■ 메뉴·상점·설정·세이브 화면, 경고문
■ 아이템·마법·악마·종족·인물·지역 이름과 설명
■ 스테이터스·장비 화면 라벨, 타이틀 로고(한글)
■ 이름 입력판(한글 음절)
■ 이름 뒤 조사(은/는·이/가·을/를 등)를 받침에 맞춰 자동으로 바꿈""",
              known="""■ 시험판입니다. 전체 플레이 검증을 마치지 않았습니다.
■ 이름 입력판은 받침 없는 음절(가갸거겨… 꼴)만 있습니다. 파티 표시용 작은 글꼴 자리가 모자라서입니다.
■ 오프닝 동영상 자막은 아직 넣지 않았습니다."""),
}


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''):
            h.update(b)
    return h.hexdigest()


README = """{title} 한글 패치 {ver}
==============================================

1개의 트랙으로 이루어진 디스크입니다.

원본 파일 : {name}
원본md5 : {src}
패치md5 : {dst}

입니다.


[ 적용 방법 ]

1. 원본 .bin 과 .cue 를 이 패치 묶음과 같은 폴더에 둡니다.
2. 「패치적용.bat」 을 실행합니다.
   배치가 원본 MD5 를 먼저 확인하고, 끝난 뒤 결과 MD5 까지 검사합니다.
   원본은 .bak 으로 남겨 둡니다.
3. .cue 는 고치지 않아도 됩니다.

  직접 적용:
    xdelta.exe -d -s "{name}" "{patch}" "결과.bin"
  (Delta Patcher 같은 xdelta3 GUI 도구로 적용해도 됩니다. 원본이 다르면 xdelta 가 적용을 거부합니다.)


[ 바뀌는 것 ]

{changes}


[ 알려진 사항 ]

{known}
"""

BAT = r"""@echo off
setlocal
set NAME={name}
set P={patch}
set SRCMD5={src}
set DSTMD5={dst}

echo.
echo  ==============================================
echo    Shin Megami Tensei Korean Patch {ver}
echo  ==============================================
echo.

if not exist "%~dp0xdelta.exe" (
  echo  [!] xdelta.exe 가 없습니다. 패치 묶음을 그대로 풀고 실행하세요.
  goto END
)
if not exist "%NAME%" (
  echo  [!] 원본 .bin 을 찾지 못했습니다. 이 폴더에 원본 .bin 을 두고 실행하세요.
  goto END
)
echo  [1/3] 원본 검사 중...
set HASH=
for /f "skip=1 tokens=* delims=" %%H in ('certutil -hashfile "%NAME%" MD5') do (
  if not defined HASH set HASH=%%H
)
set HASH=%HASH: =%
if /I "%HASH%"=="%DSTMD5%" (
  echo  [!] 이미 이 버전의 한글 패치가 적용된 파일입니다.
  goto END
)
if /I not "%HASH%"=="%SRCMD5%" (
  echo  [!] 원본 MD5 가 다릅니다. 패치하지 않습니다.
  echo      필요 : %SRCMD5%
  echo      현재 : %HASH%
  goto END
)
echo  [2/3] 패치 적용 중... 1~3분 걸립니다
"%~dp0xdelta.exe" -d -f -s "%NAME%" "%~dp0%P%" "%NAME%.kr"
if errorlevel 1 (
  echo  [!] 패치에 실패했습니다.
  if exist "%NAME%.kr" del "%NAME%.kr"
  goto END
)
echo  [3/3] 결과 검사 중...
set HASH2=
for /f "skip=1 tokens=* delims=" %%H in ('certutil -hashfile "%NAME%.kr" MD5') do (
  if not defined HASH2 set HASH2=%%H
)
set HASH2=%HASH2: =%
if /I not "%HASH2%"=="%DSTMD5%" (
  echo  [!] 결과 MD5 가 다릅니다. 원본은 그대로 두고 중단합니다.
  del "%NAME%.kr"
  goto END
)
move /y "%NAME%" "%NAME%.bak" >nul
move /y "%NAME%.kr" "%NAME%" >nul
echo  [OK] 한글 패치 완료. 원본은 "%NAME%.bak" 으로 남겨 두었습니다.

:END
echo.
pause
endlocal
"""


def write_cp949(path, text):
    with open(path, 'wb') as f:
        f.write(text.replace('\r\n', '\n').replace('\n', '\r\n').encode('cp949'))


def main(g):
    G = GAMES[g]; dist = os.path.join(G['root'], 'dist', G['pkg']); os.makedirs(dist, exist_ok=True)
    s, o = md5(G['src']), md5(G['out'])
    assert s.startswith(G['src_md5']), s
    patch = G['pkg'] + '.xdelta'; pp = os.path.join(dist, patch)
    subprocess.run([XDELTA, '-e', '-9', '-f', '-s', G['src'], G['out'], pp], check=True)
    chk = os.path.join(G['root'], 'work', 'dist_check.bin')
    subprocess.run([XDELTA, '-d', '-f', '-s', G['src'], pp, chk], check=True)
    ok = md5(chk) == o; os.remove(chk)
    if not ok: raise SystemExit('⛔ xdelta 되짚기 결과가 빌드와 다르다')
    v = dict(ver=VER, title=G['title'], name=G['name'], patch=patch, src=s.upper(), dst=o.upper(), changes=G['changes'], known=G['known'])
    shutil.copyfile(XDELTA, os.path.join(dist, 'xdelta.exe'))
    write_cp949(os.path.join(dist, 'readme.txt'), README.format(**v))
    write_cp949(os.path.join(dist, '패치적용.bat'), BAT.format(**v))
    z = os.path.join(G['root'], 'dist', G['pkg'] + '.zip')
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for fn in sorted(os.listdir(dist)): zf.write(os.path.join(dist, fn), G['pkg'] + '/' + fn)
    print('%s: xdelta %d B · 원본md5 %s · 패치md5 %s · 되짚기 일치 · zip %s (%d B, md5 %s)' % (G['pkg'], os.path.getsize(pp), s.upper(), o.upper(), z, os.path.getsize(z), md5(z).upper()))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main(sys.argv[1] if len(sys.argv) > 1 else '1')
