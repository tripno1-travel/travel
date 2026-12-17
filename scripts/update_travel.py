#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
trip.infotoday.kr (tripno1-travel/travel) 증분 업데이트 스크립트

네이버 블로그 rkwhr83 의 새 여행 글만 골라
  - data.json 맨 앞에 항목 추가
  - /p/{slug}.html 상세 페이지 생성
  - sitemap.xml 에 URL 추가
만 수행한다. 기존 글·이미지·HTML 은 건드리지 않는다.

사용법
  python3 scripts/update_travel.py            # 실제 반영
  python3 scripts/update_travel.py --dry-run  # 변경 미리보기(파일 미기록)
  python3 scripts/update_travel.py --check    # 현재 저장소 정합성만 검사
  python3 scripts/update_travel.py --limit 1  # 이번 실행에서 최대 1건
"""

import argparse
import html as html_mod
import json
import os
import re
import subprocess
import struct
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zlib
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import ds_style as DS
import ds_style_build as DSB

ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))

BLOG_ID = "rkwhr83"
SITE = "https://trip.infotoday.kr"
BRAND = "인포투데이 트래블"
ADSENSE = "ca-pub-7295173736023787"
GA4_ID = "G-MGH673Q42K"
NAVER_VERIFY = "128a368c0faaa6ebb8a6f72405a31bb7eb9bd1a3"  # 네이버 서치어드바이저 소유확인
GA4_HEAD = (
    f'<script async src="https://www.googletagmanager.com/gtag/js?id={GA4_ID}"></script>'
    "<script>window.dataLayer=window.dataLayer||[];"
    "function gtag(){dataLayer.push(arguments);}"
    "gtag('js',new Date());"
    f"gtag('config','{GA4_ID}');</script>"
)
RSS_URL = f"https://rss.blog.naver.com/{BLOG_ID}.xml"

# --- 사이드바(메인·상세 공통) ---
COUPON_URL = "https://coupon.infotoday.kr/"
SIDEBAR_PICKS = [
    ("해외 겨울 추천 TOP 3", ["224503061453", "224501748780", "224501849439"]),
    ("국내 겨울 추천 TOP 3", ["224491204787", "224492239366", "224496857514"]),
]
AFF_BANNERS = [
    ("여기어때", "여기", "더블쿠폰 핫세일 · 숙소 할인",
     "https://yeogi.onelink.me/SECZ/0zsrrehe", "#ff2d78"),
    ("마이리얼트립", "마리", "지금특가 · 투어·숙소 특가",
     "https://myrealt.rip/1BYn23f", "#2f6bff"),
    ("아고다", "아고", "겨울 숙소 특가",
     "https://www.agoda.com/ko-kr/deals?cid=1935156", "#6b46e5"),
]
HERO_FALLBACK = "/images/hero.jpg"

# 대표 이미지에서 걸러야 하는 것들 (제목 카드·안내 배너·제휴 카드)
# 1) 1번째 이미지는 글 제목을 얹은 카드인 경우가 거의 전부 → 후보에서 제외
# 2) 이미지 바로 앞 문단이 안내 문구면 배너 → 제외
NOTICE_PATTERNS = (
    "자세한 정보는", "자세한 내용은", "아래의 링크", "아래 링크", "링크를 확인",
    "확인해주세요", "확인해 주세요", "포스텔", "쿠폰 받으러", "최저가로",
    "지금 바로 확인", "예약하러 가기", "할인 쿠폰",
)
# 대표로 쓰지 않는 '설명용 이미지' 신호 — 이미지 바로 앞 문단 기준
# (진열대·가격표·요금표·지도·화면 캡처·2분할 비교 콜라주)
IMAGE_BLOCK_PATTERNS = NOTICE_PATTERNS + (
    "진열", "매대", "매장", "쇼핑몰", "가격표", "요금표", "요금 안내", "금액",
    "할인가", "표로 정리", "정리표", "일정표", "시간표", "노선도", "지도", "약도",
    "캡처", "화면", "스크린", "앱에서", "예약 화면", "이벤트", "공지", "포스터",
    "비교표", "체크리스트", "왼쪽", "오른쪽", "전/후", "위 사진", "아래 사진",
    "아래 표", "표와 같", "한눈에 보", "지도로", "화면을", "캡처한", "진열된",
)
# 파일명에 이런 말이 들어간 이미지는 대표로 쓰지 않는다(쿠폰 스티커·안내 카드)
THUMB_BAD_NAME = (
    "vevent", "제목_없는", "제목없는", "링크_안내", "쿠폰", "coupon", "할인", "배너",
    "banner", "이벤트", "카드뉴스", "파트너스", "로고", "logo", "프로필",
)
# 여러 글에서 반복되는 안내·제휴 카드의 실제 원본 크기
BANNER_SIZES = {(1288, 1221), (1254, 1254), (503, 301), (1272, 999), (926, 668),
                (1200, 1200), (1080, 1080), (1200, 628), (1200, 630), (1200, 675)}
# '이 포스팅은 파트너스 일환으로 판매 발생 시 수정의 수수료를 지급받습니다' 고지 배너.
# 네이버 블로그가 본문 맨 앞에 넣는 카드로, 503x301로 들어온다(2026-12-14 실측).
# 자동 수집이 이 이미지를 대표로 뽑으면 목록 카드·상세 히어로가 통지문이 된다.
BANNER_SIZE_PARTNER = {(503, 301)}


def is_square_card(w, h, min_w=800):
    """정사각형(1080x1080) 이미지는 글씨 카드일 가능성이 높다.

    예나님 블로그의 제목·정보 카드는 거의 전부 1080x1080이다(2026-12-14 전수 확인).
    실사 사진이 정사각형인 경우는 거의 없어, 목록 카드 대표로는 쓰지 않는다.
    """
    if not w or not h:
        return False
    return w >= min_w and abs(w - h) <= max(3, w * 0.02)
# 숙소 글에서 대표로 쓰면 좋은 사진 / 피할 사진의 앞 문단 신호
STAY_GOOD = ("객실", "룸", "침대", "외관", "전경", "로비", "수영장", "테라스", "뷰")
STAY_BAD = ("음식", "메뉴", "조식", "뷔페", "디저트", "커피", "간판", "주차")

# 테마 화보 풀 — images/photo-pool/<테마>-N.jpg (Unsplash·Pexels License: 상업적 이용 무료)
# 제목에 아래 말이 있으면 그 테마 화보를 대표로 쓴다(위에서부터 우선).
POOL_DIR = ROOT / "images" / "photo-pool"
POOL_URL = SITE + "/images/photo-pool/"
POOL_THEMES = (
    ("ski", ("스키", "스노보드", "스키복", "보드복", "리프트권", "슬로프", "설원")),
    ("gondola", ("곤돌라", "케이블카", "삭도", "로프웨이")),
    ("rental", ("렌탈", "장비 대여", "장비대여")),
)
# 온천·료칸 글은 풀을 쓰지 않는다 (2026-12-10).
# 풀 사진은 특정 숙소와 무관한 일반 스톡이라 글 속 실제 온천·노천탕 사진보다
# 엉뚱해 보인다("온천을 뽑아야지, 엉뚱한 걸 뽑고 있어"). 온천·노천탕·료칸 글은
# 본문 사진(글에서 직접 찍거나 고른 온천 사진)을 대표로 쓴다.
# 테마 사이 대체 없음 — 다른 나라 간판·랜드마크가 찍힌 사진이 국내 글에 걸리지 않게 한다.
# (필요해지면 {"온천": ("onsen", "ryokan")} 처럼 추가)
POOL_FALLBACK = {}

# 예나님 지시로 사이트에서 영구 삭제한 글 — 자동 수집이 다시 넣지 않는다.
REMOVED_SLUGS = {
    "224506562287",  # 겨울 거실 단모 러그 카페트 추천 후기 (2026-12-09 삭제)
    # 2026-12-14 여행 사이트 정리(숙소·투어·축제만 남김) — 자동 수집 재유입 차단
    "224506991877",
    "224502896323",
    "224496452272",
    "224494857136",
    "224492208754",
    "224492188896",
    "224490608623",
    "224489989926",
    "224489905274",
    "224489664904",
    "224489532689",
    "224488088739",
    "224487972501",
    "224487061375",
    "224487040500",
    "224486844057",
    "224486327456",
    "224485814693",
    "224485811195",
    "224485806449",
    "224485068651",
    "224484448471",
    "224484101529",
    "224482362558",
    "224473483939",
    "224473214479",
    "224478386454",
    "224472828012",
    "224476211732",
    "224472326390",
    "224472095005",
    "224471676694",
    "224470496236",
    "224470277051",
    "224469360688",
    "224468676312",
    "224468638181",
    "224468623667",
    "224467698352",
    "224466581883",
    "224466568193",
    "224465265538",
    "224461364146",
    "224461322664",
    "224461127124",
    "224460524636",
    "224460508049",
    "224455963130",
    "224455980757",
    "224455816989",
    "224452226645",
    "224450470757",
    "224446855130",
    "224443905539",
    "224440583830",
    "224440574493",
    "224440564449",
    "224440557716",
    "224440542181",
    "224440507486",
    "224437344860",
    "224437329537",
    "224437274276",
    "224435715805",
    "224435691914",
    "224435666533",
    "224432077906",
    "224430583298",
    "224424655033",
    "224421217140",
    "224421175349",
    "224420440930",
    "224420418021",
    "224420330993",
    "224420303409",
    "224420261705",
    "224419854981",
    "224418997649",
    "224417934397",
    "224417742749",
    "224417711454",
    "224416567431",
    "224416326949",
    "224416180908",
    "224416178082",
    "224415509283",
    "224415149224",
    "224414345779",
    "224414311937",
    "224413052771",
    "224413022714",
    "224412996180",
    "224412900221",
    "224412864343",
    "224412704937",
    "224412678751",
    "224411857422",
    "224411807099",
    "224411755234",
    "224411630813",
    "224411607009",
    "224411549478",
    "224409788927",
    "224409776787",
    "224409756219",
    "224409733927",
    "224409409869",
    "224409389452",
    "224408738372",
    "224408357753",
    "224407390219",
    "224406288052",
    "224405801372",
    "224405073684",
    "224403839247",
    "224403789714",
    "224398904140",
    "224398878507",
    "224398770810",
    "224398586234",
    "224397866388",
    "224397799580",
    "224396465308",
    "224394499449",
    "224393714665",
    "224393677789",
    "224392538097",
    "224392518137",
    "224392142548",
    "224392094213",
    "224390903449",
    "224389860324",
    "224389810954",
    "224388671000",
    "224387618757",
    "224386948545",
    "224386922495",
    "224381190563",
    "224379783114",
    "224379055513",
    "224378929238",
    "224377733964",
    "224377696770",
    "224376784843",
    "224376575468",
    "224376534522",
    "224375673517",
    "224375544327",
    "224374227557",
    "224374170509",
    "224374113482",
    "224374036345",
    "224371994244",
    "224371005930",
    "224370941661",
    "224370884745",
    "224367915976",
    "224362674819",
    "224362152271",
    "224359814263",
    "224355735280",
    "224353586319",
    "224353570261",
    "224353534931",
    "224353512778",
    "224351897854",
    "224351711212",
    "224351437115",
    "224351417677",
    "224351102132",
    "224349632636",
    "224349608446",
    "224348589204",
    "224348506859",
    "224347469568",
    "224347294381",
    "224346260292",
    "224346107985",
    "224344413880",
    "224344293234",
    "224342793383",
    "224342772439",
    "224340926075",
    "224340921216",
    "224340906541",
    "224337250296",
    "224337232854",
    "224332282706",
    "224332162799",
    "224332078241",
    "224329294092",
    "224329290170",
    "224329287069",
    "224329283676",
    "224329281067",
    "224329276999",
    "224329272685",
    "224327450275",
    "224327427622",
    "224327412455",
    "224327392793",
    "224326351995",
    "224325115855",
    "224323756939",
    "224322872505",
    "224322122128",
    "224321895055",
    "224319305342",
    "224315769366",
    "224314961070",
    "224314172686",
    "224313798030",
    "224312701588",
    "224312619210",
    "224311104295",
    "224311079096",
    "224307063082",
    "224306993664",
    "224306272159",
    "224304290568",
    "224304242883",
    "224302127178",
    "224298471721",
    "224297337327",
    "224293865909",
    "224281196893",
    "224281177247",
    "224281157043",
    "224279413831",
    "224278702902",
    "224272915778",
    "224272889421",
    "224272630397",
    "224272601855",
    "224272579453",
    "224271102085",
    "224270763042",
    "224270726372",
    "224270710489",
    "224270687697",
    "224270648884",
    "224270625310",
    "224270577401",
    "224270439128",
    "224268295868",
    "224268200108",
    "224267980296",
    "224258656811",
    "224258058195",
    "224257787379",
    "224257765575",
    "224257203502",
    "224256235173",
    "224252555079",
    "224252308043",
    "224252214276",
    "224251733867",
    "224243858276",
    "224243831955",
    "224243670983",
    "224242780155",
    "224240663262",
    "224232849339",
    "224232717839",
    "224231760794",
    "224226965800",
    "224224928951",
    "224222690743",
    "224211822966",
    "224211821687",
    "224211770724",
    "224208826310",
    "224208786544",
    "224208045992",
    "224191739619",
    "224191715049",
    "224191697368",
    "224183181205",
    "224171850115",
    "224170736789",
    "224158623038",
    "224158473910",
    "224152506494",
    "224147907001",
    "224147610607",
    "224146851418",
    "224141684654",
    "224138384103",
    "224125626812",
    "224125275320",
    "224123542708",
    "224101342478",
    "224101177700",
    "224100705952",
    "224100365545",
    "224099698061",
    "224085680226",
    "224085314235",
    "224077019701",
    "224075227747",
    "224075141519",
    "224068496117",
    "224056737521",
    "224053371251",
    "224045823867",
    "224045754083",
    "224043720925",
    "224043693514",
    "224043096655",
    "224037849810",
    "224036774511",
    "224027378398",
    "224023525581",
    "224023077826",
    "224018013238",
    "224016704516",
    "224016464353",
    "224014050545",
    "224004577547",
    "224000267260",
    "223998632763",
    "223997611173",
    "223990359500",
    "223989740261",
    "223989266208",
    "223989099050",
    "223981608406",
    "223981444141",
    "223977410415",
    "223976229456",
    "223974974997",
    "223972276749",
    "223970886822",
    "223968395220",
    "223966505815",
    "223965960726",
    "223965824846",
    "223965468746",
    "223961714199",
    "223961448601",
    "223960922894",
    "223955293193",
    "223954327313",
    "223953022994",
    "223952893413",
    "223951803025",
    "223943326509",
    "223940717767",
    "223939593547",
    "223936283868",
    "223933613236",
    "223927851875",
    "223925437867",
    "223919860730",
    "223919063307",
    "223915755873",
    "223915542705",
    "223915524058",
    "223911498696",
    "223899029002",
    "223895125473",
    "223884107510",
    "223884031716",
    "223881224219",
    "223881110107",
    "223879997402",
    "223852272684",
    "223833109014",
    "223833068840",
    "223833052810",
    "223825423787",
    "223806337971",
    "223792716429",
    "223789014457",
    "223777215145",
    "223755705625",
    "223729696261",
    "223715496790",
    "223707401913",
    "223699480113",
    "223473857731",
    "223473765952",
    "223473172759",
    "223458224174",
    "223445649671",
    "223444397114",
    "223444306907",
    "223444222115",
    "223443730500",
    "223443471538",
    "223438318873",
    "223438269801",
    "223393079552",
    "223235172611",
    "223234181054",
    "223216035797",
    "223132235358",
    "223121618422",
    "223121589128",
    "223120917529",
    "223120863705",
    "223119283576",
    "223119255362",
    "222938102682",
    "222938071829",
    "222933800165",
    "222927697635",
    "222862337294",
    "222837322711",
    "222781112166",
    "222741832824",
    "222733318685",
    "222546217902",
    "222539891231",
    "222467164101",
    "222410993318",
    "222410886603",
    "222403246042",
    "222148800253",
    "222133377703",
    "222130091169",
    "222116321139",
    "222114357691",
    "221850851172",
    "221850805835",
    "221821532667",
    "221821060164",
    "221820333725",
    "221820243493",
    "221820179353",
    "221605558641",

}

UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
      "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 "
      "Mobile/15E148 Safari/604.1")

DATA_PATH = ROOT / "data.json"
SITEMAP_PATH = ROOT / "sitemap.xml"
P_DIR = ROOT / "p"
SNS_PATH = ROOT / "scripts" / "sns_numbers.json"

KEY_ORDER = ["t", "s", "c", "rg", "ci", "ty", "aff", "img", "timg", "url",
             "n", "gm", "vt", "insta_no", "ds", "kw", "slug"]

# ---------------------------------------------------------------------------
# 네트워크
# ---------------------------------------------------------------------------


def http_get(url, timeout=30, retries=3):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA,
                "Accept-Language": "ko-KR,ko;q=0.9",
                "Referer": "https://m.blog.naver.com/",
            })
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001
            last = exc
            if attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"요청 실패 {url}: {last}")


def decode(raw):
    for enc in ("utf-8", "euc-kr"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


# ---------------------------------------------------------------------------
# RSS / 글 목록
# ---------------------------------------------------------------------------


def parse_rss(xml_text):
    root = ET.fromstring(xml_text)
    posts = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        guid = (item.findtext("guid") or "").strip()
        desc = item.findtext("description") or ""
        pub = (item.findtext("pubDate") or "").strip()
        tags = []
        for tag_el in item.findall("tag"):
            for tok in (tag_el.text or "").split(","):
                tok = tok.strip()
                if tok and tok not in tags:
                    tags.append(tok)
        num = None
        for cand in (guid, link):
            m = re.search(r"/(\d{6,})(?:\?|$)", cand)
            if m:
                num = int(m.group(1))
                break
        if not num:
            continue
        img = ""
        m = re.search(r'<img[^>]+src="([^"]+)"', desc)
        if m:
            img = html_mod.unescape(m.group(1))
        published = None
        if pub:
            try:
                published = parsedate_to_datetime(pub).astimezone(KST)
            except Exception:  # noqa: BLE001
                published = None
        posts.append({
            "n": num, "title": title, "link": link, "img": img,
            "tags": tags, "published": published,
            "url": f"https://blog.naver.com/{BLOG_ID}/{num}",
        })
    # 최신순
    posts.sort(key=lambda p: (p["n"]), reverse=True)
    return posts


def fetch_title_list(pages=3):
    """RSS 가 비었거나 일부 누락됐을 때 쓰는 보조 목록 (PostTitleListAsync)."""
    posts = []
    for page in range(1, pages + 1):
        url = ("https://blog.naver.com/PostTitleListAsync.naver"
               f"?blogId={BLOG_ID}&viewdate=&currentPage={page}"
               "&categoryNo=0&parentCategoryNo=&countPerPage=5")
        try:
            text = decode(http_get(url, timeout=20))
        except Exception:  # noqa: BLE001
            break
        found = re.findall(
            r'"logNo":"(\d+)".*?"title":"([^"]*)".*?"addDate":"(\d{4})-(\d{2})-(\d{2})',
            text)
        if not found:
            break
        for log_no, title, y, mo, d in found:
            n = int(log_no)
            t = urllib_unquote(title)
            posts.append({
                "n": n, "title": t,
                "url": f"https://blog.naver.com/{BLOG_ID}/{n}",
                "img": "", "tags": [],
                "published": datetime(int(y), int(mo), int(d), 9, 0, tzinfo=KST),
            })
    return posts


def urllib_unquote(text):
    import urllib.parse
    return urllib.parse.unquote_plus(text).replace("+", " ")


# ---------------------------------------------------------------------------
# 여행 글 판별
# ---------------------------------------------------------------------------

# 제목에 있으면 무조건 여행 글이 아닌 신호 (앱테크·운세·퀴즈·환율·쇼핑·리빙)
TIER1_EXCLUDE = [
    "퀴즈", "정답", "운세", "띠별", "행운의 띠", "앱테크", "출석체크",
    "토스", "케이뱅크", "카카오뱅크", "카카오페이", "모니모", "모니스쿨",
    "이모지", "포인트 적립", "환율", "엔화", "달러", "금시세", "금값",
    "코스피", "코스닥", "나스닥", "주식", "ETF", "청약", "대출", "예금",
    "적금", "연말정산", "종합소득세", "지원금", "정부지원", "마운자로",
    "경량패딩", "패딩", "가습기", "난방텐트", "난방 텐트", "크리스마스트리",
    "미용실", "과메기", "다이소", "올리브영", "김치냉장고", "로봇청소기",
    "공기청정기", "비데", "제습기", "빨래건조대", "수납장", "매트리스",
    "초음파 세척", "블로그 리포트",
]

# 여행 글에도 흔히 나오는 말 → 여행 신호가 함께 있을 때만 통과
TIER2_EXCLUDE = ["보험", "금리", "소멸", "마일리지", "쿠폰", "할인코드",
                 "할인 코드", "프로모션", "이벤트"]

# 판정을 흐리는 합성어는 미리 지운다 (포토스팟 → '토스' 오인 방지)
SAFE_COMPOUNDS = ["포토스팟", "포토존", "포토 스팟"]

# 여행 글이 아닌 글을 거르는 데 쓰는 보조 목록 (본문 가중치용)
SOFT_EXCLUDE = ["환전", "마일리지", "적립", "이벤트"]

# 여행 글임을 알려주는 신호
TRAVEL_WORDS = [
    "여행", "투어", "숙소", "호텔", "리조트", "료칸", "온천", "펜션",
    "풀빌라", "게하", "호스텔", "민박", "숙박", "객실", "항공", "항공권",
    "공항", "이심", "유심", "로밍", "관광", "축제", "명소", "일루미네이션",
    "벚꽃", "단풍", "렌터카", "패스", "티켓", "입장권", "크루즈", "시티투어",
    "버스투어", "당일치기", "1박2일", "2박3일", "여행지", "코스", "맛집",
    "카페", "해변", "해수욕장", "스키장", "캠핑", "글램핑", "디즈니",
    "유니버설", "USJ", "에버랜드", "롯데월드", "수족관", "박물관", "전망대",
    "마켓", "크리스마스", "야경", "배편", "페리", "KTX", "기차", "열차",
    "주차", "짐보관", "사우나", "스파", "가볼만한", "나들이", "드라이브",
    "워터파크", "비행기", "템플스테이", "스키", "리프트", "계곡", "야시장",
    "놀이공원", "캠핑장", "차박", "수영장", "서핑", "요트", "섬여행", "호캉스",
    "입장료", "레고랜드", "캐리비안베이", "고속도로", "시외버스", "공항버스",
    "여권", "노면전차", "전차", "유람선",
]

# 당일치기·투어 글이 '여행 정보'로 흘러가지 않게 하는 유형 신호
TYPE_TOUR = ["투어", "티켓", "입장권", "패스", "이심", "유심", "로밍",
             "렌터카", "크루즈", "픽업", "버스투어", "시티투어", "열차",
             "스카이라이너", "디즈니", "유니버설", "USJ", "에버랜드",
             "롯데월드", "공항철도", "철도패스", "JR패스", "관광버스"]
TYPE_STAY = ["숙소", "호텔", "리조트", "료칸", "펜션", "풀빌라", "게하",
             "호스텔", "민박", "숙박", "객실", "글램핑", "캠핑장", "온천숙",
             "한옥스테이", "독채"]
TYPE_SPOT = ["축제", "명소", "일루미네이션", "벚꽃", "단풍", "불꽃",
             "야경", "가볼만한 곳", "관광지", "랜드마크", "전망대", "해수욕장",
             "해변", "수족관", "테마파크", "공원", "여행지", "여행 코스", "당일치기",
             "나들이", "트레킹"]


def _has_anchor(text):
    """여행 글임을 확실히 알려주는 단어(유형·지역)가 있는지."""
    for w in TRAVEL_WORDS:
        if w in text:
            return True
    for rule in REGION_RULES:
        for key in rule["keys"]:
            if key in text:
                return True
    return False


def is_travel(title, tags, body_head=""):
    """제목의 강한 비여행 신호는 바로 제외하고, 나머지는 여행 신호 점수로 판단."""
    clean_title = title
    for comp in SAFE_COMPOUNDS:
        clean_title = clean_title.replace(comp, "")
    for w in TIER1_EXCLUDE:
        if w in clean_title:
            return False
    if not _has_anchor(clean_title):
        for w in TIER2_EXCLUDE:
            if w in clean_title:
                return False

    text = clean_title + " " + " ".join(tags) + " " + body_head[:400]
    score = 0
    for w in TRAVEL_WORDS:
        if w in text:
            score += 2
        if w in clean_title:
            score += 2
    for rule in REGION_RULES:
        for key in rule["keys"]:
            if key in clean_title:
                score += 4
                break
            if any(key in t for t in tags):
                score += 2
                break
            if key in body_head:
                score += 1
                break
    for w in SOFT_EXCLUDE:
        if w in clean_title:
            score -= 2
    return score >= 4


# ---------------------------------------------------------------------------
# 지역 / 유형 추론
# ---------------------------------------------------------------------------

REGION_RULES = [
    # ---- 일본 ----
    {"keys": ["삿포로", "홋카이도", "오타루", "비에이", "후라노", "아사히카와",
              "하코다테", "노보리베쓰", "죠잔케이"], "s": "해외", "c": "일본",
     "rg": "일본", "ci": "삿포로"},
    {"keys": ["가와구치코", "가와구치호", "후지산", "야마나카호", "오이시공원",
              "시라이토", "아라쿠라야마"], "s": "해외", "c": "일본",
     "rg": "일본", "ci": "가와구치코"},
    {"keys": ["시즈오카", "하코네", "이즈"], "s": "해외", "c": "일본",
     "rg": "일본", "ci": "시즈오카"},
    # '디즈니랜드'는 도시 이름이 아니라 테마파크 이름이다. 여기에 두면
    # '홍콩 디즈니랜드'가 일본·도쿄로 분류된다(2026-12-14 발견). 도시 규칙에서 빼고
    # 아래 '디즈니(도시 없음)' 규칙에서만 일본으로 본다.
    {"keys": ["도쿄", "신주쿠", "시부야", "나리타", "하네다", "우에노",
              "아사쿠사", "긴자", "오다이바",
              "하라주쿠", "이케부쿠로"], "s": "해외", "c": "일본",
     "rg": "일본", "ci": "도쿄"},
    {"keys": ["오사카", "교토", "나라", "고베", "아라시야마", "유니버설",
              "도톤보리", "난바", "우메다", "아리마온천"], "s": "해외",
     "c": "일본", "rg": "일본", "ci": "오사카"},
    # 유후인은 오이타현 소재지만 검색 노출(구글·GPT)을 위해 도시 태그를 '유후인'으로 통일한다
    # (2026-12-16 예나님 확정). 후쿠오카 규칙보다 먼저 두어 '후쿠오카 유후인' 제목도 유후인으로 잡는다.
    {"keys": ["유후인"], "s": "해외", "c": "일본", "rg": "일본", "ci": "유후인"},
    {"keys": ["후쿠오카", "기타큐슈", "하카타", "모지코", "고쿠라", "벳푸",
              "구로카와", "하우스텐보스", "나가사키", "구마모토",
              "가고시마", "오이타", "벳푸"], "s": "해외", "c": "일본",
     "rg": "일본", "ci": "후쿠오카"},
    {"keys": ["오키나와", "나하", "이시가키", "미야코지마", "세소코"], "s": "해외",
     "c": "일본", "rg": "일본", "ci": "오키나와"},
    {"keys": ["마쓰야마", "도고온천", "오즈", "우치코", "시모나다", "이마바리"],
     "s": "해외", "c": "일본", "rg": "일본", "ci": "마쓰야마"},
    {"keys": ["나고야", "다카야마", "시라카와고", "기후", "기후현"], "s": "해외",
     "c": "일본", "rg": "일본", "ci": "나고야"},
    {"keys": ["니가타", "사도가", "나에바"], "s": "해외", "c": "일본",
     "rg": "일본", "ci": "니가타"},
    {"keys": ["요나고", "돗토리", "시마네", "마쓰에", "이즈모"], "s": "해외",
     "c": "일본", "rg": "일본", "ci": "요나고"},
    {"keys": ["센다이", "긴잔온천", "야마가타", "미야기"], "s": "해외",
     "c": "일본", "rg": "일본", "ci": "기타"},
    {"keys": ["일본", "japan"], "s": "해외", "c": "일본", "rg": "일본",
     "ci": "전체"},
    # ---- 태국 ----
    {"keys": ["방콕", "파타야", "아유타야"], "s": "해외", "c": "태국",
     "rg": "태국", "ci": "방콕"},
    {"keys": ["치앙마이", "치앙라이"], "s": "해외", "c": "태국", "rg": "태국",
     "ci": "치앙마이"},
    {"keys": ["푸켓", "피피섬", "카오락"], "s": "해외", "c": "태국", "rg": "태국",
     "ci": "푸켓"},
    {"keys": ["태국", "끄라비", "코사무이"], "s": "해외", "c": "태국",
     "rg": "태국", "ci": "전체"},
    # ---- 동남아·아시아 ----
    {"keys": ["다낭", "호이안", "하노이", "호치민", "푸꾸옥", "나트랑",
              "사파", "하롱베이"], "s": "해외", "c": "베트남", "rg": "아시아",
     "ci": "다낭"},
    {"keys": ["타이베이", "가오슝", "타이중", "지우펀", "화롄"], "s": "해외",
     "c": "대만", "rg": "아시아", "ci": "타이베이"},
    {"keys": ["홍콩", "침사추이", "란타우"], "s": "해외", "c": "홍콩",
     "rg": "아시아", "ci": "홍콩"},
    {"keys": ["마카오"], "s": "해외", "c": "마카오", "rg": "아시아",
     "ci": "마카오"},
    {"keys": ["싱가포르", "센토사"], "s": "해외", "c": "싱가포르",
     "rg": "아시아", "ci": "싱가포르"},
    {"keys": ["코타키나발루", "쿠알라룸푸르", "말레이시아", "랑카위"], "s": "해외",
     "c": "말레이시아", "rg": "아시아", "ci": "코타키나발루"},
    {"keys": ["몽골", "울란바토르", "테를지"], "s": "해외", "c": "몽골",
     "rg": "아시아", "ci": "몽골"},
    {"keys": ["세부", "보라카이", "보홀", "필리핀", "마닐라"], "s": "해외",
     "c": "필리핀", "rg": "아시아", "ci": "세부"},
    {"keys": ["발리", "인도네시아", "자카르타"], "s": "해외", "c": "인도네시아",
     "rg": "아시아", "ci": "발리"},
    {"keys": ["씨엠립", "캄보디아", "앙코르와트"], "s": "해외", "c": "캄보디아",
     "rg": "아시아", "ci": "씨엠립"},
    {"keys": ["상하이", "베이징", "칭다오", "시안", "장자제", "중국"], "s": "해외",
     "c": "중국", "rg": "아시아", "ci": "전체"},
    {"keys": ["아시아", "동남아"], "s": "해외", "c": "기타", "rg": "아시아",
     "ci": "전체"},
    # ---- 유럽 ----
    {"keys": ["바르셀로나", "마드리드", "세비야", "그라나다", "스페인"], "s": "해외",
     "c": "스페인", "rg": "유럽", "ci": "바르셀로나"},
    {"keys": ["파리", "니스", "프랑스"], "s": "해외", "c": "프랑스",
     "rg": "유럽", "ci": "파리"},
    {"keys": ["로마", "베네치아", "밀라노", "피렌체", "이탈리아"], "s": "해외",
     "c": "이탈리아", "rg": "유럽", "ci": "로마"},
    {"keys": ["프라하", "체코"], "s": "해외", "c": "체코", "rg": "유럽",
     "ci": "프라하"},
    {"keys": ["비엔나", "빈", "할슈타트", "오스트리아"], "s": "해외",
     "c": "오스트리아", "rg": "유럽", "ci": "비엔나"},
    {"keys": ["이스탄불", "튀르키예", "터키", "카파도키아"], "s": "해외",
     "c": "튀르키예", "rg": "유럽", "ci": "이스탄불"},
    {"keys": ["런던", "영국"], "s": "해외", "c": "영국", "rg": "유럽",
     "ci": "런던"},
    {"keys": ["스위스", "취리히", "인터라켄"], "s": "해외", "c": "스위스",
     "rg": "유럽", "ci": "인터라켄"},
    {"keys": ["독일", "베를린", "뮌헨"], "s": "해외", "c": "독일",
     "rg": "유럽", "ci": "베를린"},
    {"keys": ["포르투갈", "리스본"], "s": "해외", "c": "포르투갈",
     "rg": "유럽", "ci": "리스본"},
    {"keys": ["크로아티아", "두브로브니크"], "s": "해외", "c": "크로아티아",
     "rg": "유럽", "ci": "두브로브니크"},
    {"keys": ["네덜란드", "암스테르담"], "s": "해외", "c": "네덜란드",
     "rg": "유럽", "ci": "암스테르담"},
    {"keys": ["그리스", "아테네", "산토리니"], "s": "해외", "c": "그리스",
     "rg": "유럽", "ci": "아테네"},
    {"keys": ["유럽"], "s": "해외", "c": "기타", "rg": "유럽", "ci": "전체"},
    # ---- 미주·오세아니아 ----
    {"keys": ["괌", "사이판", "하와이", "미국", "뉴욕", "로스앤젤레스",
              "라스베이거스", "샌프란시스코"], "s": "해외", "c": "미국",
     "rg": "미주·오세아니아", "ci": "미국"},
    {"keys": ["호주", "시드니", "멜버른", "골드코스트"], "s": "해외",
     "c": "호주", "rg": "미주·오세아니아", "ci": "호주"},
    {"keys": ["뉴질랜드", "오클랜드"], "s": "해외", "c": "뉴질랜드",
     "rg": "미주·오세아니아", "ci": "뉴질랜드"},
    {"keys": ["캐나다", "밴쿠버", "토론토"], "s": "해외", "c": "캐나다",
     "rg": "미주·오세아니아", "ci": "캐나다"},
    # ---- 국내 ----
    {"keys": ["서울", "홍대", "강남", "명동", "여의도", "잠실", "성수",
              "을지로", "북촌", "한남", "경복궁", "남산", "광화문", "한강",
              "북한산", "익선동", "연남", "망원", "건대", "노원", "동대문"],
     "s": "국내",
     "c": "국내", "rg": "서울", "ci": "서울"},
    {"keys": ["인천", "송도", "강화도", "영종도", "을왕리", "월미도",
              "소래포구"], "s": "국내", "c": "국내", "rg": "인천", "ci": "인천"},
    {"keys": ["에버랜드", "용인", "이천", "포천", "가평", "파주", "양평",
              "오산", "의왕", "남양주", "하남", "김포", "안산", "화성",
              "여주", "경기 광주", "수원", "광명", "부천", "고양", "양주",
              "시흥", "평택", "안성", "구리", "과천", "화담숲", "곤지암",
              "오이도", "대부도"], "s": "국내",
     "c": "국내", "rg": "경기", "ci": "경기"},
    {"keys": ["강릉", "속초", "춘천", "평창", "홍천", "양양", "인제", "동해",
              "태백", "원주", "정선", "화천", "철원", "설악산", "알펜시아",
              "비발디파크", "웰리힐리", "용평", "휘닉스파크", "오크밸리",
              "강원"], "s": "국내", "c": "국내", "rg": "강원", "ci": "강원"},
    {"keys": ["제주", "서귀포", "애월", "협재", "성산", "중문", "우도",
              "한라산", "제주도"], "s": "국내", "c": "국내", "rg": "제주",
     "ci": "제주"},
    {"keys": ["부산", "해운대", "광안리", "기장", "경주", "포항", "안동",
              "대구", "울산", "김해", "거제", "통영", "남해", "진주", "창원",
              "양산", "문경", "청도", "구미", "영주", "울진", "하동", "김천",
              "밀양", "사천", "거창", "경상"], "s": "국내", "c": "국내",
     "rg": "경상", "ci": "부산"},
    {"keys": ["전주", "군산", "익산", "목포", "여수", "순천", "광주", "담양",
              "보성", "완도", "진도", "남원", "무주", "부안", "고창", "정읍",
              "해남", "강진", "영암", "덕유산", "전라", "전북", "전남"],
     "s": "국내", "c": "국내", "rg": "전라", "ci": "전라"},
    {"keys": ["대전", "청주", "충주", "제천", "단양", "태안", "보령", "아산",
              "공주", "부여", "서산", "당진", "괴산", "천안", "세종", "음성",
              "진천", "옥천", "영동", "충청", "충북", "충남"],
     "s": "국내", "c": "국내", "rg": "충청", "ci": "충청"},
    # 도시 이름 없이 '디즈니랜드·디즈니씨'만 있는 제목은 일본(도쿄)으로 본다.
    # 홍콩·싱가포르처럼 나라 규칙이 먼저 잡히는 글은 그 나라가 이긴다(같은 점수면 앞 규칙).
    {"keys": ["디즈니랜드", "디즈니씨", "디즈니 씨", "도쿄디즈니"], "s": "해외",
     "c": "일본", "rg": "일본", "ci": "도쿄"},
]

DOMESTIC_CITY = {
    "서울": "서울", "인천": "인천", "부산": "부산", "경주": "경주",
    "강릉": "강릉", "속초": "속초", "여수": "여수", "전주": "전주",
    "군산": "군산", "목포": "목포", "포항": "포항", "안동": "안동",
    "대구": "대구", "대전": "대전", "울산": "울산", "춘천": "춘천",
    "평창": "평창", "제주": "제주", "서귀포": "서귀포", "태안": "태안",
    "보령": "보령", "이천": "이천", "용인": "용인", "포천": "포천",
    "가평": "가평", "오산": "오산", "의왕": "의왕", "양평": "양평",
}


def infer_meta(title, tags, body_head=""):
    body = body_head or ""
    best = None
    best_score = 0
    for idx, rule in enumerate(REGION_RULES):
        score = 0
        for key in rule["keys"]:
            if key in title:
                score += 6
            if any(key in t for t in tags):
                score += 3
            if key in body:
                score += 1
        if score > best_score:
            best_score = score
            best = (idx, rule)
    if best is None:
        return {"s": "기타", "c": "기타", "rg": "공통", "ci": "기타"}
    rule = dict(best[1])
    # 국내는 도시명을 조금 더 구체적으로
    if rule["s"] == "국내":
        for city, ci in DOMESTIC_CITY.items():
            if city in title:
                rule["ci"] = ci
                break
    return {"s": rule["s"], "c": rule["c"], "rg": rule["rg"], "ci": rule["ci"]}


def infer_type(title, tags, body_head=""):
    text = title + " " + " ".join(tags) + " " + (body_head or "")[:600]
    scores = {
        "숙소": sum(2 for w in TYPE_STAY if w in text),
        "투어·티켓": sum(2 for w in TYPE_TOUR if w in text),
        "축제·명소": sum(2 for w in TYPE_SPOT if w in text),
    }
    # 제목 가중치
    for w in TYPE_STAY:
        if w in title:
            scores["숙소"] += 3
    for w in TYPE_TOUR:
        if w in title:
            scores["투어·티켓"] += 3
    for w in TYPE_SPOT:
        if w in title:
            scores["축제·명소"] += 3
    # 공항 픽업·샌딩·리무진 등 이동 서비스는 숙소가 아닌 투어·티켓으로 분류한다
    if "공항" in title and any(w in title for w in ("픽업", "샌딩", "리무진", "공항택시",
                                                    "공항 택시", "공항버스", "공항 버스")):
        return "투어·티켓"
    best = max(scores, key=lambda k: (scores[k], k == "투어·티켓"))
    if scores[best] == 0:
        return "여행 정보"
    return best


def infer_keywords(title, tags):
    out = []
    for t in tags:
        t = re.sub(r"[#\s]+", " ", t).strip()
        if t and t not in out:
            out.append(t)
    if len(out) < 5:
        # 제목에서 보조 키워드
        base = re.sub(r"[|｜\[\]()·,?!~'\"“”]", " ", title)
        for token in base.split():
            token = token.strip()
            if len(token) >= 2 and token not in out and not token.isdigit():
                out.append(token)
            if len(out) >= 5:
                break
    return out[:5]


# ---------------------------------------------------------------------------
# 본문 파싱
# ---------------------------------------------------------------------------

NOISE_PATTERNS = [
    "바로가기", "쿠폰 받아", "할인 쿠폰", "최저가 보기", "이웃추가", "서이추",
    "맞구독", "구독하기", "공감 버튼", "댓글", "제휴", "수수료를", "리워드",
    "아래 표", "표에서", "지금 확인", "구매하러", "예약하러", "다운받으러",
    "여기서 잠깐", "공유하기", "URL", "http", "본문 바로", "카톡", "문의",
]


def clean_line(line):
    line = line.replace("\u200b", "").replace("\xa0", " ")
    line = line.replace("**", "")
    line = re.sub(r"\s+", " ", line).strip()
    return line


def is_noise(line):
    if not line:
        return True
    if not re.search(r"[가-힣]", line):
        return True
    if line.startswith("#"):
        return True
    if len(line) <= 3:
        return True
    for pat in NOISE_PATTERNS:
        if pat in line and len(line) < 70:
            return True
    for pat in ("할인쿠폰", "할인 쿠폰", "최저가로", "쿠폰 적용", "최저가 예약",
                "쿠폰은", "구매 링크", "제휴 링크", "파트너스"):
        if pat in line:
            return True
    for emo in ("🔻", "⬇️", "💕", "👉", "⭐"):
        if emo in line and len(line) < 40:
            return True
    return False


def parse_post_html(raw_html):
    """글 HTML → ({'blocks': [...], 'images': [...], 'links': [...]})"""
    text = raw_html
    idx = text.find("se-main-container")
    if idx > 0:
        text = text[idx:]
    parts = re.split(r'(?=<div class="se-component )', text)

    blocks = []
    images = []
    links = []
    last_text = ""

    for part in parts[1:]:
        m = re.match(r'<div class="se-component ([^"]*)"', part)
        cls = m.group(1) if m else ""
        first = cls.split()[0] if cls else ""

        for lm in re.finditer(r'"link"\s*:\s*"([^"]+)"', part):
            u = html_mod.unescape(lm.group(1)).strip()
            if u and u not in links:
                links.append(u)

        if "se-image" in first:
            sm = re.search(r'"src"\s*:\s*"([^"]+)"', part, re.S)
            wm = re.search(r'"originalWidth"\s*:\s*"(\d+)"', part)
            hm = re.search(r'"originalHeight"\s*:\s*"(\d+)"', part)
            if sm:
                src = html_mod.unescape(sm.group(1))
                w = int(wm.group(1)) if wm else 0
                h = int(hm.group(1)) if hm else 0
                images.append({"src": src, "w": w, "h": h, "prev": last_text})
            continue

        if first in ("se-oglink", "se-video", "se-map", "se-table",
                     "se-horizontalLine", "se-sticker", "se-link",
                     "se-code", "se-file", "se-material", "se-div"):
            continue

        if first in ("se-text", "se-quotation"):
            ps = re.findall(
                r'<p[^>]*class="se-text-paragraph[^"]*"[^>]*>(.*?)</p>',
                part, re.S)
            pieces = []
            for p in ps:
                raw_line = re.sub(r"<br\s*/?>", " ", p)
                raw_line = re.sub(r"<[^>]+>", "", raw_line)
                raw_line = html_mod.unescape(raw_line)
                raw_line = clean_line(raw_line)
                if raw_line:
                    pieces.append(raw_line)
            last_text = (" ".join(pieces))[:160]
            line = clean_line(" ".join(pieces))
            if not line:
                continue
            if first == "se-quotation":
                if re.search(r"[가-힣]", line):
                    blocks.append({"type": "heading", "text": line})
                continue
            if is_noise(line):
                continue
            blocks.append({"type": "para", "text": line})
            continue
    return {"blocks": blocks, "images": images, "links": links}


AFF_HOSTS = ("3ha.in", "myrealt.rip", "myrealtrip", "yeogi.onelink.me",
             "agoda.com", "klook.com", "trip.com", "expedia", "booking.com",
             "airbnb", "yanolja", "naver.me", "coupon.infotoday.kr")


def pick_affiliate(links):
    for u in links:
        low = u.lower()
        if any(h in low for h in AFF_HOSTS):
            if "blog.naver.com" in low:
                continue
            return u
    return ""


def normalize_img(url):
    if not url:
        return ""
    url = url.split("?")[0]
    url = url.replace("https://blogthumb.pstatic.net/", "https://postfiles.pstatic.net/")
    url = url.replace("https://blogfiles.pstatic.net/", "https://postfiles.pstatic.net/")
    url = url.replace("https://mblogthumb-phinf.pstatic.net/", "https://postfiles.pstatic.net/")
    if url.endswith("/thumb.jpg"):
        # 본문 썸네일 경로는 원본 파일명(image.png)으로 바꿔야 404 없이 열린다
        url = url[: -len("/thumb.jpg")] + "/image.png"
    return url + "?type=w3840"


def thumb_fallback(url):
    if not url:
        return ""
    path = url.split("?")[0]
    path = path.replace("https://postfiles.pstatic.net/", "https://blogthumb.pstatic.net/")
    return path + "?type=w2"


def img_key(url):
    return url.split("pstatic.net/", 1)[-1].split("?")[0]


def theme_for(title, tags):
    """글 제목·태그 → 화보 풀 테마 키 (없으면 빈 문자열)."""
    text = title + " " + " ".join(tags or [])
    for theme, keys in POOL_THEMES:
        if any(k in text for k in keys):
            return theme
    return ""


def pool_image(theme, slug, used=()):
    """테마 화보 풀에서 한 장 고른다.

    대체 테마(온천↔료칸)의 사진까지 합쳐 고르고, 이미 다른 글 카드에 쓴 사진은
    뒤로 미룬다(같은 화면 중복 방지). 그래도 같으면 slug 해시 순서로 돌린다.
    """
    if not theme:
        return ""
    files = []
    for t in POOL_FALLBACK.get(theme, (theme,)):
        files += sorted(POOL_DIR.glob(f"{t}-*.jpg"))
    if not files:
        return ""
    start = zlib.crc32(str(slug).encode("utf-8"))
    ranked = sorted(
        enumerate(files),
        key=lambda kv: ((POOL_URL + kv[1].name) in used, (kv[0] - start) % len(files)))
    return POOL_URL + ranked[0][1].name


def image_size(raw):
    """이미지 바이트 → (가로, 세로). JPEG·PNG·WebP 헤더만 읽는다."""
    try:
        if raw[:8] == b"\x89PNG\r\n\x1a\n":
            w, h = struct.unpack(">II", raw[16:24])
            return int(w), int(h)
        if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
            chunk = raw[12:16]
            if chunk == b"VP8X":
                w = 1 + int.from_bytes(raw[24:27], "little")
                h = 1 + int.from_bytes(raw[27:30], "little")
                return w, h
            if chunk == b"VP8 ":
                w = int.from_bytes(raw[26:28], "little") & 0x3FFF
                h = int.from_bytes(raw[28:30], "little") & 0x3FFF
                return w, h
            return 0, 0
        if raw[:2] == b"\xff\xd8":
            i = 2
            while i + 9 < len(raw):
                if raw[i] != 0xFF:
                    i += 1
                    continue
                marker = raw[i + 1]
                if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                seg = int.from_bytes(raw[i + 2:i + 4], "big")
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                              0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h = int.from_bytes(raw[i + 5:i + 7], "big")
                    w = int.from_bytes(raw[i + 7:i + 9], "big")
                    return w, h
                i += 2 + seg
    except Exception:  # noqa: BLE001
        pass
    return 0, 0


def product_image(aff_url, title=""):
    """제휴 상품·공식 페이지의 og:image — 글 제목과 같은 상품일 때만 쓴다.

    아무 제휴 링크나 열어 og:image 를 그대로 쓰면 다른 지역·다른 상품 사진이
    카드에 걸린다(예: 쿠폰 사이트 배너의 삿포로 사진).
    그래서 og:title 이 글 제목과 두 단어 이상 겁치고, 가로 800px 이상일 때만 사용한다.
    """
    if not aff_url or not aff_url.startswith("http"):
        return ""
    try:
        page = decode(http_get(aff_url, timeout=20, retries=1))
    except Exception:  # noqa: BLE001
        return ""
    og_titles = re.findall(
        r'<meta[^>]+(?:property|name)=["\']og:title["\'][^>]+content=["\']([^"\']+)', page, re.I)
    stem = {w for w in re.split(r"[^가-힣A-Za-z0-9]+", title) if len(w) >= 2}
    gate = {w for w in re.split(r"[^가-힣A-Za-z0-9]+", " ".join(og_titles)) if len(w) >= 2}
    if len(stem & gate) < 2:
        return ""
    cands = re.findall(
        r'<meta[^>]+(?:property|name)=["\']og:image["\'][^>]+content=["\']([^"\']+)', page,
        re.I)
    cands += re.findall(
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']og:image["\']', page,
        re.I)
    for u in cands[:2]:
        u = html_mod.unescape(u.strip())
        if not u.startswith("http"):
            continue
        try:
            raw = http_get(u, timeout=20, retries=1)
        except Exception:  # noqa: BLE001
            continue
        w, h = image_size(raw)
        if w >= 800 and h and 1.1 <= w / h <= 2.2:
            return u
    return ""


def choose_image(post, images, ty=""):
    """본문 2~5번째 중 '깔끔한 실사'를 고른다.

    글 제목을 얹은 1번째 카드, 안내·제휴 배너, 진열대·가격표·요금표·지도·화면 캡처·
    2분할 비교 콜라주(앞 문단에 그런 말이 붙은 이미지)는 대표로 쓰지 않는다.
    숙소 글은 객실·외관·전경 사진을 우선하고 음식 접사·간판은 뒤로 미룬다.

    예나님 지시(2026-12-12): 썸네일은 **쿠폰 스티커·글씨 카드가 아닌 숙소/현장 실사**.
    블로그 본문 사진은 500px 안팎으로 작은 경우가 많아, 크기 미달로 전부치고
    마지막 폴백에서 배너(링크 안내·쿠폰)가 잡히던 문제가 있었다. 폴백까지 같은
    배제 규칙을 적용하고, 파일명에 쿠폰·링크·이벤트가 들어간 이미지는 늘 뺀다.
    """
    def bad_name(im):
        name = urllib_unquote(im.get("src") or "").lower()
        if any(k in name for k in THUMB_BAD_NAME):
            return True
        return False

    def usable(im, idx, min_w=400):
        w, h = im.get("w") or 0, im.get("h") or 0
        if w < min_w:
            return False
        if idx == 0:  # 1번째 = 제목 카드
            return False
        if (w, h) in BANNER_SIZES or (w, h) in BANNER_SIZE_PARTNER:
            return False
        if is_square_card(w, h):  # 1080x1080 글씨 카드
            return False
        if h and w / h > 2.6:  # 너무 긴 파노라마·여러 장 이어붙인 띠
            return False
        if h and w / h < 0.6:  # 세로로 긴 카드뉴스
            return False
        if bad_name(im):
            return False
        prev = (im.get("prev") or "")
        if any(p in prev for p in IMAGE_BLOCK_PATTERNS):
            return False
        return True

    best, best_score = None, -99
    for idx, im in enumerate(images[:6]):
        if not usable(im, idx):
            continue
        w, h = im["w"], im.get("h") or 0
        ar = (w / h) if h else 1.0
        prev = (im.get("prev") or "")
        score = 0.0
        if w >= 1200:
            score += 4
        elif w >= 800:
            score += 3
        elif w >= 600:
            score += 2
        else:
            score += 1
        if 1.2 <= ar <= 2.0:
            score += 3          # 카드에 잘 맞는 가로 사진
        elif 0.8 <= ar < 1.2:
            score += 1.5
        elif ar > 2.4:
            score -= 1          # 너무 긴 파노라마
        if ty == "숙소":
            if any(k in prev for k in STAY_GOOD):
                score += 2      # 객실·외관·전경 우선
            if any(k in prev for k in STAY_BAD):
                score -= 2      # 음식 접사·간판·주차장
        score -= (idx - 1) * 0.5  # 가능하면 도입부 사진
        if score > best_score:
            best, best_score = im, score
    if best:
        return normalize_img(best["src"])

    # 폴백도 배너·카드·쿠폰 스티커를 뺀 본문 사진에서만 고른다 (2026-12-12)
    for min_w in (600, 400):
        for idx, im in enumerate(images):
            if not usable(im, idx, min_w=min_w):
                continue
            return normalize_img(im["src"])
    # 여기까지 왔으면 본문에 쓸 만한 실사가 없다. 1번째(제목 카드)·고지 배너로
    # 되돌아가면 목록 카드가 안내문이 되므로(2026-12-14 롯데월드 사고) 쓰지 않는다.
    return ""


def finalize_image(post, parsed, aff, title, used=()):
    """대표 이미지 확정 — (url, 어떤 규칙으로 골랐는지).

    ① 테마 화보 풀 (스키·곤돌라·렌탈 — 진열대·콜라주·글씨가 없는 화보)
    ② 제휴 상품·공식 대표 사진 (제휴 링크 og:image, 글 제목과 겁치는 상품만)
    ③ 본문 사진 중 깔끔한 실사 (진열대·가격표·지도·캡처·콜라주 배제)
    ④ RSS가 준 대표 이미지 — 단, 고지 배너·정사각 글씨 카드면 버린다
    ⑤ 그래도 없으면 빈 값 — 카드는 대표 이미지 없이 나오고, 상세는 글자 히어로를 쓴다
    """
    tags = post.get("tags") or []
    theme = theme_for(title, tags)
    pool = pool_image(theme, post["n"], used)
    if pool:
        return pool, f"화보 풀({theme})"
    prod = product_image(aff, title)
    if prod:
        return prod, "제휴 상품 사진"
    body = choose_image(post, parsed["images"])
    if body:
        return body, "본문 사진"
    rss_img = normalize_img(post.get("img")) if post.get("img") else ""
    if rss_img:
        try:
            w, h = image_size(http_get(rss_img, timeout=20, retries=1))
        except Exception:  # noqa: BLE001
            w, h = (0, 0)
        if (w, h) not in BANNER_SIZES and (w, h) not in BANNER_SIZE_PARTNER \
                and not is_square_card(w, h) \
                and not any(k in rss_img.lower() for k in THUMB_BAD_NAME):
            return rss_img, "RSS 대표 이미지"
    return "", "실사 없음"


# ---------------------------------------------------------------------------
# ds(요약 본문) 생성
# ---------------------------------------------------------------------------

LEAD_MAX = 220
PARA_MAX = 600
LI_MAX = 72


def split_sentences(text):
    parts = re.split(r"(?<=[.!?])\s+", text)
    return [p.strip() for p in parts if p.strip()]


def split_inline_bullets(p):
    """한 문단에 '- 항목 - 항목' 식으로 붙은 목록을 본문/항목으로 나눈다."""
    if p.count(" - ") < 3:
        return p, []
    parts = re.split(r"\s+-\s+", p)
    head = parts[0].strip()
    items = []
    for seg in parts[1:]:
        seg = seg.strip()
        if not seg:
            continue
        seg = re.sub(r"^(좋았던 점|아쉬웠던 점|장점|단점)\s*", "", seg).strip()
        seg = re.split(r"\s*(?:좋았던 점|아쉬웠던 점)\s*", seg)[0].strip()
        if seg:
            items.append(seg)
    return head, items[:10]


def build_ds(blocks, meta, ty="", kw=None, title=""):
    """원문 blocks → 확정 규격 ds (소개 + 기본 정보 + 특장점 + 실제 이용 후기 요약).

    규격은 scripts/TRAVEL_STYLE.md 참고.
    """
    entry = {
        "ty": ty or meta.get("ty") or "여행 정보",
        "c": meta.get("c", ""),
        "ci": meta.get("ci", ""),
        "kw": kw or [],
        "t": title or meta.get("t", ""),
    }
    return DSB.build_detail_ds(entry, blocks)


REC_FALLBACK_KEYS = ("추천", "좋을", "어울", "적합", "잘 맞")


def ensure_review(ds, blocks, entry=None):
    """'실제 이용 후기 요약' 이 비어 있으면 원문 경험 문장으로 채운다."""
    if DS.S_REVIEW in ds and len(ds.split(DS.S_REVIEW)[-1].strip()) > 20:
        return ds
    return ds


def ensure_recommendation(ds, blocks):
    """(구) 추천 섹션 보정 — 새 4단 구조에서는 쓰지 않는다."""
    if DS.S_REVIEW in ds:
        return ds
    cand = None
    for b in blocks:
        if b["type"] != "para":
            continue
        if any(k in b["text"] for k in REC_FALLBACK_KEYS):
            cand = b["text"]
    if not cand:
        return ds
    sents = [s for s in split_sentences(cand) if any(k in s for k in REC_FALLBACK_KEYS)]
    if not sents:
        return ds
    rec = sents[0]
    if len(rec) > 90:
        rec = rec[:86].rstrip() + "…"
    return ds.rstrip() + "\n\n" + "이런 분께 추천해요\n" + rec


# ---------------------------------------------------------------------------
# 페이지 렌더링
# ---------------------------------------------------------------------------

PAGE_CSS = ("*{box-sizing:border-box}body{margin:0;font-family:-apple-system,'Malgun Gothic',sans-serif;background:#f7f8fa;color:#1f2733}"
            ".top{max-width:1120px;margin:0 auto;padding:16px 16px 0}.top a{color:#0e7c86;text-decoration:none;font-weight:700;font-size:15px}"
            ".layout{max-width:1120px;margin:0 auto;padding:14px 16px 60px;display:flex;gap:24px;align-items:flex-start}"
            ".main{flex:1;min-width:0}.hero{position:relative;border-radius:14px;overflow:hidden;background:linear-gradient(120deg,#5b8dd9,#7cc7b8);min-height:220px;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:700;font-size:17px;text-align:center}"
            ".hero img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}.hero span{padding:20px}"
            "h1{font-size:24px;line-height:1.4;margin:16px 0 6px}.meta{color:#888;font-size:14px}"
            ".kw{margin:12px 0}.kw span{display:inline-block;background:#eef4ff;color:#2456c4;border-radius:999px;padding:4px 11px;font-size:13px;margin:0 5px 5px 0}"
            ".desc{font-size:16.5px;line-height:1.75;color:#222}.desc h2{font-size:18px;margin:20px 0 8px}.desc p{margin:0 0 12px}"
            ".keyinfo{background:#f0f7f7;border-radius:12px;padding:14px 16px;margin:20px 0}.keyinfo h2{font-size:17px;margin:0 0 8px}.keyinfo p{margin:0 0 6px;font-size:15px;line-height:1.6;color:#33404f}"
            ".btns{display:flex;gap:10px;margin-top:22px}.btns a{flex:1;text-align:center;padding:14px;border-radius:10px;font-weight:700;text-decoration:none;font-size:16px}"
            ".buy{background:#e8342e;color:#fff}.rev{background:#03c75a;color:#fff}"
            "footer{text-align:center;color:#9aa7b5;font-size:12px;padding:24px}"
            ".back2{display:block;text-align:center;margin-top:26px;color:#0e7c86;font-weight:700;text-decoration:none}"
            ".summary{background:#fff;border:1px solid #e3e8ee;border-radius:12px;padding:14px 16px 14px 19px;margin:20px 0;box-shadow:inset 4px 0 0 #0e7c86}.summary h2{font-size:17px;margin:0 0 8px}"
            ".summary ul{margin:0;padding-left:18px}.summary li{margin:0 0 6px;font-size:15px;line-height:1.6;color:#33404f}.summary li b{color:#0e7c86}"
            ".desc h3{font-size:17px;margin:24px 0 10px;padding-left:11px;border-left:4px solid #0e7c86;line-height:1.45;color:#173a5e}"
            ".desc ul.chk{margin:0 0 14px;padding:0;list-style:none}.desc ul.chk li{position:relative;padding-left:24px;margin:0 0 9px}"
            ".desc ul.chk li:before{content:\"\\2713\";position:absolute;left:0;top:0;color:#0e7c86;font-weight:800}"
            ".summary h2{font-size:17px;margin:0 0 10px}.summary dl{display:grid;grid-template-columns:74px 1fr;gap:9px 14px;margin:0}"
            ".summary dt{color:#0e7c86;font-weight:800;font-size:14px;line-height:1.55}.summary dd{margin:0;font-size:15px;line-height:1.6;color:#33404f}"
            ".hero-t{padding:22px;text-shadow:0 1px 8px rgba(0,0,0,.35)}"
            ".sns-hint{margin:8px 0 0;color:#7a8699;font-size:13.5px;line-height:1.6}.sns-hint b{color:#ff4d3d}"
            ".desc .tee-cta{margin:6px 0 0;font-size:15.5px;line-height:1.7;color:#33404f}"
            ".desc .tee-cta a{color:#02a05a;font-weight:800;text-decoration:none}"
            ".side{width:300px;flex:0 0 300px;position:sticky;top:20px;align-self:flex-start;display:flex;flex-direction:column;gap:12px}"
            ".banner{display:block;background:linear-gradient(135deg,#ff5a5f,#ff8a5c);color:#fff;border-radius:16px;padding:20px 18px;text-decoration:none;box-shadow:0 4px 16px rgba(255,90,95,.25)}"
            ".banner .b-tag{display:inline-block;background:rgba(255,255,255,.22);border-radius:999px;padding:3px 10px;font-size:12px;font-weight:700;margin-bottom:10px}"
            ".banner .b-ti{display:block;font-size:19px;font-weight:800;line-height:1.35;letter-spacing:-.3px}"
            ".banner .b-sub{display:block;font-size:13px;opacity:.94;margin-top:7px;line-height:1.5;word-break:keep-all}"
            ".banner .b-cta{display:inline-block;margin-top:14px;background:#fff;color:#e8342e;border-radius:999px;padding:9px 16px;font-size:14px;font-weight:800}"
            ".sbx{background:#fff;border:1px solid #e3e9ef;border-radius:16px;padding:16px 16px 6px;box-shadow:0 1px 5px rgba(20,40,60,.06)}"
            ".sbx h3{margin:0 0 6px;font-size:15px;font-weight:800;color:#1f2733;display:flex;align-items:center;gap:7px}"
            ".sbx h3:before{content:\"\\2726\";color:#ff8a5c;font-size:14px}"
            ".sbx ol{margin:0;padding:0;list-style:none;counter-reset:t3}.sbx li{counter-increment:t3}"
            ".sbx li a{display:flex;gap:10px;align-items:center;position:relative;padding:10px 0;text-decoration:none;color:#33404f;font-size:13.5px;font-weight:600;line-height:1.45;border-top:1px solid #f0f3f7}"
            ".sbx li a img{width:48px;height:48px;flex:0 0 48px;border-radius:12px;object-fit:cover;background:#e9eef3;display:block}"
            ".sbx li:first-child a{border-top:0}"
            ".sbx li a:before{content:counter(t3);position:absolute;left:0;top:7px;z-index:2;width:17px;height:17px;border-radius:50%;background:#0e7c86;color:#fff;border:1.5px solid #fff;font-size:10px;font-weight:800;display:flex;align-items:center;justify-content:center;box-shadow:0 1px 3px rgba(0,0,0,.25)}"
            ".sbx li a span{flex:1;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;word-break:keep-all}"
            ".affbox{display:flex;flex-direction:column;gap:10px}"
            ".affb{display:flex;align-items:center;gap:10px;background:#fff;border:1px solid #e3e9ef;border-radius:14px;padding:11px 13px;text-decoration:none;box-shadow:0 1px 5px rgba(20,40,60,.06)}"
            ".affb .lo{width:34px;height:34px;flex:0 0 34px;border-radius:10px;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:800;font-size:12.5px;letter-spacing:-.5px}"
            ".affb .tx{flex:1;min-width:0;line-height:1.3}"
            ".affb b{display:block;font-size:14px;color:#1f2733;font-weight:800}"
            ".affb small{display:block;margin-top:2px;font-size:12px;color:#7a8699}"
            ".affb .go{font-size:12px;color:#0e7c86;font-weight:800;flex-shrink:0}"
            "@media(max-width:860px){.layout{flex-direction:column;gap:0}.side{position:static;width:100%;flex:auto;margin-top:26px}.sbx li a img{width:56px;height:56px;flex:0 0 56px}.main{width:100%}}"
            ".aff-note{margin:0 0 8px;text-align:right;font-size:11px;line-height:1.4;color:#9aa7b5;letter-spacing:-.1px}"
            "footer .fl{margin-top:7px;display:flex;gap:7px;justify-content:center;align-items:center}footer .fl a{color:#9aa7b5;text-decoration:none;font-weight:700}footer .fl a:hover{color:#0e7c86}")


def esc(text):
    return html_mod.escape(str(text), quote=True)


def truncate(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "…"


_SIDEBAR_CACHE = None


def sidebar_html():
    """메인·상세가 함께 쓰는 오른쪽 사이드바.
    쿠폰 모음집 → 해외 TOP3 → 국내 TOP3 → 제휴 배너 3개 순서로 고정한다.
    TOP3는 data.json에서 제목·이미지를 읽어 고정 HTML로 만든다(JS fetch 없이도 표시).
    """
    global _SIDEBAR_CACHE
    if _SIDEBAR_CACHE is not None:
        return _SIDEBAR_CACHE
    by_slug = {str(e.get("slug")): e for e in load_data()}
    parts = [
        '<aside class="side">',
        f'<a class="banner" href="{COUPON_URL}" target="_blank" rel="noopener">'
        '<span class="b-tag">여행 할인 모음</span>'
        '<span class="b-ti">쿠폰 모음집</span>'
        '<span class="b-sub">아고다·클룩·트립닷컴·여기어때 할인 혜택</span>'
        '<span class="b-cta">할인 쿠폰 받으러 가기 →</span></a>',
    ]
    for title, slugs in SIDEBAR_PICKS:
        items = []
        for slug in slugs:
            e = by_slug.get(slug)
            if not e:
                continue
            img = e.get("timg") or e.get("img", "")
            full = e.get("img", "")
            im = ('<img src="' + esc(img) + '" data-full="' + esc(full) + '" alt="' +
                  esc(e.get("ci", "")) + '" loading="lazy" referrerpolicy="no-referrer" '
                  'onerror="var f=this.getAttribute(\'data-full\');'
                  'if(f&&this.getAttribute(\'src\')!==f){this.src=f}else{this.remove()}">') if img else ""
            items.append('<li><a href="/p/' + slug + '.html">' + im +
                         '<span>' + esc(e.get("t", "")) + '</span></a></li>')
        parts.append('<div class="sbx"><h3>' + esc(title) + '</h3><ol>' +
                     "".join(items) + '</ol></div>')
    affs = []
    for name, short, sub, url, color in AFF_BANNERS:
        affs.append(
            '<a class="affb" href="' + url + '" target="_blank" '
            'rel="sponsored nofollow noopener">'
            '<span class="lo" style="background:' + color + '">' + short +
            '</span><span class="tx"><b>' + name + '</b><small>' + sub +
            '</small></span><span class="go">바로가기 →</span></a>')
    parts.append('<div class="affbox">' + "".join(affs) + '</div>')
    parts.append('</aside>')
    _SIDEBAR_CACHE = "".join(parts)
    return _SIDEBAR_CACHE


def para(text):
    """본문 `<p>` 한 문단. 마침표 뒤 다음 문장은 `<br>`로 내린다(§13-1)."""
    return "<p>" + DS.br_after_period(esc(text)) + "</p>"


def render_desc(ds, entry):
    """ds → 상세 안내 HTML.

    고정 4단: 소개(h2+p) → 기본 정보(ul.chk) → 특장점(ul.chk) → 실제 이용 후기 요약(p)
    말미에 네이버 원문 연결 문구(p.tee-cta).
    본문 `<p>` 는 마침표마다 줄을 바꾼다(공통 제작 원칙 §13-1, `para()`).
    """
    blocks = [b for b in ds.split("\n\n") if b.strip()]
    out = ['<h2>' + esc(DS.page_title(entry)) + '</h2>']
    for block in blocks:
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        header = lines[0] if len(lines) > 1 else None
        body = lines[1:] if header else lines
        if header in ("상품 소개", "소개"):
            text = " ".join(body)
            if len(text) > 240:
                sents = DS.split_sents(text)
                keep = [x for x, _ in sents[:2]] if sents else [text[:240]]
                text = " ".join(keep)
            out.append(para(text))
            continue
        if header:
            out.append("<h3>" + esc(header) + "</h3>")
        bullets = [ln.lstrip("✓ ").strip() for ln in body if ln.startswith("✓")]
        plain = [ln for ln in body if not ln.startswith("✓")]
        if bullets:
            out.append('<ul class="chk">' + "".join(
                "<li>" + esc(b) + "</li>" for b in bullets) + "</ul>")
        for line in plain:
            out.append(para(line))
    if entry.get("url"):
        out.append('<p class="tee-cta">자세한 이용 후기와 실제 사진, 예약 안내는 아래 '
                   f'<a href="{esc(entry["url"])}" target="_blank" rel="noopener">'
                   "[후기 보러 가기]</a>에서 확인할 수 있습니다.</p>")
    return "".join(out)


def render_page(entry, date_str):
    t = entry["t"]
    # JSON-LD 날짜: 발행일(datePublished)은 원문 발행일을 보존하고,
    # 수정일(dateModified)은 data.json 의 dm(본문이 바뀐 날)만 쓴다.
    pub = entry.get("dp") or publish_date(entry) or date_str
    mod = entry.get("dm") or pub
    lines = [ln.strip() for ln in entry["ds"].split("\n") if ln.strip()]
    lead_line = lines[1] if len(lines) > 1 else (lines[0] if lines else t)
    lead_sents = split_sentences(lead_line)
    desc = " ".join(lead_sents[:2]) if lead_sents else lead_line
    if len(desc) > 150:
        sents = DS.split_sents(desc)
        desc = sents[0][0] if sents else desc[:150].rstrip()
    url = f"{SITE}/p/{entry['slug']}.html"
    img = entry["img"]
    place = f"{entry['c']} · {entry['ci']}"
    kw = entry["kw"]

    ld = [
        {"@context": "https://schema.org", "@type": "Article",
         "headline": t, "description": desc,
         "author": {"@type": "Organization", "name": BRAND, "url": SITE + "/"},
         "publisher": {"@type": "Organization", "name": BRAND, "url": SITE + "/"},
         "datePublished": pub, "dateModified": mod,
         "mainEntityOfPage": {"@type": "WebPage", "@id": url},
         "image": img},
        {"@context": "https://schema.org", "@type": "BreadcrumbList",
         "itemListElement": [
             {"@type": "ListItem", "position": 1, "name": BRAND,
              "item": SITE + "/"},
             {"@type": "ListItem", "position": 2, "name": place,
              "item": SITE + "/"},
             {"@type": "ListItem", "position": 3, "name": t, "item": url}]},
    ]

    sns_no = entry.get("insta_no")
    # 번호는 카드 배지가 아니라 제목(t) 앞에 붙인다 — 상세 페이지에는 안내 문장만 남긴다.
    sns_hint = (f'<p class="sns-hint">인스타·스레드에 소개하는 글을 <b>{int(sns_no)}번</b>으로 정리했습니다. '
                f'사이트 검색창에 {int(sns_no)}번을 넣어도 바로 찾을 수 있습니다.</p>'
                if sns_no not in (None, "") else "")

    hero_img = ""
    if img:
        hero_img = (f'<img src="{esc(img)}" data-fb="{esc(thumb_fallback(img))}" '
                    f'data-fb2="{HERO_FALLBACK}" alt="{esc(t)}" loading="eager" '
                    'decoding="async" referrerpolicy="no-referrer" '
                    "onerror=\"var f=this.dataset.fb;if(f){this.src=f;"
                    "this.removeAttribute('data-fb')}else{var g=this.dataset.fb2;"
                    "if(g){this.src=g;this.removeAttribute('data-fb2')}"
                    'else{this.remove()}}\">')
    else:
        hero_img = f'<span class="hero-t">{esc(place)}</span>'

    btns = []
    if entry["aff"]:
        btns.append(f'<a class="buy" target="_blank" rel="sponsored nofollow noopener" '
                    f'href="{esc(entry["aff"])}">예약하기</a>')
    if entry.get("url"):
        btns.append(f'<a class="rev" target="_blank" rel="noopener" '
                    f'href="{esc(entry["url"])}">후기 보러 가기</a>')
    btns_html = '<div class="btns">' + "".join(btns) + "</div>"


    return (
        '<!DOCTYPE html><html lang="ko" data-ui="v1"><head><meta charset="utf-8">'
        '<meta name="referrer" content="no-referrer">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="naver-site-verification" content="{NAVER_VERIFY}" />'
        + GA4_HEAD +
        f"<title>{esc(t)} | {BRAND}</title>"
        f'<meta name="description" content="{esc(desc)}">'
        f'<link rel="canonical" href="{url}">'
        '<meta property="og:type" content="article">'
        f'<meta property="og:title" content="{esc(t)}">'
        f'<meta property="og:description" content="{esc(desc)}">'
        f'<meta property="og:image" content="{esc(img)}">'
        f'<meta property="og:url" content="{url}">'
        '<meta name="twitter:card" content="summary_large_image">'
        f'<meta name="twitter:title" content="{esc(t)}">'
        f'<meta name="twitter:description" content="{esc(desc)}">'
        f'<meta name="twitter:image" content="{esc(img)}">'
        '<script type="application/ld+json">'
        + json.dumps(ld, ensure_ascii=False, separators=(",", ":"))
        + "</script>"
        + "<style>" + PAGE_CSS + "</style>"
        f'<meta name="google-adsense-account" content="{ADSENSE}">'
        '<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?'
        f'client={ADSENSE}" crossorigin="anonymous"></script></head>'
        '<body><div class="top"><a href="/">← 인포투데이 트래블 목록으로</a></div>'
        '<div class="layout"><main class="main">'
        + ('<div class="aff-note">광고 · 제휴 활동으로 소정의 수수료를 받습니다</div>'
           if entry.get("aff") else "")
        + '<div class="hero">'
        f'<span class="hero-t">{esc(place)}</span>{hero_img}</div>'
        f"<h1>{esc(t)}</h1>"
        f'<div class="meta">{esc(place)} · {esc(entry["ty"])}</div>'
        + sns_hint
        + btns_html
        + '<div class="desc">' + render_desc(entry["ds"], entry) + "</div>"
        + btns_html
        + '<a class="back2" href="/">← 목록으로 돌아가기</a></main>'
        + sidebar_html() + "</div>"
        f"<footer><span>{BRAND} — 숙소·투어·여행지를 지역별로 정리한 페이지입니다</span>"
        '<nav class="fl"><a href="/privacy.html">개인정보처리방침</a><span>·</span>'
        '<a href="/terms.html">이용약관</a></nav></footer>'
        "</body></html>"
    )


# ---------------------------------------------------------------------------
# data.json / sitemap.xml
# ---------------------------------------------------------------------------


def load_data():
    with open(DATA_PATH, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# 발행일(원문 날짜) — 네이버 글번호 → 최초 발행일
# ---------------------------------------------------------------------------
# scripts/publish_dates.json 은 네이버 블로그 글 목록(PostTitleListAsync)에서 받은
# 글번호별 addDate 다. data.json 에 dp 가 없는 예전 항목도 원래 발행일로 되살린다.
_PUB_DATES = None


def publish_date(entry):
    global _PUB_DATES
    if _PUB_DATES is None:
        path = Path(__file__).resolve().parent / "publish_dates.json"
        try:
            _PUB_DATES = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            _PUB_DATES = {}
    m = re.search(r"blog\.naver\.com/[^/]+/(\d+)", entry.get("url") or "")
    if not m:
        return None
    return _PUB_DATES.get(m.group(1))


def load_sns_numbers():
    """SNS 번호 원본(scripts/sns_numbers.json).

    인스타·스레드에 올린 글만 1번부터 매기는 번호로, {글번호(slug): 번호} 형태다.
    사이트의 'SNS 핫플' 카테고리와 번호 검색(1번)은 data.json 의 insta_no 하나만 보므로,
    수집·재생성으로 data.json 이 다시 쓰여도 이 파일에서 번호를 되살린다.
    """
    try:
        with open(SNS_PATH, encoding="utf-8") as f:
            raw = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    table = raw.get("numbers", raw) if isinstance(raw, dict) else {}
    out = {}
    for slug, no in (table or {}).items():
        try:
            out[str(slug).strip()] = int(no)
        except (TypeError, ValueError):
            continue
    return dict(sorted(out.items(), key=lambda kv: (kv[1], kv[0])))


def apply_sns_numbers(data):
    """data.json 항목에 SNS 번호(insta_no)를 다시 붙인다. 바뀐 (slug, 번호) 목록을 돌려준다."""
    numbers = load_sns_numbers()
    by_slug = {str(e.get("slug")): e for e in data}
    fixed = []
    for slug, no in numbers.items():
        entry = by_slug.get(slug)
        if entry is None or entry.get("insta_no") == no:
            continue
        entry["insta_no"] = no
        fixed.append((slug, no))
    return fixed


def write_data(rows):
    """data.json 전체를 다시 쓴다.

    KEY_ORDER 순서로 쓰고, 그 밖의 필드(insta_no·sh 등 자동 수집기가 모르는 값)는
    값과 순서를 그대로 살려 뒤에 붙인다. SNS 번호처럼 손으로 넣은 데이터가
    수집 과정에서 지워지지 않게 하는 지점이므로 필드를 버리지 않는다.
    """
    out = []
    for e in rows:
        # 필드 순서와 값은 그대로 둔다(기존 항목 서식을 건드리지 않고, 새 항목은
        # build_entry 가 KEY_ORDER 순서로 만들어 준다). 밑줄로 시작하는 임시 값만 뺀다.
        out.append({k: v for k, v in e.items() if not k.startswith("_")})
    text = "[" + ",".join(json.dumps(r, ensure_ascii=False, separators=(",", ":"))
                          for r in out) + "]"
    DATA_PATH.write_text(text, encoding="utf-8")
    return len(out)


def sitemap_insert(sitemap_text, slugs, lastmod):
    existing = set(re.findall(r"<loc>\s*([^<]+?)\s*</loc>", sitemap_text))
    blocks = []
    for slug in slugs:
        loc = f"{SITE}/p/{slug}.html"
        if loc in existing:
            continue
        blocks.append(f"  <url>\n    <loc>{loc}</loc>\n"
                      f"    <lastmod>{lastmod}</lastmod>\n  </url>\n")
    if not blocks:
        return sitemap_text, 0
    marker = re.search(r"(<loc>https://trip\.infotoday\.kr/</loc>\s*"
                       r"<lastmod>[^<]*</lastmod>\s*</url>\n)", sitemap_text)
    if marker:
        pos = marker.end()
        return sitemap_text[:pos] + "".join(blocks) + sitemap_text[pos:], len(blocks)
    return sitemap_text.replace("</urlset>", "".join(blocks) + "</urlset>"), len(blocks)


# ---------------------------------------------------------------------------
# 제목 정리 — 예나님 지시(2026-12-17)
#   "제목에는 투어 후기, 숙소 후기 이런 거 빼라고 했잖아. 그냥 그 자체,
#    숙소에 대한 소개인 거야."
#   → 새 글이 들어올 때도 제목에서 '후기' 표현을 걷어내 소개형으로 만든다.
#   글자만 지우면 "솔직", "내돈내산" 같은 수식어가 남아 문장이 깨지므로
#   수식어까지 통째로 지우고 문장부호·공백을 다시 정리한다.
# ---------------------------------------------------------------------------
TITLE_DROP_PATTERNS = (
    r"내\s*돈\s*내\s*산\s*후기", r"솔직\s*후기", r"찐\s*후기", r"생생\s*후기",
    r"리얼\s*후기", r"직접\s*다녀온\s*후기", r"다녀온\s*후기", r"방문\s*후기",
    r"이용\s*후기", r"사용\s*후기", r"숙박\s*후기", r"체험\s*후기", r"탑승\s*후기",
    r"관람\s*후기", r"예약\s*후기", r"구매\s*후기", r"내\s*돈\s*내\s*산",
)
TITLE_REPLACE_PATTERNS = (
    (r"\s*,\s*후기까지", ""),
    (r"\s*후기까지", ""),
    (r"후기\s*보러", "정보 보러"),
    (r"후기와", "정보와"),
    (r"후기\s*정보", "정보"),
)


def clean_title(title):
    """제목에서 '후기' 표현을 걷어내 소개형 제목으로 만든다."""
    s = title or ""
    if "후기" not in s:
        return s
    for pat in TITLE_DROP_PATTERNS:
        s = re.sub(pat, " ", s)
    for pat, rep in TITLE_REPLACE_PATTERNS:
        s = re.sub(pat, rep, s)
    s = re.sub(r"후기", " ", s)
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"\s*｜\s*", "｜", s)
    s = re.sub(r"\s*\|", "｜", s)
    s = re.sub(r"\s+([,!?\]\)…])", r"\1", s)
    s = re.sub(r"([,·])(\s*[,·])+", r"\1", s)
    s = re.sub(r"[,·]\s*(?=[!?\)\]]|$)", "", s)
    s = re.sub(r"\(\s*\)", "", s)
    s = re.sub(r"!\s*!", "!", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip(" ,·-｜|")


# ---------------------------------------------------------------------------
# 메인
# ---------------------------------------------------------------------------


def build_entry(post, used=()):
    """RSS 항목 → site 항목 (본문 크롤링 포함)"""
    n = post["n"]
    try:
        raw = decode(http_get(f"https://m.blog.naver.com/{BLOG_ID}/{n}"))
        parsed = parse_post_html(raw)
    except Exception as exc:  # noqa: BLE001
        print(f"  ! 본문 수집 실패 {n}: {exc}")
        return None

    blocks = parsed["blocks"]
    if not blocks:
        print(f"  ! 본문 비어 있음 {n}")
        return None

    title = post["title"]
    # 블로그 글 제목이 비어 있으면 본문 첫 문단 사용
    if not title.strip():
        title = blocks[0]["text"][:80]

    body_head = " ".join(b["text"] for b in blocks[:6])[:1500]
    tags = post.get("tags") or []

    if not is_travel(title, tags, body_head):
        return {"skip": "not_travel", "title": title, "n": n}

    meta = infer_meta(title, tags, body_head)
    ty = infer_type(title, tags, body_head)
    # 예나님 지시(2026-12-12): 새 글은 숙소·투어·축제(명소)만 받는다.
    # 항공 좌석 지정·KTX 지연 보상·카드/마일리지 같은 일반 정보성 글(여행 정보)은 제외.
    # 이미 올라간 여행 정보 422건은 예나님 결정 전까지 건드리지 않는다(수집만 막음).
    if ty == "여행 정보":
        return {"skip": "info_only", "title": title, "n": n}
    kw = infer_keywords(title, tags)

    ds = build_ds(blocks, meta, ty, kw, title)
    if len(ds) < 150:
        return {"skip": "too_short", "title": title, "n": n}

    aff = pick_affiliate(parsed["links"])
    img, img_note = finalize_image(post, parsed, aff, title, used)

    # 목록 카드용 600px WebP 썸네일(scripts/thumbs.py). 실패하면 카드는 원본 img 로 표시된다.
    timg = ""
    try:
        import thumbs as _thumbs
        timg = _thumbs.build_thumb(str(n), img)
    except Exception as exc:  # noqa: BLE001
        print(f"  ! 썸네일 생성 건너뜀 {n}: {exc}")

    published = post.get("published")
    date_str = published.strftime("%Y-%m-%d") if published else datetime.now(KST).strftime("%Y-%m-%d")

    entry = {
        "t": clean_title(title).strip(),
        "s": meta["s"],
        "c": meta["c"],
        "rg": meta["rg"],
        "ci": meta["ci"],
        "ty": ty,
        "aff": aff,
        "img": img,
        "timg": timg,
        "url": post["url"],
        "n": n,
        "gm": 0,
        "vt": "",
        "ds": ds,
        "kw": kw,
        "slug": str(n),
        "dp": date_str,
        "dm": date_str,
        "_date": date_str,
        "_img_note": img_note,
    }
    return entry


def write_report(path, before, added, lines):
    if not path:
        return
    stamp = datetime.now(KST).strftime("%Y-%m-%d %H:%M KST")
    head = [f"## 여행 글 자동 업데이트 · {stamp}",
            f"- 반영 전 {len(before)}건 → 반영 후 {len(before) + len(added)}건",
            f"- 이번에 추가 {len(added)}건"]
    body = head + (lines if lines else ["- 변경 없음"])
    try:
        Path(path).write_text("\n".join(body) + "\n", encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        print(f"! 리포트 기록 실패: {exc}")


def refresh_links(only=None):
    """관련 글·허브·RSS 갱신. 실패해도 글 수집 자체는 계속한다."""
    try:
        import hubs_related
        hubs_related.refresh(verbose=True, only=only)
    except Exception as exc:  # noqa: BLE001
        print(f"! 허브·RSS 갱신 실패: {exc}")


def stage_ci_extras():
    """CI(GitHub Actions)에서 워크플로가 `git add data.json p/ sitemap.xml` 만 하므로,
    썸네일·rss.xml·허브·전체 목록·홈 링크는 스크립트가 같은 커밋에 실리도록 직접 올린다.
    (`--sparse` 는 sparse 체크아웃과 일반 체크아웃 모두에서 안전하다)"""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    try:
        import thumbs as _thumbs
        if _thumbs.CREATED:
            subprocess.run(["git", "add", "--sparse", "--", "images/thumbs"], cwd=str(ROOT),
                           check=False, capture_output=True)
            print(f"썸네일 {len(_thumbs.CREATED)}건 스테이징")
    except Exception as exc:  # noqa: BLE001
        print(f"! 썸네일 스테이징 건너뜀: {exc}")
    extra = [rel for rel in ("rss.xml", "all.html", "index.html", "area", "theme")
             if (ROOT / rel).exists()]
    try:
        res = subprocess.run(["git", "add", "--sparse", "--", *extra], cwd=str(ROOT),
                             check=False, capture_output=True, text=True)
        if res.returncode != 0:
            print(f"! RSS·허브 스테이징 실패: {(res.stderr or '').strip()[:200]}")
    except Exception as exc:  # noqa: BLE001
        print(f"! RSS·허브 스테이징 건너뜀: {exc}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않음")
    ap.add_argument("--check", action="store_true", help="정합성 검사만")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--pages", type=int, default=3,
                    help="RSS 누락 시 보조 목록 페이지 수")
    ap.add_argument("--report", default="",
                    help="실행 요약을 남길 마크다운 파일 경로")
    args = ap.parse_args()

    report = []
    data = load_data()
    sns_fixed = apply_sns_numbers(data)
    if sns_fixed:
        print("SNS 번호 복원: " + ", ".join(f"{s}→{n}번" for s, n in sns_fixed))
    known_n = {e.get("n") for e in data if e.get("n")}
    known_url = {e.get("url", "").split("?")[0] for e in data if e.get("url")}
    print(f"현재 글 {len(data)}건")

    if args.check:
        slugs = {e["slug"] for e in data}
        missing = [s for s in slugs if not (P_DIR / f"{s}.html").exists()]
        sm = SITEMAP_PATH.read_text(encoding="utf-8")
        locs = set(re.findall(r"<loc>\s*([^<]+?)\s*</loc>", sm))
        no_sitemap = [s for s in slugs if f"{SITE}/p/{s}.html" not in locs]
        # 구형 템플릿('한눈에 보는 핵심 요약'·'상품 소개')이나 사이드바가 빠진 페이지 감지
        stale = []
        for path in P_DIR.glob("*.html"):
            text = path.read_text(encoding="utf-8")
            if "한눈에 보는 핵심 요약" in text or "<h2>상품 소개</h2>" in text \
                    or 'class="side"' not in text:
                stale.append(path.name)
        print(f"data {len(data)}건 / slug {len(slugs)} / 페이지 누락 {len(missing)} / "
              f"사이트맵 누락 {len(no_sitemap)} / 구형 템플릿 {len(stale)}")
        numbers = load_sns_numbers()
        by_slug = {str(e.get("slug")): e for e in data}
        sns_no_entry = [s for s in numbers if s not in by_slug]
        sns_unapplied = [s for s, n in numbers.items()
                         if s in by_slug and by_slug[s].get("insta_no") != n]
        print(f"SNS 번호 {len(numbers)}건 / 글 없음 {len(sns_no_entry)} / "
              f"번호 미반영 {len(sns_unapplied)}")
        for s in sns_unapplied[:10]:
            print("  번호 미반영:", s)
        for s in stale[:10]:
            print("  구형 템플릿:", s)
        for s in missing[:10]:
            print("  페이지 없음:", s)
        for s in no_sitemap[:10]:
            print("  사이트맵 없음:", s)
        return 0 if not missing and not no_sitemap and not stale else 1

    # 1) 새 글 목록
    posts = []
    try:
        rss_text = decode(http_get(RSS_URL, timeout=40))
        posts = parse_rss(rss_text)
        print(f"RSS 글 {len(posts)}건")
    except Exception as exc:  # noqa: BLE001
        print(f"! RSS 실패: {exc}")

    if len(posts) < 5:
        try:
            extra = fetch_title_list(args.pages)
            print(f"보조 목록 {len(extra)}건")
            seen = {p["n"] for p in posts}
            posts += [p for p in extra if p["n"] not in seen]
        except Exception as exc:  # noqa: BLE001
            print(f"! 보조 목록 실패: {exc}")

    if not posts:
        print("새 글 목록을 가져오지 못했습니다.")
        return 1

    new_posts = [p for p in posts
                 if p["n"] not in known_n and p["url"].split("?")[0] not in known_url
                 and str(p["n"]) not in REMOVED_SLUGS]
    new_posts.sort(key=lambda p: p["n"], reverse=True)
    print(f"미반영 글 {len(new_posts)}건: "
          + ", ".join(str(p['n']) for p in new_posts[:10]))

    if not new_posts:
        if sns_fixed and not args.dry_run:
            write_data(data)
            print(f"SNS 번호만 반영: {len(data)}건")
        print("추가할 글이 없습니다. (변경 없음)")
        write_report(args.report, data, [], [])
        return 0

    added = []
    skipped = []
    used_imgs = {e.get("img") for e in data[:60] if e.get("img")}
    for post in new_posts:
        if len(added) >= args.limit:
            break
        print(f"- 확인 {post['n']} {post['title'][:50]}")
        entry = build_entry(post, used_imgs)
        if entry is None:
            skipped.append((post["n"], "fetch_failed"))
            continue
        if "skip" in entry:
            print(f"  · 제외({entry['skip']}): {entry['title'][:40]}")
            skipped.append((post["n"], entry["skip"]))
            report.append(f"- 제외 · {entry['title'][:70]} ({entry['skip']})")
            continue
        added.append(entry)
        used_imgs.add(entry["img"])
        print(f"  + 반영: {entry['t'][:44]} [{entry['s']}/{entry['c']}/"
              f"{entry['rg']}/{entry['ci']}] {entry['ty']}")
        print(f"    대표 이미지: {entry.get('_img_note', '')} {entry['img'][:80]}")
        report.append(f"- 추가 · {entry['t'][:70]} [{entry['c']}/{entry['ci']}/"
                      f"{entry['ty']}] /p/{entry['slug']}.html · 대표 이미지 "
                      f"{entry.get('_img_note', '')}")

    if not added:
        if sns_fixed and not args.dry_run:
            write_data(data)
            print(f"SNS 번호만 반영: {len(data)}건")
        if not args.dry_run:
            refresh_links()   # rss.xml·허브가 비었거나 어긋났을 때만 실제로 바뀐다
            stage_ci_extras()
        print("여행 글이 없습니다. (변경 없음)")
        write_report(args.report, data, [], report)
        return 0

    # 2) 파일 반영
    new_entries = [{k: v for k, v in e.items() if not k.startswith("_")}
                   for e in added]
    merged = new_entries + data
    sitemap_text = SITEMAP_PATH.read_text(encoding="utf-8")
    today = datetime.now(KST).strftime("%Y-%m-%d")
    sitemap_new, sitemap_count = sitemap_insert(
        sitemap_text, [e["slug"] for e in added], today)

    if args.dry_run:
        print(f"[dry-run] data.json {len(data)} → {len(merged)}건, "
              f"페이지 {len(added)}건, 사이트맵 {sitemap_count}건")
        for e in added:
            page = render_page(e, e["_date"])
            print(f"  페이지 미리보기 {e['slug']}.html ({len(page)}자)")
        return 0

    # 페이지 생성 (기존 파일은 절대 덮어쓰지 않는다)
    created = []
    for e in added:
        path = P_DIR / f"{e['slug']}.html"
        if path.exists():
            print(f"  ! 이미 존재하는 페이지 건너뜀: {path.name}")
            continue
        path.write_text(render_page(e, e["_date"]), encoding="utf-8")
        created.append(path.name)

    dump_n = write_data(merged)
    if sitemap_count:
        SITEMAP_PATH.write_text(sitemap_new, encoding="utf-8")
    if dump_n != len(data) + len(new_entries):
        print(f"! data.json 건수 불일치: {dump_n} (예상 {len(data) + len(new_entries)})")

    # 3) 내부 링크 구조·RSS 갱신 (관련 글 8개 · 지역/카테고리 허브 · /all.html · /rss.xml)
    refresh_links(only=created)

    stage_ci_extras()

    print(f"완료: 글 {dump_n}건( +{len(new_entries)} ), "
          f"페이지 {len(created)}건, 사이트맵 {sitemap_count}건")


    write_report(args.report, data, new_entries, report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
