#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
모든 p/*.html 을 data.json 기준으로 다시 만든다.

- scripts/update_travel.py 의 render_page() 를 그대로 쓰므로
  자동 증분 업데이트로 새로 생기는 글과 모양이 완전히 같다.
- 원고 규격은 scripts/TRAVEL_STYLE.md (소개 → 기본 정보 → 특장점 → 실제 이용 후기 요약).
- data.json 의 ds 가 구(舊) 구조면 ds_to_v3() 로 새 4단으로 정규화하고 다시 저장한다.
- scripts/curated_ds.py 에 있는 글은 원문 분석 수작업 원고로 덮어쓴다.

사용법
  python3 scripts/rebuild_pages.py --check     # 구형 페이지·누락 검사만
  python3 scripts/rebuild_pages.py --dry-run   # 변경 미리보기(파일 미기록)
  python3 scripts/rebuild_pages.py             # 전체 재생성
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import update_travel as ut  # noqa: E402
import ds_style as DS  # noqa: E402
from curated_ds import CURATED  # noqa: E402

OLD_MARKS = ("한눈에 보는 핵심 요약", "상품 소개", "이런 분께 추천해요")


def scan_old():
    """구형 문구가 남아 있는 페이지 목록."""
    hits = []
    for path in sorted(ut.P_DIR.glob("*.html")):
        text = path.read_text(encoding="utf-8")
        found = [m for m in OLD_MARKS if m in text]
        if found:
            hits.append((path.name, found))
    return hits


def normalize_data(data):
    """data.json 항목의 ds 를 새 4단으로 정규화하고 수작업 원고를 덮어쓴다."""
    changed = 0
    for e in data:
        slug = str(e.get("slug"))
        cur = CURATED.get(slug)
        if cur:
            for key in ("ty", "sh", "ds"):
                if key in cur and e.get(key) != cur[key]:
                    e[key] = cur[key]
                    changed += 1
            continue
        new_ds = DS.ds_to_v3(e.get("ds", ""), e)
        if new_ds != e.get("ds"):
            e["ds"] = new_ds
            changed += 1
    return changed


def dump_data(data):
    """KEY_ORDER 순서를 지켜 data.json 을 다시 쓴다."""
    rows = []
    for e in data:
        row = {k: e[k] for k in ut.KEY_ORDER if k in e}
        for k, v in e.items():
            if k not in row:
                row[k] = v
        rows.append(row)
    text = "[" + ",".join(json.dumps(r, ensure_ascii=False, separators=(",", ":"))
                          for r in rows) + "]"
    ut.DATA_PATH.write_text(text, encoding="utf-8")
    return len(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    data = ut.load_data()
    today = datetime.now(ut.KST).strftime("%Y-%m-%d")

    if args.check:
        slugs, seen = [], set()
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
        stale_ds = [e["slug"] for e in data if DS.S_REVIEW not in (e.get("ds") or "")]
        print(f"data {len(data)}건 / slug {len(slugs)} / 페이지 {len(list(ut.P_DIR.glob('*.html')))}")
        print(f"페이지 누락 {len(missing)} / data에 없는 페이지 {len(extra)}")
        print(f"구형 문구 남은 페이지 {len(hits)}")
        for name, found in hits[:10]:
            print("  ", name, found)
        print(f"사이드바 없는 페이지 {len(side_missing)}")
        print(f"ds 가 새 구조가 아닌 항목 {len(stale_ds)}")
        for s in stale_ds[:5]:
            print("  ", s)
        return 0 if not (missing or hits or side_missing or stale_ds) else 1

    changed_ds = normalize_data(data)
    print(f"ds 정규화·수작업 원고 적용: {changed_ds}건")
    # SNS 번호(insta_no)는 scripts/sns_numbers.json 이 원본이다 — 전체 재작성 때도 다시 붙인다.
    sns_fixed = ut.apply_sns_numbers(data)
    if sns_fixed:
        print("SNS 번호 복원: " + ", ".join(f"{s}→{n}번" for s, n in sns_fixed))

    rendered, seen = {}, set()
    for e in data:
        slug = str(e["slug"])
        if slug in seen:
            continue
        seen.add(slug)
        rendered[slug] = ut.render_page(e, today)

    if args.dry_run:
        print(f"[dry-run] {len(rendered)}개 페이지 생성 예정, data.json 미기록")
        return 0

    dump_data(data)
    changed = 0
    for slug, html in rendered.items():
        path = ut.P_DIR / f"{slug}.html"
        if path.exists() and path.read_text(encoding="utf-8") == html:
            continue
        path.write_text(html, encoding="utf-8")
        changed += 1
    print(f"완료: 페이지 {len(rendered)}건 중 {changed}건 갱신, data.json {len(data)}건")
    hits = scan_old()
    print(f"구형 문구 남은 페이지 {len(hits)}")
    # 전체 재생성 뒤에도 상세 페이지 관련 글·지역/카테고리 허브·RSS를 다시 붙인다.
    try:
        import hubs_related
        hubs_related.refresh(verbose=True)
    except Exception as exc:  # noqa: BLE001
        print(f"! 허브·RSS 갱신 실패: {exc}")
    return 0 if not hits else 1


if __name__ == "__main__":
    sys.exit(main())
