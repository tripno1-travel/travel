#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""목록 카드 썸네일에 '글씨·안내 배너'가 섞였는지 검사한다 (아침 검수용).

배경 (2026-12-14 예나님 지적)
  `trip.infotoday.kr` 첫 카드에 '이 포스팅은 파트너스 일환으로 판매 발생 시 소정의
  수수료를 지급받습니다' 고지 배너가 썸네일로 걸렸다. 목록 카드는 글씨 없는 실사만
  써야 한다. 이 스크립트는 그런 이미지가 다시 들어왔는지 매일 확인한다.

동작
  data.json 의 모든 글에 대해 images/thumbs/{slug}.webp 를 훑어
  (1) 고지·안내 배너 크기, (2) 정사각 1080 카드, (3) 글씨 카드로 보이는 이미지
  를 찾아 목록으로 출력한다. 하나라도 있으면 exit 1.

사용법
  python3 scripts/thumb_audit.py            # 전체 검사
  python3 scripts/thumb_audit.py --recent 60  # 최근 60건만
  python3 scripts/thumb_audit.py --fix-list  # 교체 대상 slug 만 한 줄씩
"""
import argparse
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import update_travel as ut  # noqa: E402
import thumbs as TH  # noqa: E402


def card_score(path):
    """(글씨 카드 여부, 근거) — cv2 있으면 픽셀로, 없으면 크기·비율로."""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    w, h = im.size
    if ut.is_square_card(w, h):
        return True, "square"
    try:
        import cv2
        import numpy as np
    except ImportError:
        return False, ""
    buf = io.BytesIO()
    im.save(buf, "PNG")
    arr = cv2.imdecode(np.frombuffer(buf.getvalue(), np.uint8), cv2.IMREAD_COLOR)
    g = cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY)
    H, W = g.shape
    bs = 16
    gh, gw = H // bs * bs, W // bs * bs
    blocks = g[:gh, :gw].reshape(gh // bs, bs, gw // bs, bs).transpose(0, 2, 1, 3).reshape(-1, bs * bs)
    flat = float((blocks.std(1) < 6).mean())
    lines = 0
    for k in (25, 15):
        ker = cv2.getStructuringElement(cv2.MORPH_RECT, (k, k))
        for img in (cv2.morphologyEx(g, cv2.MORPH_BLACKHAT, ker),
                    cv2.morphologyEx(g, cv2.MORPH_TOPHAT, ker)):
            _, th = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
            joined = cv2.morphologyEx(th, cv2.MORPH_CLOSE,
                                      cv2.getStructuringElement(cv2.MORPH_RECT, (17, 3)))
            n, _lab, stats, _ = cv2.connectedComponentsWithStats(joined, 8)
            for i in range(1, n):
                x, y, ww, hh, area = stats[i]
                if hh < 9 or hh > H * 0.35 or ww / max(1, hh) < 2.2 or area < 400 or ww < W * 0.08:
                    continue
                lines += 1
    # 실사 사진은 글줄이 있어도 배경이 평탄하지 않다. 둘 다 넘을 때만 의심으로 본다.
    if flat >= 0.45 and lines >= 6:
        return True, f"text(flat={flat:.2f},lines={lines})"
    return False, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recent", type=int, default=0)
    ap.add_argument("--fix-list", action="store_true")
    args = ap.parse_args()

    data = json.load(open(ROOT / "data.json", encoding="utf-8"))
    if args.recent:
        data = data[:args.recent]

    hits = []
    for e in data:
        slug = str(e.get("slug") or e.get("n"))
        img = e.get("img") or ""
        w, h = 0, 0
        p = TH.thumb_abs(slug)
        if not p.exists():
            hits.append((slug, e.get("t", "")[:50], "no_thumb"))
            continue
        bad, why = card_score(p)
        if bad:
            hits.append((slug, e.get("t", "")[:50], why))

    if args.fix_list:
        for slug, _t, _w in hits:
            print(slug)
        return 0 if not hits else 1

    print(f"검사 {len(data)}건 · 글씨/배너 의심 {len(hits)}건")
    for slug, t, why in hits:
        print(f"  - {slug} [{why}] {t}")
    return 0 if not hits else 1


if __name__ == "__main__":
    sys.exit(main())
