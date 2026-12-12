#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""목록 카드·사이드바용 썸네일(WebP) 생성기.

배경
  네이버 postfiles 이미지는 `?type=w3840` 원본만 열려(다른 크기는 404) PNG 1MB 안팎이다.
  목록 카드 24장이면 24MB를 받게 되어 모바일에서 느리다.
  그래서 원본을 한 번 받아 600px WebP(보통 20~40KB)로 줄여 저장소 images/thumbs/ 에 둔다.

동작
  data.json 의 각 글 img(대표 이미지)를 읽어 images/thumbs/{slug}.webp 를 만든다.
  - 대표 이미지가 사이트 안(/images/...)이면 그 파일을 그대로 읽는다.
  - 바깥 URL(postfiles·withstatic 등)이면 Referer 없이 받아 온다(사이트가 no-referrer 로 여는 것과 같다).
  - 이미 썸네일이 있으면 건너뛴다(증분).
  - data.json 의 각 항목에 "timg": "/images/thumbs/{slug}.webp" 를 채운다(상세 대표 이미지 img 는 그대로).

자동 업데이트
  scripts/update_travel.py 가 새 글을 만들 때 이 모듈의 build_thumb() 를 호출한다.
  Pillow 가 없으면 조용히 건너뛰고(카드는 원본 이미지로 표시) 안내만 남긴다.

사용법
  python3 scripts/thumbs.py --check      # 현황만
  python3 scripts/thumbs.py --all        # 없는 썸네일 전부 생성 + data.json timg 채우기
  python3 scripts/thumbs.py --slug gm62  # 한 글만
"""

import argparse
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data.json"
THUMB_DIR = ROOT / "images" / "thumbs"
SITE = "https://trip.infotoday.kr"
THUMB_W = 600
QUALITY = 72
CREATED = []  # 이번 실행에서 실제로 만든 썸네일 경로(update_travel.py 가 git add 판단에 쓴다)
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")


def _pil():
    try:
        from PIL import Image
        return Image
    except ImportError:
        # GitHub Actions 러너에는 Pillow 가 기본 설치되어 있지 않다. 워크플로 수정 없이도
        # 새 글 썸네일이 만들어지도록 최초 1회만 조용히 설치한다.
        try:
            import subprocess
            subprocess.run([sys.executable, "-m", "pip", "install", "--quiet",
                            "--disable-pip-version-check", "pillow"],
                           check=True, timeout=180)
            from PIL import Image
            return Image
        except Exception:  # noqa: BLE001
            print("  ! Pillow 없음 — 썸네일을 건너뜁니다(카드는 원본 이미지로 표시)")
            return None


def thumb_rel(slug):
    return f"/images/thumbs/{slug}.webp"


def thumb_abs(slug):
    return THUMB_DIR / f"{slug}.webp"


def _local_path(url):
    """사이트 안 이미지 URL → 로컬 파일 경로(없으면 None)."""
    if url.startswith("/images/"):
        p = ROOT / url.lstrip("/")
        return p if p.exists() else None
    if url.startswith(SITE + "/images/"):
        p = ROOT / url[len(SITE) + 1:]
        return p if p.exists() else None
    return None


def _download(url, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA, "Accept": "image/avif,image/webp,image/*,*/*;q=0.8"})
            with urllib.request.urlopen(req, timeout=40) as r:
                ctype = r.headers.get("Content-Type", "")
                if not ctype.startswith("image/"):
                    raise ValueError(f"not an image: {ctype}")
                return r.read()
        except (urllib.error.URLError, urllib.error.HTTPError, ValueError, TimeoutError) as e:
            last = e
            time.sleep(1.2 * (i + 1))
    raise last


def build_thumb(slug, img, force=False, quiet=True):
    """slug 의 썸네일을 만들고 상대 경로를 돌려준다. 실패하면 ""(빈 문자열)."""
    slug = str(slug)
    if not img:
        return ""
    out = thumb_abs(slug)
    rel = thumb_rel(slug)
    if out.exists() and out.stat().st_size > 0 and not force:
        return rel
    Image = _pil()
    if Image is None:
        return ""
    try:
        local = _local_path(img)
        raw = None
        if local is not None:
            raw = local.read_bytes()
        else:
            raw = _download(img)
        im = Image.open(io.BytesIO(raw))
        im.seek(0)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
        if im.width > THUMB_W:
            im = im.resize((THUMB_W, round(im.height * THUMB_W / im.width)), Image.LANCZOS)
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".webp.part")
        im.save(tmp, "WEBP", quality=QUALITY, method=5)
        os.replace(tmp, out)
        CREATED.append(str(out))
        if not quiet:
            print(f"  {slug} {len(raw)//1024}KB → {out.stat().st_size//1024}KB {im.size}")
        return rel
    except Exception as e:  # noqa: BLE001
        if not quiet:
            print(f"  ! {slug} 실패: {e}")
        return ""


def load_data():
    with open(DATA_PATH, encoding="utf-8") as f:
        return json.load(f)


def save_data(data):
    text = "[" + ",".join(json.dumps(r, ensure_ascii=False, separators=(",", ":"))
                          for r in data) + "]"
    DATA_PATH.write_text(text, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="없는 썸네일 전부 생성")
    ap.add_argument("--check", action="store_true", help="현황만 보기")
    ap.add_argument("--slug", help="한 글만 생성")
    ap.add_argument("--force", action="store_true", help="있어도 다시 만들기")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--no-data", action="store_true", help="data.json 은 건드리지 않기")
    args = ap.parse_args()

    data = load_data()
    if args.check:
        have = sum(1 for e in data if thumb_abs(e["slug"]).exists())
        marked = sum(1 for e in data if e.get("timg"))
        size = sum(p.stat().st_size for p in THUMB_DIR.glob("*.webp")) if THUMB_DIR.exists() else 0
        print(f"글 {len(data)}건 / 썸네일 파일 {have}개 / data.json timg {marked}건 / 용량 {size/1024/1024:.1f}MB")
        return 0

    targets = data
    if args.slug:
        targets = [e for e in data if str(e.get("slug")) == args.slug]
    elif not args.all:
        ap.error("--all 또는 --slug 를 지정하세요")

    todo = [e for e in targets if args.force or not thumb_abs(e["slug"]).exists()]
    print(f"대상 {len(todo)}건 (이미 있음 {len(targets)-len(todo)}건)")

    done = 0
    lock_rows = {str(e["slug"]): e for e in data}

    def work(e):
        return str(e["slug"]), build_thumb(e["slug"], e.get("img", ""), force=args.force, quiet=False)

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        for i, (slug, rel) in enumerate(ex.map(work, todo), 1):
            if rel:
                done += 1
                lock_rows[slug]["timg"] = rel
            if i % 50 == 0 or i == len(todo):
                print(f"  진행 {i}/{len(todo)} (성공 {done})")

    if not args.no_data:
        for e in targets:
            if thumb_abs(e["slug"]).exists():
                lock_rows[str(e["slug"])]["timg"] = thumb_rel(e["slug"])
        missing = [e["slug"] for e in data if e.get("timg") and not thumb_abs(e["slug"]).exists()]
        for s in missing:
            lock_rows[str(s)].pop("timg", None)
        save_data(data)
        print("data.json timg 갱신 완료")
    return 0


if __name__ == "__main__":
    sys.exit(main())
