# 근거 (2026-12-29 확인, 일부는 검색 도구의 저장본)

## 원문 가이드 대비 보정
| 원문 | 확인 결과 | 출처 |
|---|---|---|
| size-adjust로 평균 글자 폭을 맞춤 | 폭만이 아니라 글리프와 모든 metric이 비례 확대되며 override 값에도 적용 | https://developer.mozilla.org/docs/Web/CSS/@font-face/size-adjust |
| ascent/descent-override 사용 | Chrome 87+, Firefox 89+, Safari는 27.3+ 만 | https://caniuse.com/mdn-css_at-rules_font-face_ascent-override |
| 본문에 text-wrap: pretty | Chrome 117+, Safari 26+, Firefox 미지원 | https://caniuse.com/mdn-css_properties_text-wrap_pretty |
| 제목에 text-wrap: balance | Chromium 6줄, Firefox 10줄 이하에서만 동작 | https://developer.mozilla.org/docs/Web/CSS/text-wrap-style |
| (누락) 한글 줄바꿈 | word-break: keep-all 이 CJK 단어 내 분리를 막음 | https://developer.mozilla.org/docs/Web/CSS/Reference/Properties/word-break |
| 영문 a~z 2~3회 (= 52~78자) | WCAG 1.4.8(AAA)은 80자, CJK 40자 상한 | https://www.w3.org/WAI/WCAG22/Understanding/visual-presentation |

## 기타
- WCAG 1.4.12(AA): 사용자가 줄 1.5, 문단 2, 자간 0.12, 단어 0.16(글자 크기 배수)을 적용해도
  내용 손실이 없어야 한다. 기본값을 그렇게 하라는 뜻이 아니다.
  https://www.w3.org/WAI/WCAG22/Understanding/text-spacing
- 한글은 인쇄물에서 단어 중간 줄바꿈이 흔하다(W3C). keep-all은 화면 UI용 내부 선택이다.
  https://www.w3.org/TR/kore-lreq/
- R12의 4.5:1 / 3:1 은 WCAG 1.4.3 값으로, 이번에 원문을 다시 열어 확인하지는 않았다.
- 12px 하한, 본문 1.5 / 표 1.35 / 제목 1.15, tabular-nums 의무화는 표준이 아닌 내부 권장값이다.
