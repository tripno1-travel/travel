# 테마 화보 풀 (자동 대표 이미지용)

`scripts/update_travel.py`가 새 글의 대표 이미지를 고를 때 **먼저 보는 폴더**입니다.
여기 사진이 있는 테마의 글은 블로그 본문 사진 대신 이 화보를 씁니다
(진열대·2분할 콜라주·글씨 카드가 카드에 걸리지 않게 하려는 규칙, 2026-12-09 예나님 확정).

## 규칙

- 파일 이름: `{테마}-{번호}.jpg` — 번호는 1부터, 빠진 번호가 있어도 됩니다.
- 크기: 가로 1,200px · 3:2 안팎(카드 244×155 크롭에 맞춤), JPEG 품질 82.
- 글씨·워터마크·합성(콜라주) 없는 실사만 넣습니다.
- 라이선스: **상업적 이용이 허용되는 무료 사진**(Unsplash License / Pexels License) 또는
  직접 촬영한 사진만. 출처 표기가 의무는 아니지만 아래 표에 남깁니다.
- 같은 테마 안에서 글마다 다른 사진이 걸리도록 글 주소(slug) 기준으로 고정 선택합니다
  (`zlib.crc32(slug) % 파일 수`). 사진을 추가하면 새 글부터 반영됩니다.

## 테마

| 테마 | 잡히는 제목 예 | 지금 있는 사진 |
|---|---|---|
| `ski` | 스키·스노보드·스키복·리프트권·슬로프·설원 | ski-1 ~ ski-9 |
| `gondola` | 곤돌라·케이블카·삭도·로프웨이 | gondola-1 ~ gondola-7 |
| `rental` | 렌탈·장비 대여 | rental-1 ~ rental-3 |
| ~~`onsen`~~ | 2026-12-10 폐지 — 온천·노천탕 글은 글 속 온천 사진을 대표로 씁니다 | `unused/`로 이동 |
| ~~`ryokan`~~ | 2026-12-10 폐지 | `ryokan-1`만 보관 |

테마에 없는 글은 ① 제휴 상품·공식 페이지의 `og:image`(가로 800px 이상) →
② 블로그 본문 사진 중 진열대·가격표·지도·화면 캡처·콜라주를 뺀 실사 순으로 씁니다.

여름·도시·바다·맛집 테마를 늘리려면 같은 규칙으로 `beach-1.jpg`, `city-1.jpg` 처럼
파일만 넣고 `scripts/update_travel.py`의 `POOL_THEMES`에 (테마, 키워드) 한 줄을 추가하면 됩니다.

## 출처

| 파일 | 원본 |
|---|---|
| ski-1 | Unsplash `photo-1770065468294-584de6c1f907` |
| ski-2 | Unsplash `photo-1489664729864-ee8499a4ddd5` |
| ski-3 | Unsplash `photo-1728635731745-8e4f348cd39a` |
| ski-4 | Unsplash `photo-1621173041985-7ce373b46572` |
| ski-5 | Unsplash `photo-1605383097399-121597d460e3` |
| ski-6 | Unsplash `photo-1629624927838-3b39b7fdd33c` |
| ski-7 | Unsplash `photo-1781458526415-7451885a190d` |
| ski-8 | Unsplash `photo-1641799540167-44c4865934e9` |
| ski-9 | Unsplash `photo-1678815918041-658c2ba8c10c` |
| gondola-1 | Unsplash `photo-1773618769230-90b467b439fc` |
| gondola-2 | Unsplash `photo-1644093060847-06e878da842d` |
| gondola-3 | Unsplash `photo-1579699806448-2c59418850ae` |
| gondola-4 | Unsplash `photo-1584898624271-d4e6a3ed5d65` |
| gondola-5 | Unsplash `photo-1607890952543-ad76f17e6194` |
| gondola-6 | Unsplash `photo-1678287116390-0eb562b64542` |
| gondola-7 | Unsplash `photo-1638375926599-838d1b20eae6` |
| rental-1 | Unsplash `photo-1754583340212-5bddfda09f7e` |
| rental-2 | Unsplash `photo-1553493843-7633abefecb2` |
| rental-3 | Unsplash `photo-1486684338211-1a7ced564b0d` |
| onsen-1 | Pexels `photos/10903142` (겨울 설경 온천풀) |
| onsen-snow-hotspring | 이예나님 블로그 글 `224510097298` 본문 사진(눈·김 오르는 노천탕) — 542→1084px 업스케일 |
| onsen-snow-village | Wikimedia 퍼블릭 도메인 「雪の法師温泉」 (설경 온천 마을) |
| ryokan-1 | Pexels `photos/31046945` (가로 크롭) |

테마 사이 대체는 두지 않았습니다(`POOL_FALLBACK = {}`). 일본 간판·랜드마크가 찍힌 사진이
국내 온천 글 카드에 걸리지 않게 하려는 것입니다. 테마를 늘릴 때는 그 테마 사진을 먼저 채우고
`POOL_THEMES`에 키워드를 추가하세요. 같은 테마 안에서는 글마다 다른 사진이 돌아가고,
앞 60건에서 이미 쓴 사진은 뒤로 미뤄 같은 화면에 같은 사진이 두 번 걸리지 않습니다.
