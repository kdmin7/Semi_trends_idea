---
name: dashboard-standard
description: 대시보드·현황판·HTML 리포트를 새로 만들거나 고칠 때 사용. 타이포그래피·가독성 작성 기준과 자동 검사·수정·전후 캡처 스크립트를 제공한다. 사용자가 "글자, 줄바꿈, 여백, 가독성"만 언급해도 적용한다.
---

# 대시보드 작성 기준 v1.0 (타이포·레이아웃)

## 작업 순서
1. 신규: `assets/template.html` + `assets/dashboard-type.css`에서 시작한다.
2. 기존: 원본은 두고 검사 → 필요하면 `--fix` → `compare_<폭>.png`를 눈으로 확인한다.
3. 문구는 바꾸지 않는다. 문구를 고쳐야 풀리는 문제는 제안만 한다.
4. 전달 전 `error` 0건. `warn`은 남기는 이유를 한 줄로 적는다.
5. 아래 '수동 확인'을 점검한다. 검사 통과가 가독성 보장은 아니다.

## 실행
```bash
pip install -r scripts/requirements.txt      # Chrome이 없으면: playwright install chromium
python scripts/typecheck.py dash.html --dry-run
python scripts/typecheck.py dash.html                # 검사만
python scripts/typecheck.py dash.html --fix          # dash.fixed.html + 전후 비교
python -m unittest discover -s tests -v
```
종료 코드: 0 통과 / 1 위반 / 2 실행 오류. 결과는 `typecheck_out/report.json`.
설정: `--widths 390,1440 --min-font 12 --cjk-measure 40 --latin-measure 80 --timeout 30 --retries 3 --fail-on error|warn --force`.
네트워크는 기본 차단(사내 자료 외부 요청 방지). 웹폰트·CDN이 필요한 화면은 `--allow-network`를 켜야 측정이 맞다.
API 키·비밀정보·유료 호출 없음.

## 자동 검사 규칙
| ID | 기준 | 등급 | 자동 수정 |
|---|---|---|---|
| R01 | 글자 12px 이상 | error | O |
| R02 | 줄 간격: 본문 1.5, 표·메뉴 1.35, 제목 1.15 이상 | warn | O |
| R03 | 한 줄 길이: 한글 40자, 영문 80자 이하 | warn | O |
| R04 | 양쪽 정렬 금지 | error | O |
| R05 | 한글 단어 중간 줄바꿈 금지 | error | O |
| R06 | 소제목 위 여백 > 아래 여백 | warn | O |
| R07 | 마지막 줄 한 단어 금지 | warn | 시도만 |
| R08 | 숫자와 단위 분리 금지 | error | O (`&nbsp;`) |
| R09 | 표·KPI 숫자는 tabular-nums | warn | O |
| R10 | 사용자 간격 설정(WCAG 1.4.12)에서 잘림 없음 | error | X |
| R11 | 페이지 가로 스크롤 없음 | error | X |
| R12 | 명도 대비 4.5:1 (큰 글자 3:1) | error | X |
| R13 | 잘리거나 말줄임된 글자 | warn | X |

R01~R03 수치는 내부 권장값이다. 근거와 한계는 `references/sources.md`.

## 설계 원칙 (작성할 때)
- 크기 체계: 제목·소제목·본문·부가설명 4~5단계를 정하고 같은 역할에는 같은 값을 쓴다.
- 밀도: 훑는 영역(메뉴·표·목록)은 촘촘하게, 읽는 영역(`.read`)은 크고 넓게.
- 근접성: 항목명과 설명은 붙이고, 다른 항목은 띄운다.
- 자간: 큰 제목 -0.01~-0.02em, 작은 영문 대문자 +0.06em.
- 줄바꿈: 제목 `text-wrap: balance`, 본문 `pretty`, 한글 `word-break: keep-all`.

## 수동 확인
- I / l / 1, rn / m 이 실제 사용 크기에서 구분되는가
- 한글·영문 혼용 시 크기와 굵기가 균일해 보이는가 (x-height는 영문 글꼴끼리 비교할 때 기준)
- 제목이 의미 단위에서 끊기는가
- 실제 대상 기기·브라우저에서 확인했는가

## 검사기가 못 보는 것
SVG·canvas 차트 라벨, iframe, shadow DOM, 배경 이미지 위 대비, 투명도가 적용된 대비.
탭·접힘 안의 숨은 내용. Chromium 기준이라 Safari·Firefox 렌더링은 별도 확인.
`--fix`는 CSS 선택자 덧씌우기라 DOM이 바뀌면 다시 실행한다. 확정되면 원본 CSS에 옮긴다.
