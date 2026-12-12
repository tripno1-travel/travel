# 인포투데이 트래블 (trip.infotoday.kr)

네이버 블로그 `rkwhr83` 에 올린 여행 글을 지역·카테고리별로 모아 보여주는 페이지입니다.
라이브: <https://trip.infotoday.kr/>

## 구성

| 경로 | 내용 |
| --- | --- |
| `index.html` | 목록(홈). `data.json` 을 읽어 최신 글·지역·카테고리로 보여줍니다. |
| `p/{slug}.html` | 상세 페이지. `data.json` 기준으로 생성합니다. |
| `data.json` | 글 메타데이터(제목·지역·카테고리·본문 `ds`·키워드·이미지·제휴 링크). |
| `sitemap.xml` | 검색엔진 사이트맵. |
| `scripts/` | 생성·자동 수집 스크립트. |

## 문체·구성 지침

상세 페이지 본문 규격은 **[`scripts/TRAVEL_STYLE.md`](scripts/TRAVEL_STYLE.md)** 를 따릅니다.
(소개·배경 → 기본 정보 → 특장점 → 실제 이용 후기 요약 → 연결 문구, 부드러운 소개 기사체, 가격 숫자 제외)

## 스크립트

```bash
python3 scripts/update_travel.py            # 새 글 수집(블로그 RSS + 원문) 후 페이지 추가
python3 scripts/update_travel.py --check    # 정합성 검사
python3 scripts/rebuild_pages.py            # data.json 기준 전체 p/*.html 재생성
python3 scripts/rebuild_pages.py --check    # 구형 문구·누락 페이지 검사
python3 scripts/fetch_blocks.py {slug} ...  # 원문 분석용 blocks 임시 저장(.cache_blocks/)
```

## SNS 번호 (SNS 핫플)

인스타·스레드에 소개하는 글만 `scripts/sns_numbers.json` 에 `1`부터 번호를 적고,
`update_travel.py`·`rebuild_pages.py` 가 그 번호를 `data.json` 의 `insta_no` 로 다시 붙입니다.
`index.html` 의 카테고리 탭 `SNS 핫플`(코드의 `SNS_CAT` 한 곳)은 `insta_no` 가 있는 글만 번호 순으로 보여주고,
검색창에 `1번` 또는 `1` 을 넣어도 그 글이 맨 앞에 나옵니다. 카테고리 이름을 바꿀 때는 `SNS_CAT` 만 고칩니다.

## 보존 항목

사이드바 4단, 실사 썸네일(no-referrer 3단 폴백), 애드센스(`ca-pub-7295173736023787`),
GA4(`G-MGH673Q42K`), 네이버 소유확인 메타, JSON-LD 는 지침 개편과 무관하게 그대로 유지합니다.

## 수집·썸네일 규칙 (2026-12-12 예나님 지시)

- 새 글은 **숙소 · 투어·티켓 · 축제·명소**만 받는다. 항공 좌석 지정, KTX 지연 보상,
  카드·마일리지 같은 일반 정보성 글(`여행 정보`)은 `build_entry()` 에서 `info_only` 로 제외한다.
  이미 올라간 여행 정보 422건은 예나님 결정 전까지 유지한다(수집만 막음).
- 대표 이미지는 **쿠폰 스티커·링크 안내 카드가 아닌 숙소·현장 실사**만 쓴다.
  `choose_image()` 는 본문 사진이 500px 안팎으로 작아도 버리지 않고, 크기·비율·파일명
  (VEVENT·쿠폰·링크_안내 등)·앞 문단 신호로 배너를 걸러 **폴백까지 같은 규칙**을 적용한다.
- 기존 글의 글씨 썸네일을 다시 점검·교체할 때:
  `python3 scripts/fix_text_thumbs.py --slugs {slug},{slug}` (미리보기 `--dry-run --sheet out.jpg`,
  후보 전체 보기 `--show {slug}`, 특정 사진 지정 `--picks {slug}:{index}`).

