#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
상세 페이지 검사 — 마침표 뒤 줄바꿈(공통 제작 원칙 §13-1)과 기존 규격 회귀.

기본 검사
  · 본문 `.desc` 의 `<p>` 안에서 두 문장이 `<br>` 없이 한 줄에 붙은 건수 → 0 이어야 한다.
  · `p.tee-cta`(CTA 링크)는 제외한다.
  · 소수·날짜(`1.5`, `2026.12.06`)는 마침표 뒤에 공백이 없어 걸리지 않는다.

`--full` 회귀 검사
  · 4단 구조(h2 + 실제 이용 후기 요약), 가격 숫자, `~요`체, 사이드바, 썸네일 폴백,
    애드센스, GA4, 네이버 소유확인 메타.

사용법
  python3 scripts/qa_sentence_breaks.py
  python3 scripts/qa_sentence_breaks.py --full
  python3 scripts/qa_sentence_breaks.py --full --sample 5   # 실패 예시 5건 출력
"""

import argparse
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P_DIR = ROOT / "p"

DESC = re.compile(r'<div class="desc">(.*?)</div>', re.S)
P_TAG = re.compile(r"<p(\s[^>]*)?>(.*?)</p>", re.S)
TAG = re.compile(r"<[^>]+>")
# 마침표 + 공백 + 다음 문장 시작 (앞이 마침표/말줄임표면 제외)
TWO_SENT = re.compile(r"(?<![.\u2026])\.\s+(?=[\uac00-\ud7a3A-Za-z0-9\"\u201c'(\[])")
PRICE = re.compile(r"\d[\d,]*\s*(?:원|엔|달러|바트)")
# '중요·필요·주요' 같은 명사 끝 '요'는 제외하고 서술어 어미만 잡는다
YO = re.compile(r"(?<![중필주])요\s*(?:[.!?<]|$)|답니다|랍니다|더라고요|거든요")
REQUIRED = {
    "사이드바": 'class="side"',
    "쿠폰 배너": "coupon.infotoday.kr",
    "제휴 배너 3종": 'class="affbox"',
    "썸네일 폴백": 'data-fb2=',
    "애드센스": "ca-pub-7295173736023787",
    "GA4": "G-MGH673Q42K",
    "네이버 소유확인": "naver-site-verification",
    "JSON-LD": '"@type":"Article"',
}


def plain(fragment):
    return html.unescape(TAG.sub("", fragment)).strip()


def check_page(path):
    raw = path.read_text(encoding="utf-8")
    m = DESC.search(raw)
    out = {"slug": path.stem, "two_sent": [], "price": [], "yo": [], "missing": [],
           "br": 0}
    if not m:
        out["missing"].append("desc")
        return out
    desc = m.group(1)
    if "<h3>실제 이용 후기 요약</h3>" not in desc:
        out["missing"].append("4단(후기 요약)")
    for pm in P_TAG.finditer(desc):
        attrs = pm.group(1) or ""
        body = pm.group(2)
        if "tee-cta" in attrs:
            continue
        out["br"] += body.count("<br>")
        if TWO_SENT.search(body):
            out["two_sent"].append(plain(body))
    text = plain(desc)
    price = PRICE.search(text)
    if price:
        out["price"].append(price.group(0))
    for line in TAG.split(desc):
        line = html.unescape(line)
        if line.strip() and YO.search(line):
            out["yo"].append(line.strip())
    for name, needle in REQUIRED.items():
        if needle not in raw:
            out["missing"].append(name)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--sample", type=int, default=3)
    args = ap.parse_args()

    pages = sorted(P_DIR.glob("*.html"))
    bad = []
    total_br = 0
    for path in pages:
        r = check_page(path)
        total_br += r["br"]
        if r["two_sent"] or (args.full and (r["price"] or r["yo"] or r["missing"])):
            bad.append(r)

    print(f"페이지 {len(pages)}건 / 본문 <br> {total_br}개")
    print(f"두 문장이 한 줄에 붙은 페이지 {sum(1 for r in bad if r['two_sent'])}건"
          f" (문단 {sum(len(r['two_sent']) for r in bad)}개)")
    if args.full:
        print(f"가격 숫자 {sum(len(r['price']) for r in bad)}건")
        print(f"~요체 {sum(len(r['yo']) for r in bad)}건")
        print(f"규격 누락 {sum(len(r['missing']) for r in bad)}건")
        for r in bad:
            for miss in r["missing"]:
                print("   누락", r["slug"], miss)
            for p in r["price"]:
                print("   가격", r["slug"], p)
            for y in r["yo"]:
                print("   ~요", r["slug"], y[:60])
    for r in bad[:args.sample]:
        for s in r["two_sent"][:2]:
            print("   한 줄", r["slug"], s[:90])
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
