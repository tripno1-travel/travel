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

## 보존 항목

사이드바 4단, 실사 썸네일(no-referrer 3단 폴백), 애드센스(`ca-pub-7295173736023787`),
GA4(`G-MGH673Q42K`), 네이버 소유확인 메타, JSON-LD 는 지침 개편과 무관하게 그대로 유지합니다.
