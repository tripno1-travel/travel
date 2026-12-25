#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
trip.infotoday.kr 내부 링크 구조 + RSS 생성기

  · /rss.xml                 — 네이버 서치어드바이저·RSS 리더용 RSS 2.0 (최신 50건)
  · /area/*.html             — 지역 허브 (국가 20개 + 국내 지역 9개)
  · /theme/*.html            — 카테고리 허브 (숙소·투어·티켓·축제·명소·여행 정보)
  · /all.html                — 전체 글 목록 (1,273편 전부 링크)
  · 각 p/*.html 상세 페이지   — 같은 지역/카테고리 추천 글 8개 + 허브 링크

본문·제목·기존 제휴 링크·"소정의 수수료" 고지 문구는 건드리지 않는다.
상세 페이지에는 ① <head> 의 RSS alternate 링크, ② 관련 글 블록 만 추가한다.
여러 번 실행해도 결과가 같다(idempotent).

사용법
  python3 scripts/hubs_related.py            # rss + 허브 + 관련 글 전부 갱신
  python3 scripts/hubs_related.py --rss      # rss.xml 만
  python3 scripts/hubs_related.py --hubs     # 허브·전체 목록만
  python3 scripts/hubs_related.py --relate   # 상세 페이지 관련 글만
  python3 scripts/hubs_related.py --check    # 누락 검사만 (쓰기 없음)
"""

import argparse
import html as html_mod
import json
import re
import sys
from collections import Counter, OrderedDict
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from hashlib import md5
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P_DIR = ROOT / "p"
AREA_DIR = ROOT / "area"
THEME_DIR = ROOT / "theme"
DATA_PATH = ROOT / "data.json"
SITEMAP_PATH = ROOT / "sitemap.xml"
RSS_PATH = ROOT / "rss.xml"

SITE = "https://trip.infotoday.kr"
BRAND = "인포투데이 트래블"
GA4_ID = "G-MGH673Q42K"
NAVER_VERIFY = "128a368c0faaa6ebb8a6f72405a31bb7eb9bd1a3"
ADSENSE = "ca-pub-7295173736023787"
KST = timezone(timedelta(hours=9))

RSS_LIMIT = 50          # 최신 50건
RELATED_COUNT = 8       # 상세 페이지 추천 글 개수

# 국가명 → URL slug
AREA_SLUG = OrderedDict([
    ("국내", "korea"),
    ("일본", "japan"),
    ("태국", "thailand"),
    ("베트남", "vietnam"),
    ("홍콩", "hongkong"),
    ("마카오", "macau"),
    ("대만", "taiwan"),
    ("중국", "china"),
    ("싱가포르", "singapore"),
    ("말레이시아", "malaysia"),
    ("몽골", "mongolia"),
    ("스페인", "spain"),
    ("프랑스", "france"),
    ("이탈리아", "italy"),
    ("오스트리아", "austria"),
    ("체코", "czech"),
    ("튀르키예", "turkiye"),
    ("호주", "australia"),
    ("미국", "usa"),
    ("기타", "etc"),
])
AREA_SLUG_R = {v: k for k, v in AREA_SLUG.items()}

# 국내 지역 묶음(rg) → URL slug
REGION_SLUG = OrderedDict([
    ("서울", "seoul"),
    ("경기", "gyeonggi"),
    ("인천", "incheon"),
    ("강원", "gangwon"),
    ("충청", "chungcheong"),
    ("전라", "jeolla"),
    ("경상", "gyeongsang"),
    ("제주", "jeju"),
    ("기타 지역", "etc"),
])
REGION_ALIAS = {"전북": "전라", "전남": "전라", "경북": "경상", "경남": "경상",
                "충북": "충청", "충남": "충청"}
REGION_SLUG_R = {v: k for k, v in REGION_SLUG.items()}

# 카테고리(ty) → URL slug
THEME_SLUG = OrderedDict([
    ("숙소", "stay"),
    ("투어·티켓", "tour"),
    ("축제·명소", "spot"),
    ("여행 정보", "info"),
])
THEME_SLUG_R = {v: k for k, v in THEME_SLUG.items()}
THEME_ICON = {"숙소": "🛏️", "투어·티켓": "🎫", "축제·명소": "🎡", "여행 정보": "🧭"}

REL_START = "<!--RELATED_START-->"
REL_END = "<!--RELATED_END-->"
REL_CSS_MARK = ".tr-rel{"

PAGE_CSS = (
    "*{box-sizing:border-box}body{margin:0;font-family:-apple-system,'Malgun Gothic',sans-serif;"
    "background:#f7f8fa;color:#1f2733}"
    ".top{max-width:1120px;margin:0 auto;padding:16px 16px 0}"
    ".top a{color:#0e7c86;text-decoration:none;font-weight:700;font-size:15px}"
    ".wrap{max-width:1120px;margin:0 auto;padding:14px 16px 60px}"
    "h1{font-size:25px;line-height:1.4;margin:14px 0 6px}"
    ".lead{color:#5e6b7a;font-size:15px;line-height:1.7;margin:0 0 18px}"
    ".crumbs{font-size:13.5px;color:#7a8699;margin:6px 0 0}"
    ".crumbs a{color:#0e7c86;text-decoration:none;font-weight:600}"
    ".hubbox{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 22px}"
    ".hubbox a{background:#fff;border:1px solid #e3e9ef;border-radius:999px;padding:7px 13px;"
    "font-size:13.5px;font-weight:700;color:#33404f;text-decoration:none}"
    ".hubbox a b{color:#0e7c86;font-weight:800}"
    ".hubbox a.on{background:#0e7c86;border-color:#0e7c86;color:#fff}.hubbox a.on b{color:#fff}"
    "h2.g{font-size:19px;margin:26px 0 10px;padding-left:11px;border-left:4px solid #0e7c86;"
    "line-height:1.45;color:#173a5e}"
    "h2.g small{font-weight:600;color:#7a8699;font-size:13px;margin-left:6px}"
    "ul.pl{list-style:none;margin:0;padding:0;border-top:1px solid #e9eef3}"
    "ul.pl li{border-bottom:1px solid #e9eef3}"
    "ul.pl li a{display:flex;gap:10px;align-items:baseline;padding:11px 2px;text-decoration:none;"
    "color:#1f2733;font-size:15px;line-height:1.5;font-weight:600}"
    "ul.pl li a:hover{color:#0e7c86}"
    "ul.pl li a span.meta{flex:none;color:#8d99a8;font-size:12.5px;font-weight:600}"
    "ul.pl li a span.t{flex:1;min-width:0}"
    ".postlist{columns:2;column-gap:26px}@media(min-width:820px){.postlist{columns:3}}"
    ".postlist a{display:block;break-inside:avoid;padding:5px 0;color:#33404f;text-decoration:none;"
    "font-size:14px;line-height:1.5}.postlist a:hover{color:#0e7c86}"
    ".more{margin:22px 0 0;font-size:14px;color:#7a8699}"
    ".more a{color:#0e7c86;font-weight:700;text-decoration:none}"
    "footer{text-align:center;color:#9aa7b5;font-size:12px;padding:24px}"
    "footer a{color:#7a8699;text-decoration:none}"
)

REL_CSS = (
    ".tr-rel{margin:30px 0 6px;background:#fff;border:1px solid #e3e9ef;border-radius:14px;"
    "padding:16px 16px 10px;box-shadow:0 1px 5px rgba(20,40,60,.06)}"
    ".tr-rel h2{font-size:16.5px;margin:0 0 10px;color:#173a5e;display:flex;align-items:center;gap:7px}"
    ".tr-rel h2:before{content:'\\2726';color:#ff8a5c;font-size:14px}"
    ".tr-rel ul{margin:0;padding:0;list-style:none}"
    ".tr-rel li{border-top:1px solid #f0f3f7}.tr-rel li:first-child{border-top:0}"
    ".tr-rel li a{display:block;padding:9px 0;text-decoration:none;color:#33404f;font-size:14.5px;"
    "font-weight:600;line-height:1.5}.tr-rel li a:hover{color:#0e7c86}"
    ".tr-rel li a i{display:block;font-style:normal;color:#8d99a8;font-size:12.5px;font-weight:600;margin-top:2px}"
    ".tr-hub{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0 4px}"
    ".tr-hub a{background:#f2f7f8;border:1px solid #dbe7ea;border-radius:999px;padding:7px 12px;"
    "font-size:13px;font-weight:700;color:#0e7c86;text-decoration:none}"
    ".tr-hub a:hover{background:#0e7c86;color:#fff}"
)


# ---------------------------------------------------------------------------
# 데이터
# ---------------------------------------------------------------------------

def esc(text):
    return html_mod.escape(str(text or ""), quote=True)


def load_data():
    with open(DATA_PATH, encoding="utf-8") as f:
        rows = json.load(f)
    for e in rows:
        e["slug"] = str(e.get("slug"))
        e["c"] = (e.get("c") or "기타").strip() or "기타"
        e["ty"] = (e.get("ty") or "여행 정보").strip() or "여행 정보"
        rg = (e.get("rg") or "").strip()
        e["rg"] = REGION_ALIAS.get(rg, rg)
        e["ci"] = (e.get("ci") or "").strip() or "기타"
        try:
            e["n"] = int(e.get("n") or 0)
        except (TypeError, ValueError):
            e["n"] = 0
    rows.sort(key=lambda x: x["n"], reverse=True)
    return rows


def lastmod_map():
    text = SITEMAP_PATH.read_text(encoding="utf-8")
    pairs = re.findall(r"<loc>\s*([^<]+?)\s*</loc>\s*<lastmod>\s*([^<]+?)\s*</lastmod>",
                       text)
    out = {}
    for loc, day in pairs:
        m = re.search(r"/p/([^/]+?)\.html$", loc)
        if m:
            out[m.group(1)] = day.strip()
    return out


def post_url(slug):
    return f"{SITE}/p/{slug}.html"


def area_slug(e):
    return AREA_SLUG.get(e["c"], "etc")


def region_slug(e):
    if e["c"] != "국내":
        return ""
    return REGION_SLUG.get(e["rg"], "etc")


def theme_slug(e):
    return THEME_SLUG.get(e["ty"], "info")


def area_url(e):
    return f"{SITE}/area/{area_slug(e)}.html"


def region_url(e):
    s = region_slug(e)
    return f"{SITE}/area/korea-{s}.html" if s else ""


def theme_url(e):
    return f"{SITE}/theme/{theme_slug(e)}.html"


def first_sentences(ds, limit=200):
    """ds 원고에서 첫 문단 문장 2개 → RSS description."""
    lines = [ln.strip() for ln in (ds or "").split("\n") if ln.strip()]
    text = ""
    for ln in lines:
        if ln in ("소개", "기본 정보", "특장점", "실제 이용 후기 요약"):
            continue
        text = ln
        break
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[✓•·]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    for mark in (". ", "? ", "! ", "다. ", "요. "):
        pos = cut.rfind(mark)
        if pos > limit * 0.5:
            return cut[:pos + 1].strip()
    return cut.rstrip() + "…"


def page_shell(title, description, canonical, body, crumbs=""):
    ld = [{
        "@context": "https://schema.org", "@type": "CollectionPage",
        "name": title, "description": description,
        "url": canonical,
        "isPartOf": {"@type": "WebSite", "name": BRAND, "url": SITE + "/"},
    }]
    return (
        '<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">'
        '<meta name="referrer" content="no-referrer">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="naver-site-verification" content="{NAVER_VERIFY}" />'
        f'<script async src="https://www.googletagmanager.com/gtag/js?id={GA4_ID}"></script>'
        "<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}"
        f"gtag('js',new Date());gtag('config','{GA4_ID}');</script>"
        f"<title>{esc(title)}</title>"
        f'<meta name="description" content="{esc(description)}">'
        f'<link rel="canonical" href="{esc(canonical)}">'
        f'<link rel="alternate" type="application/rss+xml" title="{BRAND} 전체 글" href="{SITE}/rss.xml">'
        '<meta property="og:type" content="website">'
        f'<meta property="og:title" content="{esc(title)}">'
        f'<meta property="og:description" content="{esc(description)}">'
        f'<meta property="og:url" content="{esc(canonical)}">'
        f'<meta property="og:site_name" content="{BRAND}">'
        '<script type="application/ld+json">'
        + json.dumps(ld, ensure_ascii=False, separators=(",", ":"))
        + "</script>"
        f"<style>{PAGE_CSS}</style>"
        f'<meta name="google-adsense-account" content="{ADSENSE}">'
        "</head><body>"
        '<div class="top"><a href="/">← 인포투데이 트래블 전체 글</a></div>'
        '<div class="wrap">'
        + (f'<div class="crumbs">{crumbs}</div>' if crumbs else "")
        + body
        + "</div>"
        f"<footer><span>{BRAND} — 숙소·투어·여행지를 지역별로 정리한 페이지입니다</span>"
        '<nav class="fl"><a href="/privacy.html">개인정보처리방침</a> · '
        '<a href="/terms.html">이용약관</a></nav></footer>'
        "</body></html>"
    )


def post_list(entries, with_meta=True):
    out = ['<ul class="pl">']
    for e in entries:
        meta = f'<span class="meta">{esc(e["ty"])}</span>' if with_meta else ""
        out.append(f'<li><a href="/p/{esc(e["slug"])}.html">'
                   f'{meta}<span class="t">{esc(e["t"])}</span></a></li>')
    out.append("</ul>")
    return "".join(out)


def hub_links(rows, active=""):
    """상단 지역·카테고리 칩."""
    cnt = Counter(AREA_SLUG.get(e["c"], "etc") for e in rows)
    tcnt = Counter(THEME_SLUG.get(e["ty"], "info") for e in rows)
    chips = []
    for kr, slug in AREA_SLUG.items():
        if not cnt.get(slug):
            continue
        on = " on" if active == f"area:{slug}" else ""
        chips.append(f'<a class="{on.strip()}" href="/area/{slug}.html">{esc(kr)}'
                     f' <b>{cnt[slug]}</b></a>')
    for kr, slug in THEME_SLUG.items():
        if not tcnt.get(slug):
            continue
        on = " on" if active == f"theme:{slug}" else ""
        chips.append(f'<a class="{on.strip()}" href="/theme/{slug}.html">'
                     f'{THEME_ICON.get(kr, "")} {esc(kr)} <b>{tcnt[slug]}</b></a>')
    on = " on" if active == "all" else ""
    chips.append(f'<a class="{on.strip()}" href="/all.html">전체 글 <b>{len(rows)}</b></a>')
    return '<div class="hubbox">' + "".join(chips) + "</div>"


# ---------------------------------------------------------------------------
# 허브 페이지
# ---------------------------------------------------------------------------

def build_area_index(rows):
    total = len(rows)
    by_area = OrderedDict()
    for kr, slug in AREA_SLUG.items():
        group = [e for e in rows if AREA_SLUG.get(e["c"], "etc") == slug]
        if group:
            by_area[slug] = (kr, group)
    cards = []
    for slug, (kr, group) in by_area.items():
        cities = Counter(e["ci"] for e in group if e["ci"] not in ("", "전체", "기타"))
        top = ", ".join(name for name, _ in cities.most_common(6))
        sub = f" · {esc(top)}" if top else ""
        cards.append(
            f'<li><a href="/area/{slug}.html"><span class="t">{esc(kr)} 여행 글'
            f'{sub}</span><span class="meta">{len(group)}편</span></a></li>')
    body = (
        f"<h1>지역별 여행 글 모음</h1>"
        f'<p class="lead">국내·해외 {len(by_area)}개 지역, 모두 {total:,}편의 숙소·투어·여행지 글을 '
        "지역별로 정리했습니다. 지역을 고르면 그 지역의 글 전체를 한 번에 볼 수 있습니다.</p>"
        + hub_links(rows)
        + '<h2 class="g">지역 고르기</h2>'
        + '<ul class="pl">' + "".join(cards) + "</ul>"
        + '<p class="more"><a href="/all.html">전체 글 목록 보기 (' + f"{total:,}편)</a> · "
        '<a href="/rss.xml">RSS 구독</a></p>'
    )
    return page_shell(
        f"지역별 여행 글 모음 | {BRAND}",
        f"국내·해외 {len(by_area)}개 지역 {total:,}편의 여행 숙소·투어·축제 글을 지역별로 모았습니다.",
        f"{SITE}/area/", body,
        crumbs=f'<a href="/">홈</a> › 지역별 글',
    )


def build_area_page(rows, kr, slug, group):
    cities = OrderedDict()
    for e in group:
        key = e["ci"] if e["ci"] and e["ci"] != "전체" else "지역 전체"
        cities.setdefault(key, []).append(e)
    parts = [
        f"<h1>{esc(kr)} 여행 글 {len(group)}편</h1>",
        f'<p class="lead">{esc(kr)} 숙소·투어·티켓·축제·명소·여행 정보 글을 도시별로 모았습니다. '
        "아래 목록에서 원하는 글을 바로 열 수 있습니다.</p>",
        hub_links(rows, active=f"area:{slug}"),
    ]
    if kr == "국내":
        subs = OrderedDict()
        for e in group:
            subs.setdefault(REGION_SLUG.get(e["rg"], "etc"), []).append(e)
        chips = []
        for rkr, rslug in REGION_SLUG.items():
            if rslug in subs:
                chips.append(f'<a href="/area/korea-{rslug}.html">{esc(rkr)} '
                             f'<b>{len(subs[rslug])}</b></a>')
        parts.append('<h2 class="g">국내 지역별</h2><div class="hubbox">'
                     + "".join(chips) + "</div>")
    # 도시 순서: 글 많은 순
    order = sorted(cities.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    for city, items in order:
        parts.append(f'<h2 class="g">{esc(city)}<small>{len(items)}편</small></h2>')
        parts.append(post_list(items))
    parts.append('<p class="more"><a href="/all.html">전체 글 목록</a> · '
                 '<a href="/area/">지역별 글 모음</a> · <a href="/rss.xml">RSS 구독</a></p>')
    return page_shell(
        f"{kr} 여행 글 {len(group)}편 모음 | {BRAND}",
        f"{kr} 숙소·투어·티켓·축제·여행 정보 글 {len(group)}편을 도시별로 정리했습니다.",
        f"{SITE}/area/{slug}.html",
        "".join(parts),
        crumbs=f'<a href="/">홈</a> › <a href="/area/">지역별 글</a> › {esc(kr)}',
    )


def build_region_page(rows, rkr, rslug, group):
    cities = OrderedDict()
    for e in group:
        key = e["ci"] if e["ci"] and e["ci"] != "전체" else "지역 전체"
        cities.setdefault(key, []).append(e)
    parts = [
        f"<h1>국내 {esc(rkr)} 여행 글 {len(group)}편</h1>",
        f'<p class="lead">국내 {esc(rkr)} 지역 숙소·투어·축제·여행 정보 글을 도시별로 모았습니다.</p>',
        hub_links(rows, active="area:korea"),
        '<h2 class="g">다른 국내 지역</h2><div class="hubbox">'
        + "".join(f'<a href="/area/korea-{rslug}.html">{esc(rkr)}</a>'
                  for rkr, rslug in REGION_SLUG.items()) + "</div>",
    ]
    for city, items in sorted(cities.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        parts.append(f'<h2 class="g">{esc(city)}<small>{len(items)}편</small></h2>')
        parts.append(post_list(items))
    parts.append('<p class="more"><a href="/area/korea.html">국내 전체 글</a> · '
                 '<a href="/all.html">전체 글 목록</a></p>')
    return page_shell(
        f"국내 {rkr} 여행 글 {len(group)}편 | {BRAND}",
        f"국내 {rkr} 지역 숙소·투어·축제·여행 정보 글 {len(group)}편을 모았습니다.",
        f"{SITE}/area/korea-{rslug}.html",
        "".join(parts),
        crumbs=(f'<a href="/">홈</a> › <a href="/area/">지역별 글</a> › '
                f'<a href="/area/korea.html">국내</a> › {esc(rkr)}'),
    )


def build_theme_page(rows, ty, slug, group):
    areas = OrderedDict()
    for e in group:
        areas.setdefault(area_slug(e), []).append(e)
    parts = [
        f"<h1>{THEME_ICON.get(ty, '')} {esc(ty)} 글 {len(group)}편</h1>",
        f'<p class="lead">{esc(ty)} 카테고리의 숙소·투어·여행지 글 {len(group)}편을 '
        "지역별로 모았습니다.</p>",
        hub_links(rows, active=f"theme:{slug}"),
    ]
    for aslug, items in sorted(areas.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        kr = AREA_SLUG_R.get(aslug, "기타")
        parts.append(f'<h2 class="g"><a href="/area/{aslug}.html" style="color:inherit;'
                     f'text-decoration:none">{esc(kr)}</a><small>{len(items)}편</small></h2>')
        parts.append(post_list(items))
    parts.append('<p class="more"><a href="/all.html">전체 글 목록</a> · '
                 '<a href="/area/">지역별 글 모음</a> · <a href="/rss.xml">RSS 구독</a></p>')
    return page_shell(
        f"{ty} 여행 글 {len(group)}편 | {BRAND}",
        f"{ty} 카테고리 여행 글 {len(group)}편을 지역별로 정리했습니다.",
        f"{SITE}/theme/{slug}.html",
        "".join(parts),
        crumbs=f'<a href="/">홈</a> › {esc(ty)}',
    )


def build_all_page(rows):
    sections = OrderedDict()
    for e in rows:
        sections.setdefault(area_slug(e), []).append(e)
    parts = [
        f"<h1>전체 여행 글 {len(rows):,}편</h1>",
        '<p class="lead">인포투데이 트래블에 정리된 숙소·투어·축제·여행 정보 글 전체 목록입니다. '
        "지역별로 묶어 두었으니 원하는 지역 글을 바로 찾아보세요.</p>",
        hub_links(rows, active="all"),
    ]
    for aslug, items in sections.items():
        kr = AREA_SLUG_R.get(aslug, "기타")
        parts.append(f'<h2 class="g"><a href="/area/{aslug}.html" style="color:inherit;'
                     f'text-decoration:none">{esc(kr)}</a><small>{len(items)}편</small></h2>')
        parts.append('<div class="postlist">' + "".join(
            f'<a href="/p/{esc(e["slug"])}.html">{esc(e["t"])}</a>' for e in items) + "</div>")
    return page_shell(
        f"전체 여행 글 {len(rows):,}편 목록 | {BRAND}",
        f"인포투데이 트래블 전체 여행 글 {len(rows):,}편 목록. 지역별 숙소·투어·축제·여행 정보.",
        f"{SITE}/all.html", "".join(parts),
        crumbs='<a href="/">홈</a> › 전체 글 목록',
    )


def build_hubs(rows, verbose=True):
    AREA_DIR.mkdir(exist_ok=True)
    THEME_DIR.mkdir(exist_ok=True)
    written = 0

    def w(path, text):
        nonlocal written
        old = path.read_text(encoding="utf-8") if path.exists() else None
        if old != text:
            path.write_text(text, encoding="utf-8")
            written += 1

    w(AREA_DIR / "index.html", build_area_index(rows))
    for kr, slug in AREA_SLUG.items():
        group = [e for e in rows if area_slug(e) == slug]
        if group:
            w(AREA_DIR / f"{slug}.html", build_area_page(rows, kr, slug, group))
    for rkr, rslug in REGION_SLUG.items():
        group = [e for e in rows if e["c"] == "국내" and e["rg"] == rkr]
        if group:
            w(AREA_DIR / f"korea-{rslug}.html", build_region_page(rows, rkr, rslug, group))
    for ty, slug in THEME_SLUG.items():
        group = [e for e in rows if e["ty"] == ty]
        if group:
            w(THEME_DIR / f"{slug}.html", build_theme_page(rows, ty, slug, group))
    w(ROOT / "all.html", build_all_page(rows))
    if verbose:
        print(f"허브 갱신: {written}개 파일 변경 "
              f"(지역 {len(list(AREA_DIR.glob('*.html')))}, 카테고리 {len(list(THEME_DIR.glob('*.html')))})")


# ---------------------------------------------------------------------------
# RSS
# ---------------------------------------------------------------------------

def cdata(text):
    return "<![CDATA[" + str(text).replace("]]>", "]]&gt;") + "]]>"


def build_rss(rows, lm, verbose=True):
    items = []
    now = datetime.now(KST)
    prev = None
    first_dt = now
    # SNS 핫플처럼 블로그 글번호(n) 없이 큐레이션으로 올린 항목은 rows 끝(n=0)에
    # 묶여 RSS 최신 50건에서 빠진다. 발행일(dp)이 가장 최신 블로그 글만큼
    # 새로운 큐레이션 항목만 맨 앞에 넣어 새 소식이 피드에도 보이게 한다.
    newest_blog_dp = max((e.get("dp") or "" for e in rows if e.get("n")), default="")
    curated_top = [e for e in rows
                   if not e.get("n") and (e.get("dp") or "") >= newest_blog_dp]
    curated_top.sort(key=lambda e: (e.get("dp") or "", e.get("insta_no") or 0), reverse=True)
    feed_rows = curated_top + rows[:max(0, RSS_LIMIT - len(curated_top))]
    for idx, e in enumerate(feed_rows):
        day = e.get("dp") or lm.get(e["slug"])
        dt = None
        if day:
            try:
                dt = datetime.strptime(day, "%Y-%m-%d").replace(hour=8, minute=0, tzinfo=KST)
            except ValueError:
                dt = None
        if dt is None:
            dt = now - timedelta(hours=idx)
        if dt > now:
            dt = now - timedelta(minutes=idx)
        # 최신 글이 위로 오도록 pubDate 를 내림차순으로 맞춘다
        if prev is not None and dt >= prev:
            dt = prev - timedelta(minutes=1)
        prev = dt
        if idx == 0:
            first_dt = dt
        desc = first_sentences(e.get("ds"))
        title = cdata(e["t"])
        items.append(
            "<item>"
            f"<title>{esc(e['t'])}</title>"
            f"<link>{esc(post_url(e['slug']))}</link>"
            f'<guid isPermaLink="true">{esc(post_url(e["slug"]))}</guid>'
            f"<pubDate>{format_datetime(dt)}</pubDate>"
            f"<category>{esc(e['c'])} · {esc(e['ty'])}</category>"
            f"<description>{esc(desc)}</description>"
            "</item>"
        )
    last_dt = first_dt
    text = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "<channel>"
        f"<title>{esc(BRAND)}</title>"
        f"<link>{SITE}/</link>"
        f'<atom:link href="{SITE}/rss.xml" rel="self" type="application/rss+xml"/>'
        "<description>국내·해외 여행지 숙소·투어·티켓·축제·맛집 정보를 지역별로 정리한 "
        "인포투데이 트래블의 최신 글입니다.</description>"
        "<language>ko-KR</language>"
        f"<lastBuildDate>{format_datetime(last_dt)}</lastBuildDate>"
        "<copyright>인포투데이 트래블</copyright>"
        f"<generator>{BRAND}</generator>"
        + "".join(items)
        + "</channel></rss>\n"
    )
    old = RSS_PATH.read_text(encoding="utf-8") if RSS_PATH.exists() else None
    if old != text:
        RSS_PATH.write_text(text, encoding="utf-8")
        if verbose:
            print(f"rss.xml 갱신: 글 {len(items)}건 / {len(text):,} bytes")
    elif verbose:
        print(f"rss.xml 변경 없음 (글 {len(items)}건)")


# ---------------------------------------------------------------------------
# 상세 페이지 관련 글 + RSS 링크
# ---------------------------------------------------------------------------

def pick_related(e, rows):
    """같은 도시 → 같은 국가 → 같은 카테고리 순으로 8개. 슬래그 해시로 시작점을
    돌려 페이지마다 다른 조합이 걸리게 한다(순환·분산)."""
    others = [x for x in rows if x["slug"] != e["slug"]]
    seed = int(md5(e["slug"].encode()).hexdigest()[:8], 16)
    picked = []
    used = {e["slug"]}

    def take(pool, count, salt=0):
        if not pool or count <= 0:
            return
        pool = sorted(pool, key=lambda x: x["n"], reverse=True)
        start = (seed >> (salt * 5)) % len(pool)
        idx = start
        tries = 0
        while len(picked) < RELATED_COUNT and count > 0 and tries < len(pool) * 2:
            cand = pool[idx % len(pool)]
            if cand["slug"] not in used:
                used.add(cand["slug"])
                picked.append(cand)
                count -= 1
            idx += 1
            tries += 1

    not_unknown = ("", "전체", "기타")
    same_city = [x for x in others if x["ci"] == e["ci"] and e["ci"] not in not_unknown]
    take(same_city, 3, 1)
    same_area_type = [x for x in others
                      if x["c"] == e["c"] and x["ty"] == e["ty"]]
    take(same_area_type, 5, 2)
    same_area = [x for x in others if x["c"] == e["c"]]
    take(same_area, RELATED_COUNT, 3)
    if len(picked) < RELATED_COUNT:
        same_theme = [x for x in others if x["ty"] == e["ty"]]
        take(same_theme, RELATED_COUNT, 4)
    if len(picked) < RELATED_COUNT:
        take(others, RELATED_COUNT, 5)
    return picked[:RELATED_COUNT]


def related_block(e, rows):
    rel = pick_related(e, rows)
    if not rel:
        return ""
    head = "같은 지역에서 함께 보면 좋은 글" if any(
        x["c"] == e["c"] for x in rel[:3]) else "함께 보면 좋은 글"
    items = "".join(
        f'<li><a href="/p/{esc(x["slug"])}.html">{esc(x["t"])}'
        f'<i>{esc(x["c"])} · {esc(x["ci"])} · {esc(x["ty"])}</i></a></li>'
        for x in rel)
    hub = [f'<a href="/area/{area_slug(e)}.html">{esc(e["c"])} 글 전체 보기</a>']
    r = region_slug(e)
    if r:
        hub.append(f'<a href="/area/korea-{r}.html">국내 {esc(e["rg"])} 글 보기</a>')
    hub.append(f'<a href="/theme/{theme_slug(e)}.html">{esc(e["ty"])} 글 전체 보기</a>')
    hub.append('<a href="/all.html">전체 글 목록</a>')
    return (f"{REL_START}"
            f'<section class="tr-rel"><h2>{esc(head)}</h2><ul>{items}</ul>'
            f'<div class="tr-hub">{"".join(hub)}</div></section>'
            f"{REL_END}")


RSS_HEAD_LINK = (f'<link rel="alternate" type="application/rss+xml" '
                 f'title="{BRAND} 전체 글" href="{SITE}/rss.xml">')


def patch_detail_page(text, e, rows):
    """상세 페이지에 RSS 링크·관련 글 블록을 넣는다. 나머지는 그대로 둔다."""
    changed = False
    if RSS_HEAD_LINK not in text:
        marker = "</head>"
        if marker in text:
            text = text.replace(marker, RSS_HEAD_LINK + marker, 1)
            changed = True
    if REL_CSS_MARK not in text:
        if "</style>" in text:
            text = text.replace("</style>", REL_CSS + "</style>", 1)
            changed = True
        else:
            text = text.replace("</head>", f"<style>{REL_CSS}</style></head>", 1)
            changed = True
    block = related_block(e, rows)
    if REL_START in text and REL_END in text:
        new = re.sub(re.escape(REL_START) + r".*?" + re.escape(REL_END), block, text,
                     count=1, flags=re.S)
        if new != text:
            text = new
            changed = True
    elif block:
        anchor = '<a class="back2"'
        if anchor in text:
            text = text.replace(anchor, block + anchor, 1)
            changed = True
        elif "</main>" in text:
            text = text.replace("</main>", block + "</main>", 1)
            changed = True
    return text, changed


def patch_pages(rows, verbose=True, only=None):
    by_slug = {e["slug"]: e for e in rows}
    changed = 0
    checked = 0
    targets = []
    if only:
        for s in only:
            name = str(s)
            if name.endswith(".html"):
                name = name[:-5]
            targets.append(P_DIR / f"{name}.html")
    else:
        targets = sorted(P_DIR.glob("*.html"))
    for path in targets:
        if not path.exists():
            continue
        e = by_slug.get(path.stem)
        if not e:
            continue
        text = path.read_text(encoding="utf-8")
        new, did = patch_detail_page(text, e, rows)
        checked += 1
        if did:
            path.write_text(new, encoding="utf-8")
            changed += 1
    if verbose:
        print(f"상세 페이지 관련 글: {checked:,}개 확인 / {changed:,}개 갱신")
    return changed


# ---------------------------------------------------------------------------
# 홈(index.html) 정적 링크 — 크롤러가 JS 없이도 허브에 닿게
# ---------------------------------------------------------------------------

HOME_START = "<!--HUBNAV_START-->"
HOME_END = "<!--HUBNAV_END-->"


def home_block(rows):
    cnt = Counter(area_slug(e) for e in rows)
    chips = "".join(
        f'<a href="/area/{slug}.html">{esc(kr)} <b>{cnt[slug]}</b></a>'
        for kr, slug in AREA_SLUG.items() if cnt.get(slug))
    th = Counter(theme_slug(e) for e in rows)
    tchips = "".join(
        f'<a href="/theme/{slug}.html">{THEME_ICON.get(ty, "")} {esc(ty)} <b>{th[slug]}</b></a>'
        for ty, slug in THEME_SLUG.items() if th.get(slug))
    css = ("<style>.hubsites{max-width:1120px;margin:26px auto 0;padding:0 16px 10px}"
           ".hubsites h2{font-size:17px;margin:0 0 10px;color:#173a5e}"
           ".hubsites .hb{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 14px}"
           ".hubsites .hb a{background:#fff;border:1px solid #e3e9ef;border-radius:999px;"
           "padding:7px 13px;font-size:13.5px;font-weight:700;color:#33404f;text-decoration:none}"
           ".hubsites .hb a b{color:#0e7c86}</style>")
    return (f"{HOME_START}{css}"
            '<section class="hubsites"><h2>지역별 여행 글</h2>'
            f'<div class="hb">{chips}<a href="/all.html">전체 글 <b>{len(rows)}</b></a></div>'
            f'<h2>카테고리</h2><div class="hb">{tchips}'
            '<a href="/rss.xml">RSS 구독</a></div></section>'
            f"{HOME_END}")


def patch_home(rows, verbose=True):
    path = ROOT / "index.html"
    if not path.exists():
        return False
    text = path.read_text(encoding="utf-8")
    block = home_block(rows)
    changed = False
    if HOME_START in text and HOME_END in text:
        new = re.sub(re.escape(HOME_START) + r".*?" + re.escape(HOME_END), block, text,
                     count=1, flags=re.S)
    else:
        anchor = "<footer>"
        new = text.replace(anchor, block + anchor, 1) if anchor in text else text + block
    if new != text:
        path.write_text(new, encoding="utf-8")
        changed = True
    if RSS_HEAD_LINK not in new:
        newer = new.replace("</head>", RSS_HEAD_LINK + "</head>", 1)
        path.write_text(newer, encoding="utf-8")
        changed = True
    if verbose and changed:
        print("홈(index.html) 지역·카테고리 허브 링크 갱신")
    return changed


# ---------------------------------------------------------------------------
# sitemap: 허브·전체 목록·rss 추가
# ---------------------------------------------------------------------------

def patch_sitemap(verbose=True):
    text = SITEMAP_PATH.read_text(encoding="utf-8")
    today = datetime.now(KST).strftime("%Y-%m-%d")
    rows = SITEMAP_PATH.parent / "sitemap.xml"
    urls = []
    area_dir_url = f"{SITE}/area/"
    urls.append(area_dir_url)
    for path in sorted(AREA_DIR.glob("*.html")):
        if path.stem == "index":
            continue
        urls.append(f"{SITE}/area/{path.stem}.html")
    for path in sorted(THEME_DIR.glob("*.html")):
        urls.append(f"{SITE}/theme/{path.stem}.html")
    urls.append(f"{SITE}/all.html")
    missing = [u for u in urls if f"<loc>{u}</loc>" not in text]
    if not missing:
        if verbose:
            print("사이트맵: 허브 URL 이미 등록됨")
        return False
    add = "".join(f"  <url><loc>{u}</loc><lastmod>{today}</lastmod></url>\n" for u in missing)
    text = text.replace("</urlset>", add + "</urlset>")
    rows.write_text(text, encoding="utf-8")
    if verbose:
        print(f"사이트맵에 허브 {len(missing)}개 추가")
    return True


# ---------------------------------------------------------------------------
# 진입점
# ---------------------------------------------------------------------------

def refresh(verbose=True, only=None):
    rows = load_data()
    lm = lastmod_map()
    build_rss(rows, lm, verbose)
    build_hubs(rows, verbose)
    patch_pages(rows, verbose, only)
    patch_home(rows, verbose)
    patch_sitemap(verbose)


def check():
    rows = load_data()
    problems = []
    if not RSS_PATH.exists():
        problems.append("rss.xml 없음")
    for kr, slug in AREA_SLUG.items():
        if any(area_slug(e) == slug for e in rows) and not (AREA_DIR / f"{slug}.html").exists():
            problems.append(f"지역 허브 없음: {slug}")
    for ty, slug in THEME_SLUG.items():
        if any(theme_slug(e) == slug for e in rows) and not (THEME_DIR / f"{slug}.html").exists():
            problems.append(f"카테고리 허브 없음: {slug}")
    if not (ROOT / "all.html").exists():
        problems.append("all.html 없음")
    no_rel = []
    for e in rows:
        path = P_DIR / f"{e['slug']}.html"
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        if REL_START not in text or RSS_HEAD_LINK not in text:
            no_rel.append(e["slug"])
    if no_rel:
        problems.append(f"관련 글/RSS 링크 누락 페이지 {len(no_rel)}개 (예: {no_rel[:3]})")
    print("검사 결과: " + ("정상" if not problems else "문제 있음"))
    for p in problems:
        print("  -", p)
    return 0 if not problems else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rss", action="store_true")
    ap.add_argument("--hubs", action="store_true")
    ap.add_argument("--relate", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    rows = load_data()
    lm = lastmod_map()
    if not (args.rss or args.hubs or args.relate):
        refresh()
        return 0
    if args.rss:
        build_rss(rows, lm)
    if args.hubs:
        build_hubs(rows)
    if args.relate:
        patch_pages(rows)
        patch_home(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
