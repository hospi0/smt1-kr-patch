# 진 여신전생 (PS1 일본판) 한글 패치

- 원본: `Shin Megami Tensei (Japan).bin` (1트랙, MD5 59E8EB95E20C5D65DD1158D5A43C850C)
- 배포 파일은 릴리즈의 zip(xdelta + 적용 bat + readme)을 쓰세요.
- 빌드: `tools/review1.py`(번역 검수·병합 → work/tr/ko_merged.tsv) → `tools/build1.py --write`(대사·표·실행 파일·오버레이·글꼴·조사 훅·이름 입력 → 디스크) → `tools/make_dist.py 1`(배포 묶음)
- 번역 표: `my files/번역/smt1_*.tsv`, 손 수정: `work/review/manual*.tsv`, 추출 누락 보충: `work/review/extra_rows.tsv`
- 조사·결정 기록: `docs/00_초기조사.md`
