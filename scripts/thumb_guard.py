"""썸네일 글씨·배너 감지기 (PIL 전용).

목록 카드 대표 이미지로 쓰면 안 되는 '글씨 카드·안내 배너·지도·화면 캡처'를
이미지 픽셀만 보고 걸러 낸다. cv2 없이 Pillow 만 쓴다(GitHub Actions 러너 대응).

점수 구성
  flat  : 8x8 블록 표준편차가 작은 비율 — 단색·파스텔 바탕이 넓은 카드에서 높다
  lines : '가로 글줄'로 보이는 띠의 개수 — 카드·포스터에서 3개 이상
  판정  : flat >= 0.42 이고 lines >= 3 → 카드로 본다 (실사 사진은 두 조건을 같이 넘기 어렵다)
"""
from PIL import Image, ImageFilter
import io


def _gray_small(im, width=240):
    w, h = im.size
    if w != width:
        im = im.resize((width, max(1, round(h * width / w))))
    return im.convert("L")


def features(im):
    g = _gray_small(im)
    w, h = g.size
    px = list(g.getdata())
    # 1) 배경 평탄도
    bs = 8
    flat = 0
    tot = 0
    for y in range(0, h - bs + 1, bs):
        for x in range(0, w - bs + 1, bs):
            vals = [px[(y + j) * w + (x + i)] for j in range(bs) for i in range(bs)]
            m = sum(vals) / 64.0
            var = sum((v - m) ** 2 for v in vals) / 64.0
            tot += 1
            if var < 12:
                flat += 1
    flat_ratio = flat / max(1, tot)

    # 2) 가로 글줄 후보
    rows = []
    for y in range(h):
        row = px[y * w:(y + 1) * w]
        med = sorted(row)[w // 2]
        dark = [i for i, v in enumerate(row) if v < med - 45]
        if len(dark) < w * 0.03:
            rows.append(0)
            continue
        span = (dark[-1] - dark[0]) / w
        rows.append(1 if span > 0.35 else 0)
    lines = 0
    run = 0
    for v in rows + [0]:
        if v:
            run += 1
        else:
            if 4 <= run <= max(8, h // 6):
                lines += 1
            run = 0
    return {"flat": round(flat_ratio, 3), "lines": lines}


def looks_like_card(im, flat_min=0.42, lines_min=3):
    f = features(im)
    return (f["flat"] >= flat_min and f["lines"] >= lines_min), f


def looks_like_card_bytes(raw, **kw):
    try:
        im = Image.open(io.BytesIO(raw))
        im.seek(0)
        im = im.convert("RGB")
    except Exception:  # noqa: BLE001
        return False, {}
    return looks_like_card(im, **kw)


def image_aspect(raw):
    try:
        im = Image.open(io.BytesIO(raw))
        return im.size
    except Exception:  # noqa: BLE001
        return (0, 0)
