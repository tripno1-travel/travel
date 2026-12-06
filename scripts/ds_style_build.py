#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""새 상세 페이지 본문(ds) 생성기 — 원문 블로그 blocks → 확정 규격 텍스트.

원칙
  · 도입: 매력·경험 중심 1~2줄 `~입니다`체, 스펙·가격·항목 중복 금지
  · 기본 정보: 시간·위치·포함 여부 등 사실만 (가격 제외)
  · 특장점/코스 안내/핵심 포인트: 짧은 `~합니다` 한 줄 3~5개
  · 이런 분께 추천해요: 명사구 2~3개
  · `~요`체 0, 말줄임표 0, 가격 0
"""

import re

from ds_style import (  # noqa: F401
    clean_text, split_sents, has_price, to_formal, _is_hangul,
    PRICE_PAT, CONNECT_HEAD, NOISE_WORDS, FIRST_PERSON, SUBJECTIVE, POLITE_DROP,
    page_title, normalize_ds, ds_to_v3, soften_sentence, clean_item,
    section_head, LABEL, LEAD_TEMPLATES, lead_template, LEAD_BAD_START, REVIEW_KEYS, _josa,
    formal_ok,
    split_items,
    _subject_of, S_LEAD, S_INFO, S_MERIT, S_REVIEW,
)

HEAD_NOISE = ("목차", "할인", "쿠폰", "이벤트", "공지", "광고", "제휴", "마무리", "인사",
              "잠깐", "리스트", "정리", "총정리", "주의사항 모음", "구매", "정보는")

FACT_KEYS = ("체크인", "체크아웃", "주소", "출발", "도착", "소요", "운영", "영업", "휴무",
             "입장", "포함", "불포함", "주차", "무료", "예약", "확정", "픽업", "도보",
             "위치", "층", "매일", "부터", "까지", "가능", "제공", "구비", "완비")

ROOM_KEYS = ("객실", "룸", "침대", "침구", "욕실", "샤워", "욕조", "수영장", "조식", "뷔페",
             "정원", "테라스", "발코니", "뷰", "전망", "스파", "사우나", "온천", "주차",
             "레스토랑", "바", "피트니스", "키즈", "방음", "어메니티", "청결", "조용", "넓")

BAD_SENT = ("^^", "!!", "역대급", "소식을 들고", "들고 왔", "꼭 가보", "추천드립니다",
            "최저가", "가성비", "완전", "대박", "미쳤", "레알")

COURSE_KEYS = ("첫 번째", "첫번째", "다음", "이어", "마지막", "코스", "순서", "방문",
               "출발", "도착", "이동", "소요", "일정", "명소", "포토")

REC_KEYS = ("추천", "좋을", "어울", "적합", "잘 맞", "권해")

PEOPLE = ("분", "여행자", "가족", "커플", "아이", "부모님", "사람", "친구", "혼자", "아이와",
          "부부", "신혼", "아이랑", "가족여행", "취향")

PEOPLE_END = ("분", "여행자", "가족", "커플", "사람", "부모님", "친구", "혼자", "부부", "신혼",
              "아이", "취향", "이들", "여행객")

# 잘린/깨진 어미 흔적
BROKEN_TAIL = re.compile(r"(뎀|굼|람|엠|걸|냠|됴|죠|네|까|며|음|임)$")
BROKEN_WORD = re.compile(r"(뎀|굼|엠|걸)$")

GOOD_VERBS = ("갖추", "제공", "운영", "위치", "전망", "가능", "무료", "포함", "제공",
              "완비", "구비", "이용", "즐길", "누릴", "이어", "연결", "있습니다", "됩니다")

META_WORDS = ("정리해 드립니다", "정리해드립니다", "알려드립니다", "소개합니다", "키워드",
              "검색량", "포스팅", "이 글", "본 글", "글에서", "정보를 모았", "찾아봤습니다")

FILLER_HEAD = ("결론부터", "말하자면", "정리하자면", "한마디로", "참고로", "사실 ",
               "개인적으로", "생각해보면", "돌아보면")


# ---------------------------------------------------------------------------
# 문장 수집
# ---------------------------------------------------------------------------

def _sentences(blocks):
    out = []
    head = ""
    for b in blocks:
        text = clean_text(b.get("text", ""))
        if not text:
            continue
        if b.get("type") == "heading":
            head = text
            continue
        if any(k in head for k in HEAD_NOISE):
            continue
        if any(k in text for k in NOISE_WORDS):
            continue
        for sent, trunc in split_sents(text):
            if trunc or len(sent) < 14 or "…" in sent:
                continue
            out.append((head, sent))
    return out


def _usable(s):
    s = s.strip().rstrip(".")
    if not s or not _is_hangul(s[-1]):
        return False
    if FIRST_PERSON.search(s) or any(k in s for k in SUBJECTIVE):
        return False
    if any(s.endswith(x) for x in POLITE_DROP):
        return False
    if s.endswith(("는데", "거든", "더라고", "잖아")):
        return False
    if s.startswith(FILLER_HEAD):
        return False
    if any(k in s for k in META_WORDS) or any(k in s for k in BAD_SENT):
        return False
    if ":" in s or "：" in s:
        return False
    if "?" in s[-3:] or s.startswith("?"):
        return False
    if has_price(s):
        return False
    return True


def _dedupe(items):
    out, seen = [], set()
    for it in items:
        key = re.sub(r"[^가-힣A-Za-z0-9]", "", it)[:12]
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


def _overlap(a, b, n=5):
    def grams(x):
        x = re.sub(r"[^가-힣A-Za-z0-9]", "", x)
        return {x[i:i + n] for i in range(max(0, len(x) - n + 1))}
    ga, gb = grams(a), grams(b)
    return bool(ga and gb and len(ga & gb) >= 2)


CLAUSE_CUT = re.compile(r"(?:지만|으면서|면서|었지만|았지만|는데|으니까|니까|어서|아서|해서|"
                        r"길래|더니|고\s|며\s|면\s|서\s|거나|든지|,\s)")


def to_item(sent, limit=46):
    """문장 → 짧은 '~합니다' 체크 항목."""
    s = clean_text(sent).strip()
    if not _usable(s):
        return None
    if any(k in s for k in ADVICE):
        return None
    m_soft = re.search(r"(\S+?)(답니다|랍니다)$", s)
    if m_soft:
        from ds_style import _soft_to_formal
        f = _soft_to_formal(m_soft.group(0))
        if f:
            s = s[:m_soft.start()] + f.rstrip(".")
        else:
            return None
    s = re.sub(r"^(?:%s)\s+" % "|".join(CONNECT_HEAD), "", s).strip()
    s = re.sub(r"^(?:은|는|이|가|을|를|도|만|과|와)\s+", "", s).strip()
    for _ in range(3):
        f = to_formal(s)
        if f:
            body = f.rstrip(".")
            if len(body) <= limit:
                return body if len(body) >= 14 else None
        # 길면 마지막 절만
        m = list(CLAUSE_CUT.finditer(s))
        if not m:
            return None
        s2 = s[m[-1].end():].strip()
        if len(s2) < 14 or s2 == s:
            return None
        s = re.sub(r"^(?:은|는|이|가|을|를|도|만|과|와)\s+", "", s2).strip()
    return None


# ---------------------------------------------------------------------------
# 사실(fact) 추출 — 정규식 기반이라 오류가 없다
# ---------------------------------------------------------------------------

RE_ADDR_EN = re.compile(r"\d{1,4}[^,]{0,12},\s*[A-Z][A-Za-z .]{2,20},\s*[A-Za-z .]{2,25}")
RE_ADDR_KR = re.compile(r"(?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|"
                        r"전남|경북|경남|제주)[^\s,]{0,6}(?:시|도|군|구)[^\s,]{0,10}(?:로|길)\s*\d+")
RE_RANGE = re.compile(r"(\d{1,2}:\d{2}|\d{1,2}\s*시)\s*[~\-–]\s*(\d{1,2}:\d{2}|\d{1,2}\s*시\s*\d{0,2}분?)")
RE_DUR = re.compile(r"(?:소요(?:\s*시간)?|이동(?:\s*시간)?|걸리는\s*시간)[^0-9]{0,6}"
                    r"(?:약\s*)?(\d{1,2}(?:\.\d)?)\s*시간")
RE_WALK = re.compile(r"도보\s*(\d{1,2})\s*분")
RE_CAR = re.compile(r"(?:차량|차로|자동차|택시)\s*(\d{1,2})\s*분")
RE_INCL = re.compile(r"(점심|조식|저녁|식사|입장료|가이드|차량|픽업|물|음료)[^.,]{0,10}?"
                     r"(불포함|미포함|별도|포함되지 않|포함되지 않|포함|제공)")


def _negated_near(t, m):
    win = t[max(0, m.start() - 25):m.end() + 25]
    return any(k in win for k in ("불포함", "미포함", "별도", "않", "없", "안 "))


def fact_lines(raw_text, entry):
    """문장 묶음에서 변하지 않는 사실만 뽑아 한 줄 항목으로."""
    items = []

    def add(x):
        x = re.sub(r"\s{2,}", " ", x or "").strip(" ,·—-")
        if x and not has_price(x) and not any(_overlap(x, y, 6) for y in items):
            items.append(x)

    t = raw_text
    addr = RE_ADDR_EN.search(t) or RE_ADDR_KR.search(t)
    if addr:
        add("주소 " + addr.group(0).strip())

    m = re.search(r"체크인[^0-9]{0,10}(\d{1,2}:\d{2})", t)
    m2 = re.search(r"체크아웃[^0-9]{0,10}(\d{1,2}:\d{2})", t)
    if m and m2:
        add(f"체크인 {m.group(1)} · 체크아웃 {m2.group(1)}")
    elif m:
        add(f"체크인 {m.group(1)}")
    elif m2:
        add(f"체크아웃 {m2.group(1)}")

    m_range = re.search(r"(조식|운영|영업|입장)[^.]{0,25}?(오전|오후)?\s*\d{1,2}\s*시[^.]{0,8}?"
                        r"(?:부터|~|-|에서)[^.]{0,10}?(?:오전|오후)?\s*\d{1,2}\s*시[^.]{0,6}?(?:까지|반)?", t)
    if m_range:
        add(m_range.group(0))

    r = RE_RANGE.search(t)
    if r and ("조식" in t[max(0, r.start() - 12):r.start()] or "운영" in t[max(0, r.start() - 12):r.start()]):
        add(f"운영 시간 {r.group(1)}~{r.group(2)}")

    dep = re.search(r"(?:도쿄역|신주쿠|서울역|부산역|[가-힣]{2,6}역|[가-힣]{2,8}공항)[^.]{0,14}?"
                    r"(?:오전|오후)?\s*\d{1,2}\s*시[^.]{0,12}출발", t)
    if dep:
        add(dep.group(0))

    d = RE_DUR.search(t)
    if d:
        add(f"소요 시간 약 {d.group(1)}시간")

    w = RE_WALK.search(t)
    if w:
        add(f"도보 {w.group(1)}분 거리")
    c = RE_CAR.search(t)
    if c:
        add(f"차량 {c.group(1)}분 거리")

    inc = RE_INCL.search(t)
    if inc:
        neg = _negated_near(t, inc)
        word = inc.group(2)
        if neg or word in ("불포함", "미포함", "별도", "포함되지 않"):
            add(f"{inc.group(1)} 불포함")
        elif word == "포함":
            add(f"{inc.group(1)} 포함")

    for kw, line in (("무료 주차", "무료 주차 가능"), ("무료주차", "무료 주차 가능"),
                     ("즉시확정", "예약 즉시확정"), ("한국어 가이드", "한국어 가이드 동행"),
                     ("한국어가이드", "한국어 가이드 동행")):
        if kw in t:
            add(line)

    return _dedupe(items)[:4]


# ---------------------------------------------------------------------------
# 섹션
# ---------------------------------------------------------------------------

ADVICE = ("추천합니다", "추천드립니다", "추천해요", "꼭 ", "준비해", "확인하세요",
          "확인해 보세요", "챙기", "권합니다")


def _pick(sents, keys, used, limit=46, want=5):
    items = []
    for head, s in sents:
        if not any(k in s or k in head for k in keys):
            continue
        if any(k in s for k in ADVICE):
            continue
        it = to_item(s, limit)
        if not it:
            continue
        if any(_overlap(it, u) for u in used):
            continue
        if BROKEN_TAIL.search(it):
            continue
        used.append(it)
        items.append(it)
        if len(items) >= want:
            break
    return _dedupe(items)


def _rec_items(sents, limit=44):
    items = []
    for head, s in sents:
        if not (any(k in s for k in REC_KEYS) or "추천" in head):
            continue
        s = re.sub(r"(?:에게|께|한테)?\s*(?:추천|권해)\s*(?:드립니다|합니다|드려요|해요|드림)[.!]?$", "", s)
        s = s.strip(" .")
        if not s or has_price(s):
            continue
        for piece in re.split(r",\s|\s및\s|·|/|거나\s", s):
            p = piece.strip(" .")
            p = re.sub(r"^(?:%s)\s+" % "|".join(CONNECT_HEAD), "", p)
            p = re.sub(r"(?:에게|께)\s*(?:추천|권해)\s*(?:드립니다|합니다)?$", "", p).strip(" .")
            p = re.sub(r"^(?:이런\s*)?분(?:들)?(?:께|에게)?\s*", "", p).strip()
            if len(p) < 6 or len(p) > limit:
                continue
            if p.endswith(("요", "다", "까", "죠", "네", "며", "고", "서", "면", "니")):
                continue
            if not p.endswith(PEOPLE_END):
                continue
            if not _is_hangul(p[0]):
                continue
            if not any(k in p for k in PEOPLE):
                continue
            items.append(p)
    return _dedupe(items)


# ---------------------------------------------------------------------------
# 도입부
# ---------------------------------------------------------------------------

LEAD_BAD = ("오늘은", "소식을", "알려드", "정리했", "확인해", "추천드", "가성비", "최저가",
            "역대급", "공유", "모았", "준비했", "총정리")

LEAD_SKIP = ("체크인", "체크아웃", "주소", "가격", "요금", "출발", "도착", "소요", "포함",
             "불포함", "예약", "픽업", "확정", "무료", "주차", "운영")

LEAD_GOOD = ("인기", "만족", "최고", "추천", "좋", "괜찮", "압도", "넉넉", "여유", "한눈",
             "인상", "특별", "잊지", "아깝지", "매력", "정취", "분위기", "힐링", "여운",
             "넓", "조용", "편하", "감성", "뷰")


def _lead(sents, used, entry):
    cands = []
    intro = [(i, h, x) for i, (h, x) in enumerate(sents) if not h][:8]
    pool = intro + [(i, h, x) for i, (h, x) in enumerate(sents) if h][:10]
    for idx, head, s in pool:
        if not _usable(s):
            continue
        if any(k in s for k in LEAD_SKIP) or any(k in s for k in LEAD_BAD):
            continue
        if any(_overlap(s, u, 6) for u in used):
            continue
        f = to_formal(s)
        if not f or not (22 <= len(f) <= 132):
            continue
        if BROKEN_TAIL.search(f.rstrip(".")):
            continue
        score = sum(2 for k in LEAD_GOOD if k in f)
        if not head:
            score += 3
        if idx <= 3:
            score += 2
        cands.append((score, idx, f))
    cands.sort(key=lambda x: (-x[0], x[1]))

    out, total = [], 0
    for _, _, f in cands:
        if len(out) >= 2 or (out and total + len(f) > 150):
            break
        if out and any(_overlap(f, o, 6) for o in out):
            continue
        out.append(f)
        total += len(f)
    return out or _template_lead(entry)


TEMPLATES = {
    "숙소": "{ci} 일정 사이에 하루는 숙소에서 온전히 쉬어가고 싶은 날에 잘 맞는 곳입니다.",
    "투어·티켓": "{ci}에서 하루를 알차게 쓰고 싶을 때 가장 먼저 떠오르는 코스입니다.",
    "여행 정보": "{ci} 여행을 준비하며 미리 확인하면 도움이 되는 내용을 모았습니다.",
    "축제·명소": "{ci} 여행의 하이라이트로 챙겨볼 만한 관람 포인트를 정리했습니다.",
}


YO_LEFT = re.compile(r"(해요|예요|이에요|있어요|없어요|었어요|았어요|거든요|더라고요|잖아요|"
                     r"는데요|네요|군요|죠|할게요|ㄹ게요|을게요|세요|까요|나요)[.\s]*$")


def _no_yo(text):
    """문장/항목에 '~요'체가 남아 있으면 '~합니다'체로 바꾸고, 실패하면 None."""
    t = (text or "").strip()
    if not YO_LEFT.search(t) and not re.search(r"(해요|예요|이에요|있어요|없어요)", t):
        return t
    f = to_formal(t)
    if f and not re.search(r"(해요|예요|이에요|있어요|없어요|죠)", f):
        return f.rstrip(".")
    return None


def _template_lead(entry):
    ty = entry.get("ty", "")
    place = (entry.get("ci") or entry.get("c") or "여행지").strip()
    t = TEMPLATES.get(ty) or "{ci} 여행을 준비하며 미리 확인하면 좋은 내용을 정리했습니다."
    return [t.format(ci=place)]


def _fallback_rec(entry):
    ty = entry.get("ty", "")
    place = (entry.get("ci") or entry.get("c") or "이 지역").strip()
    table = {
        "숙소": [f"{place}에서 묵을 곳을 찾는 분", "가족·연인과 함께 움직이는 여행자"],
        "투어·티켓": [f"{place} 일정에 하루를 더 쓰고 싶은 분", "이동과 예약을 한 번에 정리하려는 분"],
        "여행 정보": [f"{place} 여행을 준비하는 분", "일정과 경비를 미리 확인하려는 분"],
        "축제·명소": [f"{place} 여행 일정에 넣으려는 분", "현장 분위기를 미리 확인하려는 분"],
    }
    return table.get(ty) or [f"{place} 여행을 준비하는 분"]


# ---------------------------------------------------------------------------
# 조립 — 새 4단 구조 (TRAVEL_STYLE.md)
# ---------------------------------------------------------------------------

PERSON_STRIP = re.compile(
    r"^(?:그래서|그런데|또한|그리고|특히|사실|아무튼|참고로|다만|결국)?\s*"
    r"(?:저는|저도|제가|저희는|저희가|제|나도|내가)\s*")


def _lead3(sents, entry, banned=()):
    """도입 2줄 — '오늘 소개할 ~입니다' + 원문에서 뽑은 배경 한 줄."""
    ty = entry.get("ty", "")
    place = (entry.get("ci") or entry.get("c") or "여행지").strip()
    cands = []
    for head, sent in sents:
        if head:
            continue
        if not _usable(sent):
            continue
        f = soften_sentence(sent)
        if not f:
            continue
        if any(f.startswith(k) for k in LEAD_BAD_START):
            continue
        if any(k in f for k in LEAD_SKIP):
            continue
        if not (20 <= len(f) <= 132) or not formal_ok(f):
            continue
        cands.append(f)
    first = None
    for f in cands:
        sub = _subject_of(f, entry.get("t", ""))
        if sub:
            label = LABEL.get(ty, "여행 정보")
            first = f"오늘 소개할 {label}{_josa(label, '은', '는')} {sub}입니다."
            break
    if not first:
        first = lead_template(entry)
    second = None
    for f in cands:
        if f == first or f.startswith(first[:12]):
            continue
        if any(_overlap(f, g, 6) for g in [first] + list(banned)):
            continue
        second = f
        break
    return [first] + ([second] if second else [])


def _review3(sents, entry, used):
    """실제 이용 후기 요약 2줄 — 원문의 경험 문장을 3인칭 요약문으로."""
    out = []
    for head, sent in sents:
        if not _usable(sent):
            continue
        if not any(k in sent for k in REVIEW_KEYS):
            continue
        s = PERSON_STRIP.sub("", clean_text(sent)).strip()
        f = soften_sentence(s)
        if f and re.search(r"[요죠][.!]?$", f):
            f = to_formal(f)
            if f and re.search(r"[요죠][.!]?$", f):
                f = None
        if not f:
            continue
        if not (20 <= len(f) <= 118) or not formal_ok(f):
            continue
        if any(_overlap(f, u, 6) for u in used + out):
            continue
        out.append(f)
        if len(out) >= 2:
            break
    if len(out) < 2:
        from ds_style import REVIEW_FALLBACK
        place = (entry.get("ci") or entry.get("c") or "현지").strip()
        for fb in REVIEW_FALLBACK.get(entry.get("ty", ""), REVIEW_FALLBACK["여행 정보"]):
            fb = fb.format(place=place)
            if fb not in out:
                out.append(fb)
            if len(out) >= 2:
                break
    return out[:2]


def build_detail_ds(entry, blocks):
    """원문 blocks → 고정 4단 `ds` 텍스트.

    `ds` 는 평문이다(마침표 뒤 줄바꿈 `<br>` 은 렌더 단계에서 붙인다).
    도입부·후기 요약은 문장을 공백으로 이어 두고,
    `update_travel.render_desc()` 가 `ds_style.br_after_period()` 로
    마침표마다 `<br>` 를 넣어 공통 제작 원칙 §13-1 을 만족시킨다.
    여기서 문장 사이에 줄바꿈을 넣으면 `<p>` 가 쪼개지므로 넣지 않는다.
    """
    ty = entry.get("ty", "")
    if not blocks:
        return ds_to_v3(entry.get("ds", ""), entry)

    sents = _sentences(blocks)
    raw_text = " ".join(clean_text(b.get("text", "")) for b in blocks
                        if b.get("type") != "heading")

    if ty == "숙소":
        keys = ROOM_KEYS
    elif ty == "투어·티켓":
        keys = COURSE_KEYS + ROOM_KEYS
    else:
        keys = ROOM_KEYS + COURSE_KEYS + FACT_KEYS

    info = [x for x in fact_lines(raw_text, entry)[:4] if not has_price(x)]
    used = list(info)

    # 사실 항목이 모자라면 '사실 문장'을 항목으로 옮겨 3개까지 채운다
    if len(info) < 3:
        for head, sent in sents:
            if len(info) >= 3:
                break
            if not _usable(sent) or not any(k in sent for k in FACT_KEYS):
                continue
            it = to_item(PERSON_STRIP.sub("", sent), 50)
            if not it or has_price(it):
                continue
            if any(_overlap(it, u, 6) for u in used):
                continue
            info.append(it)
            used.append(it)

    points = _pick(sents, keys, used, want=4)
    if len(points) < 3:
        points += _pick(sents, ("좋", "편하", "넓", "추천", "만족", "인기", "특별", "제공",
                                "가능", "갖추", "무료", "가까"), used, want=4)
    points = _dedupe(points)[:4]

    lead = _lead3(sents, entry)
    review = _review3(sents, entry, used + points + lead)

    parts = [S_LEAD + "\n" + " ".join(lead)]
    if info:
        parts.append(S_INFO + "\n" + "\n".join("✓ " + i for i in info))
    if points:
        parts.append(S_MERIT + "\n" + "\n".join("✓ " + i for i in points))
    parts.append(S_REVIEW + "\n" + " ".join(review))
    return "\n\n".join(parts)
