#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""지정한 slug 의 네이버 블로그 원문을 읽어 blocks 를 .cache_blocks/{slug}.json 으로 저장한다.

  python3 scripts/fetch_blocks.py 224505248608 224503061453 ...

원문 재구성(소개 기사형) 작업용 보조 도구. 사이트 생성에는 쓰지 않는다.
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import update_travel as ut  # noqa: E402

OUT = ROOT / ".cache_blocks"


def main():
    OUT.mkdir(exist_ok=True)
    slugs = sys.argv[1:]
    for i, slug in enumerate(slugs, 1):
        path = OUT / f"{slug}.json"
        if path.exists():
            print(f"[{i}/{len(slugs)}] skip {slug}")
            continue
        for attempt in range(3):
            try:
                raw = ut.http_get(f"https://m.blog.naver.com/{ut.BLOG_ID}/{slug}", timeout=40)
                html = ut.decode(raw)
                parsed = ut.parse_post_html(html)
                if not parsed["blocks"]:
                    raise RuntimeError("empty blocks")
                path.write_text(json.dumps(parsed, ensure_ascii=False), encoding="utf-8")
                print(f"[{i}/{len(slugs)}] ok {slug} blocks={len(parsed['blocks'])} "
                      f"images={len(parsed['images'])}")
                break
            except Exception as exc:  # noqa: BLE001
                print(f"[{i}/{len(slugs)}] fail {slug} ({exc})")
                time.sleep(6 * (attempt + 1))
        time.sleep(1.6)
    return 0


if __name__ == "__main__":
    sys.exit(main())
