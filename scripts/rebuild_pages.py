#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
모든 p/*.html 을 data.json 기준으로 신형 템플릿으로 다시 만든다.

- scripts/update_travel.py 의 render_page() 를 그대로 쓰므로
  자동 증분 업데이트로 새로 생기는 글과 모양이 완전히 같다.
- 구형 문구('한눈에 보는 핵심 요약', '상품 소개')가 남아 있는지 검사한다.

사용법
  python3 scripts/rebuild_pages.py --check     # 구형 페이지·누락 검사만
  python3 scripts/rebuild_pages.py --dry-run   # 변경 미리보기(파일 미기록)
  python3 scripts/rebuild_pages.py             # 전체 재생성
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import update_travel as ut  # noqa: E402

def scan_old():
    """구형 문구가 남아 있는 페이지 목록."""
    hits = []
    for path in sorted(ut.P_DIR.glob("*.html")):
        text = path.read_text(encoding="utf-8")
        found = [m for m in ("한눈에 보는 핵심 요약", "상품 소개") if m in text]
        if found:
            hits.append((path.name, found))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    data = ut.load_data()
    today = datetime.now(ut.KST).strftime("%Y-%m-%d")

    if args.check:
        slugs = []
        seen = set()
        for e in data:
            s = str(e.get("slug"))
            if s not in seen:
                seen.add(s)
                slugs.append(s)
        missing = [s for s in slugs if not (ut.P_DIR / f"{s}.html").exists()]
        extra = [p.stem for p in ut.P_DIR.glob("*.html") if p.stem not in seen]
        hits = scan_old()
        side_missing = [p.name for p in ut.P_DIR.glob("*.html")
                        if 'class="side"' not in p.read_text(encoding="utf-8")]
        print(f"data {len(data)}건 / slug {len(slugs)} / 페이지 {len(list(ut.P_DIR.glob('*.html')))}")
        print(f"페이지 누락 {len(missing)} / data에 없는 페이지 {len(extra)}")
        print(f"구형 문구 남은 페이지 {len(hits)}")
        for name, found in hits[:10]:
            print("  ", name, found)
        print(f"사이드바 없는 페이지 {len(side_missing)}")
        for name in side_missing[:10]:
            print("  ", name)
        return 0 if not (missing or hits or side_missing) else 1

    rendered = {}
    seen = set()
    for e in data:
        slug = str(e.get("slug"))
        if slug in seen:
            continue
        seen.add(slug)
        rendered[slug] = ut.render_page(e, today)

    if args.dry_run:
        print(f"[dry-run] {len(rendered)}개 페이지 생성 예정")
        return 0

    changed = 0
    for slug, html in rendered.items():
        path = ut.P_DIR / f"{slug}.html"
        if path.exists() and path.read_text(encoding="utf-8") == html:
            path.touch()
            continue
        path.write_text(html, encoding="utf-8")
        changed += 1
    print(f"완료: 페이지 {len(rendered)}건 중 {changed}건 갱신")
    hits = scan_old()
    print(f"구형 문구 남은 페이지 {len(hits)}")
    return 0 if not hits else 1


if __name__ == "__main__":
    sys.exit(main())
