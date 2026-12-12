#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""글씨·배너·쿠폰 스티커가 들어간 대표 이미지(썸네일)를 글 속 깨끗한 실사 사진으로 바꾼다.

  python3 scripts/fix_text_thumbs.py --slugs 224512398600,224511352179 --dry-run --sheet /workspace/x.jpg
  python3 scripts/fix_text_thumbs.py --slugs-file /workspace/targets.txt
  python3 scripts/fix_text_thumbs.py --show 224512398600 --sheet /workspace/show.jpg   # 후보 전부 보기
"""
import argparse
import io
import json
import os
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import update_travel as U

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None

OCR = None
CFG = Path('/workspace/rapidocr_det.yaml')


def ocr():
    """글자 영역만 찾는 검출기(인식 없음). 없으면 None."""
    global OCR
    if OCR is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            OCR = RapidOCR(config_path=str(CFG)) if CFG.exists() else RapidOCR()
        except Exception:  # noqa: BLE001
            OCR = False
    return OCR or None


def boxes_of(raw):
    """이미지 바이트 → [(면적비, 폭비), ...] 큰 것부터."""
    eng = ocr()
    if not eng or Image is None:
        return None
    try:
        im = Image.open(io.BytesIO(raw)).convert('RGB')
    except Exception:  # noqa: BLE001
        return None
    W, H = im.size
    tmp = io.BytesIO()
    im.save(tmp, format='PNG')
    res, _ = eng(Path('/dev/null')) if False else eng.__call__(tmp.getvalue())
    out = []
    for box in (res or []):
        xs = [q[0] for q in box]
        ys = [q[1] for q in box]
        out.append(((max(xs) - min(xs)) * (max(ys) - min(ys)) / float(W * H),
                    (max(xs) - min(xs)) / float(W)))
    out.sort(reverse=True)
    return out


def brightness(raw):
    if Image is None:
        return 128
    try:
        im = Image.open(io.BytesIO(raw)).convert('L')
        im.thumbnail((80, 80))
        px = list(im.getdata())
        return sum(px) / len(px)
    except Exception:  # noqa: BLE001
        return 128


def is_clean(boxes):
    """글씨가 얹힌 사진인지 판정. None(검출기 없음)이면 True."""
    if boxes is None:
        return True
    if not boxes:
        return True
    if boxes[0][0] > 0.008:
        return False
    wide = [b for b in boxes if b[0] > 0.004 and b[1] > 0.18]
    if len(wide) >= 2:
        return False
    return len([b for b in boxes if b[0] > 0.0025]) <= 2


def photo_like(raw):
    """인포그래픽·카드뉴스(흰 바탕 도형)가 아니라 실사 사진인지."""
    if Image is None:
        return True
    try:
        im = Image.open(io.BytesIO(raw)).convert('RGB')
    except Exception:  # noqa: BLE001
        return False
    small = im.resize((160, 160))
    cols = small.getcolors(160 * 160)
    ncol = len(cols) if cols else 160 * 160
    g = im.convert('L').resize((64, 64))
    px = list(g.getdata())
    white = sum(1 for x in px if x > 240) / float(len(px))
    return ncol >= 7000 and white < 0.35


BAD_NAME = ('vevent', '제목_없는', '제목없는', '파트너스', 'partner', '쿠폰', 'coupon',
            '할인', '배너', 'banner', '이벤트', '카드뉴스', '공지', '로고', 'logo',
            '프로필', '썸네일', '표지', '포스터', '이미지_', '_카드')


def candidates(parsed, ty=''):
    out = []
    for idx, im in enumerate(parsed['images']):
        w, h = im.get('w') or 0, im.get('h') or 0
        if idx == 0 or w < 400 or not h:
            continue
        if (w, h) in U.BANNER_SIZES or w == h >= 900:   # 정사각 대형 = 카드뉴스
            continue
        ar = w / h
        if ar > 2.4 or ar < 0.6:
            continue
        name = urllib.parse.unquote(im['src']).lower()
        if any(b in name for b in BAD_NAME):
            continue
        prev = im.get('prev') or ''
        if any(p in prev for p in U.IMAGE_BLOCK_PATTERNS):
            continue
        score = 0.0
        if w >= 1200:
            score += 4
        elif w >= 800:
            score += 3
        elif w >= 500:
            score += 2
        else:
            score += 1
        if 1.2 <= ar <= 2.0:
            score += 3
        elif 0.8 <= ar < 1.2:
            score += 1.5
        if prev:
            score += 0.5
        if ty == '숙소' and any(k in prev for k in U.STAY_GOOD):
            score += 2
        if ty == '숙소' and any(k in prev for k in U.STAY_BAD):
            score -= 2
        score -= idx * 0.3
        out.append((score, idx, im))
    out.sort(key=lambda t: -t[0])
    return out


def pick(parsed, ty='', max_try=12, quiet=True, current=''):
    """깨끗한 후보 + 다운로드 바이트. (im, raw, note)"""
    cands = candidates(parsed, ty)
    if not cands:
        return None, None, 'no_candidate'
    fallback = None
    for score, idx, im in cands[:max_try]:
        url = U.normalize_img(im['src'])
        if current and url.split('?')[0] == current.split('?')[0]:
            continue
        try:
            raw = U.http_get(url, timeout=40)
        except Exception as exc:  # noqa: BLE001
            if not quiet:
                print(f'    ! 이미지 실패 {idx}: {exc}')
            time.sleep(0.4)
            continue
        b = boxes_of(raw)
        bright = brightness(raw)
        if fallback is None:
            fallback = (im, raw, f'fallback(idx {idx}, boxes {b[:1]})')
        if is_clean(b) and bright > 55 and photo_like(raw):
            return im, raw, f'ok(idx {idx}, boxes {len(b or [])}, lum {bright:.0f})'
        time.sleep(0.15)
    return fallback if fallback else (None, None, 'download_failed')


def build_sheet(rows, path, label_after='AFTER'):
    if Image is None:
        return
    from PIL import ImageDraw, ImageFont
    cols, cw, ch = 4, 320, 400
    rows_n = (len(rows) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * cw, rows_n * ch), (28, 28, 28))
    dr = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 16)
    except Exception:  # noqa: BLE001
        font = ImageFont.load_default()
    for i, row in enumerate(rows):
        slug, b, a = row[0], row[1], row[2]
        x = (i % cols) * cw
        y = (i // cols) * ch
        dr.text((x + 4, y + 3), slug, fill=(255, 235, 120), font=font)
        for j, p in enumerate((b, a)):
            try:
                im = Image.open(p).convert('RGB')
                im.thumbnail((cw // 2 - 8, 250))
                sheet.paste(im, (x + 4 + j * (cw // 2), y + 26))
            except Exception:  # noqa: BLE001
                pass
            dr.text((x + 6 + j * (cw // 2), y + 280), 'BEFORE' if j == 0 else label_after,
                    fill=(230, 150, 150) if j == 0 else (150, 220, 150), font=font)
        if len(row) > 3 and row[3]:
            dr.text((x + 4, y + 300), row[3][:44], fill=(200, 200, 200), font=font)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path, quality=80)


def make_thumb_bytes(raw, width=600, quality=72):
    im = Image.open(io.BytesIO(raw)).convert('RGB')
    im.thumbnail((width, width * 3))
    if im.width < width:
        im = im.resize((width, max(1, int(im.height * width / im.width))))
    out = io.BytesIO()
    im.save(out, format='WEBP', quality=quality)
    return out.getvalue()


def show(slug, out_sheet):
    data = {str(e['slug']): e for e in U.load_data()}
    e = data[slug]
    raw = U.decode(U.http_get(f'https://m.blog.naver.com/{U.BLOG_ID}/{e["n"]}', timeout=40))
    parsed = U.parse_post_html(raw)
    outdir = Path('/workspace/trip_thumbs/show') / slug
    outdir.mkdir(parents=True, exist_ok=True)
    rows = []
    for idx, im in enumerate(parsed['images'][:16]):
        url = U.normalize_img(im['src'])
        try:
            b = U.http_get(url, timeout=40)
        except Exception:  # noqa: BLE001
            continue
        p = outdir / f'{idx:02d}.webp'
        p.write_bytes(make_thumb_bytes(b))
        bx = boxes_of(b)
        rows.append((f'{slug} #{idx} {im.get("w")}x{im.get("h")} clean={is_clean(bx)} {bx[:1]}',
                     str(p), str(p)))
        time.sleep(0.25)
    build_sheet(rows, out_sheet, label_after='SAME')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--slugs', default='')
    ap.add_argument('--slugs-file', default='')
    ap.add_argument('--show', default='')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--sheet', default='')
    ap.add_argument('--outdir', default='/workspace/trip_thumbs')
    ap.add_argument('--picks', default='', help='slug:idx,slug:idx — 지정한 사진으로 강제')
    args = ap.parse_args()

    if args.show:
        show(args.show, args.sheet or f'/workspace/trip_thumbs/show_{args.show}.jpg')
        return 0

    picks = {}
    for part in args.picks.split(','):
        if ':' in part:
            s, i = part.split(':')
            picks[s.strip()] = int(i)

    slugs = [s.strip() for s in args.slugs.split(',') if s.strip()]
    if args.slugs_file:
        slugs += [ln.split('#')[0].strip() for ln in Path(args.slugs_file).read_text().splitlines()
                  if ln.split('#')[0].strip()]

    data = U.load_data()
    by_slug = {str(e['slug']): e for e in data}
    outdir = Path(args.outdir)
    (outdir / 'before').mkdir(parents=True, exist_ok=True)
    (outdir / 'after').mkdir(parents=True, exist_ok=True)

    rows, changed = [], []
    for slug in slugs:
        e = by_slug.get(slug)
        if not e:
            print(f'! 글 없음 {slug}')
            continue
        print(f'- {slug} {e["t"][:45]}')
        try:
            raw = U.decode(U.http_get(f'https://m.blog.naver.com/{U.BLOG_ID}/{e["n"]}', timeout=40))
            parsed = U.parse_post_html(raw)
        except Exception as exc:  # noqa: BLE001
            print(f'  ! 본문 실패: {exc}')
            continue
        if not parsed['images']:
            print('  ! 이미지 없음')
            continue
        if slug in picks:
            idx = picks[slug]
            im = parsed['images'][idx]
            try:
                raw_img = U.http_get(U.normalize_img(im['src']), timeout=40)
            except Exception as exc:  # noqa: BLE001
                print(f'  ! 지정 이미지 실패: {exc}')
                continue
            note = f'picked(idx {idx})'
        else:
            im, raw_img, note = pick(parsed, e.get('ty', ''), current=e.get('img', ''))
        if not im:
            print(f'  ! 대체 후보 없음 ({note})')
            continue
        new_url = U.normalize_img(im['src'])
        if new_url.split('?')[0] == (e.get('img') or '').split('?')[0]:
            print(f'  = 이미 같은 사진 ({note})')
            continue
        bp = outdir / 'before' / f'{slug}.webp'
        apth = outdir / 'after' / f'{slug}.webp'
        if not bp.exists() and Path(f'images/thumbs/{slug}.webp').exists():
            bp.write_bytes(Path(f'images/thumbs/{slug}.webp').read_bytes())
        apth.write_bytes(make_thumb_bytes(raw_img))
        rows.append((slug, str(bp), str(apth), note))
        print(f'  → {note}')
        changed.append({'slug': slug, 'n': e['n'], 'img': new_url, 'note': note,
                        'w': im.get('w'), 'h': im.get('h')})
        if not args.dry_run:
            e['img'] = new_url
            import thumbs as T
            rel = T.build_thumb(slug, new_url, force=True)
            if rel:
                e['timg'] = rel
        time.sleep(0.3)

    if args.sheet and rows:
        build_sheet(rows, args.sheet)
    (outdir / f'changes_{len(rows)}.json').write_text(
        json.dumps(changed, ensure_ascii=False, indent=1), encoding='utf-8')
    if changed and not args.dry_run:
        U.write_data(data)
        print(f'data.json 갱신: {len(changed)}건')
    print(f'완료: {len(changed)}건 (dry-run={args.dry_run})')


if __name__ == '__main__':
    sys.exit(main())
