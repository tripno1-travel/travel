#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
상세 페이지 '상세 안내' 문체·형식 정규화 모듈 (인포투데이 트래블)

예나님 확정 규격 (2026-12-06)
  · 상단 '한눈에 보는 핵심 정보' 회색 박스·키워드 알약 없음
  · 도입: `숙소 안내` / `투어 안내` / `여행 정보 안내` — 매력·경험 중심 1~2줄, `~입니다`체
  · `기본 정보`, `특장점`/`코스 안내`/`핵심 포인트`, `이런 분께 추천해요` 전부 `✓` 짧은 한 줄
  · 스펙 중복 없음(도입 ↔ 하위 항목), `~요`체 0, `...`/`…` 잘림 0
  · 가격·금액은 넣지 않는다 — "가격은 월마다 달라지니까"
"""

import re

# ---------------------------------------------------------------------------
# 한글 음절 조작
# ---------------------------------------------------------------------------

JONG_MIEUM = 16
JONG_BIEUP = 17

VOWEL_SIMPLIFY = {6: 20, 2: 20, 3: 20, 7: 20, 9: 8, 10: 8, 14: 13, 15: 13, 16: 13}


def _dec(ch):
    n = ord(ch) - 0xAC00
    if not (0 <= n < 11172):
        return None
    return n // (21 * 28), (n % (21 * 28)) // 28, n % 28


def _comp(cho, jung, jong):
    return chr(0xAC00 + (cho * 21 + jung) * 28 + jong)


def _is_hangul(ch):
    return "\uac00" <= ch <= "\ud7a3"


def _has_jong(ch):
    d = _dec(ch)
    return bool(d and d[2])


def _add_jong(ch, jong):
    d = _dec(ch)
    if not d or d[2]:
        return None
    return _comp(d[0], d[1], jong)


def _strip_jong(ch):
    d = _dec(ch)
    if not d:
        return None
    return _comp(d[0], d[1], 0)


def _revowel(ch, target):
    d = _dec(ch)
    if not d:
        return None
    return _comp(d[0], target, d[2])


SINO_NOUNS = set("""
제공 출발 포함 이용 예약 가능 필요 소요 운영 진행 추천 선택 확인 안내 소개 상담 이동 도착 준비
입장 예정 판매 구매 결제 환불 취소 픽업 샌딩 숙박 조식 체크인 체크아웃 수영 조리 마감 시작 종료
완료 불가 무료 유료 착석 탑승 하차 승차 관람 체험 방문 쇼핑 식사 주차 세탁 청소 교체 관리 설치
운행 정차 연결 환승 통역 휴무 영업 개장 폐장 배송 수령 반납 대여 임대 할인 적립 지급 환전 송금
입금 출금 예치 반환 보관 위탁 수리 점검 공사 철거 이전 개설 폐쇄 확장 축소 조정 변경 연장 단축
추가 삭제 복사 출력 저장 전송 접수 처리 정리 정돈 청결 위생 소독 방역 촬영 금지 허용 제한 금연
흡연 반입 반출 통과 출입 입주 퇴거 이사 보수 도색 교환 수선 문의 신청
""".split())

CONNECT_HEAD = ("또한", "그리고", "그래서", "하지만", "그러나", "다만", "특히", "결국",
                "참고로", "먼저", "다음으로", "그래도", "역시", "아무튼", "요즘은", "지금은",
                "물론", "사실", "아무래도")

NOISE_WORDS = ("blog.naver", "naver.com", "이웃", "공감", "댓글", "구독", "서로이웃",
               "쿠팡", "파트너스", "제휴", "링크", "광고", "포스팅", "블로그",
               "정보는 아래", "아래 링크", "구매하기", "예약하기", "수수료",
               "리뷰어", "체험단", "원고료", "업체로부터", "본문", "클릭")

FIRST_PERSON = re.compile(
    r"(?:^|[\s\"'(\[])(?:저는|저도|제가|저희|저의|제\s|내가|나는|나도|내\s|저처럼|저와|제게|저한테|저같)")

SUBJECTIVE = ("것 같", "듯합", "듯해", "듯싶", "싶습", "싶어", "어떨까", "을까", "ㄹ까",
              "ㅋㅋ", "!!", "대박", "너무너무", "개인적으로", "생각보다", "마찬가지",
              "정도로", "아마도", "행복", "설렘", "추억", "기억에 남", "감동")

VAGUE_ITEMS = ("마찬가지", "생각", "느낌", "기분", "정도", "부분", "수 있", "경우", "때문",
               "거임", "것임", "바임", "때임", "이상임", "이하임")

# 가격·금액 — 절대 노출 금지
PRICE_PAT = re.compile(
    r"\d[\d,]*\s*(?:만\s*)?(?:원|엔|엔화|달러|불|바트|위안|유로|페소|동|링깃|루피|밧)"
    r"|(?:₩|¥|\$|€|฿)\s*\d"
    r"|\d[\d,]*\s*(?:THB|JPY|USD|CNY|EUR|VND|TWD|HKD|PHP|MYR)"
    r"|가격|요금|금액|비용|할인가|최저가|정가|판매가|원대|만원대|가성비")
PRICE_WORDS = ("무료", "할인", "쿠폰")

POLITE_DROP = ("는데요", "인데요", "거든요", "더라고요", "더라구요", "네요", "군요", "나요",
               "까요", "시죠", "게요", "세요", "ㄹ게요", "을게요", "는지요", "을까요", "지요")

TYPE_TITLE = {"숙소": "숙소 안내", "투어·티켓": "투어 안내", "여행 정보": "여행 정보 안내"}


def page_title(entry):
    return TYPE_TITLE.get(entry.get("ty", ""), "여행 안내")


# ---------------------------------------------------------------------------
# 어미 처리
# ---------------------------------------------------------------------------

def _fix_rieul(st):
    """'달라/몰라' 같은 ㄹ 축약 어간을 '다르/모르'로 되돌린다."""
    if len(st) >= 2 and st[-1] in "라러" and _has_jong(st[-2]):
        d = _dec(st[-2])
        if d and d[2] == 8:  # ㄹ
            return st[:-2] + _comp(d[0], d[1], 0) + "르"
    return st


def _formal_from_stem(st):
    if not st or not _is_hangul(st[-1]):
        return None
    st = _fix_rieul(st)
    if st.endswith("하"):
        return st[:-1] + "합니다."
    if _has_jong(st[-1]):
        d = _dec(st[-1])
        if d and d[2] == 8:  # ㄹ 어간은 ㅂ니다 앞에서 탈락
            return st[:-1] + _comp(d[0], d[1], JONG_BIEUP) + "니다."
        return st + "습니다."
    d = _dec(st[-1])
    if not d:
        return None
    return st[:-1] + _comp(d[0], d[1], JONG_BIEUP) + "니다."


def _nom_from_stem(st):
    if not st or not _is_hangul(st[-1]):
        return None
    st = _fix_rieul(st)
    if st.endswith("하"):
        base = st[:-1]
        if not base:
            return None
        if base in SINO_NOUNS or _has_jong(base[-1]) or len(base) >= 2:
            return base
        return None
    if st.endswith("되"):
        return "됨"
    if _has_jong(st[-1]):
        d = _dec(st[-1])
        if d and d[2] == 8:
            return st[:-1] + _comp(d[0], d[1], JONG_MIEUM)
        return st + "음"
    fixed = _add_jong(st[-1], JONG_MIEUM)
    if not fixed:
        return None
    return st[:-1] + fixed


EXCLAIM_TAIL = ("더라구요", "더라고요", "잖아요", "인데요", "거든요", "는데요", "네요",
                "군요", "구요", "잖아", "더라구", "더라고")


def _stem_of_last(w):
    w = w.strip().rstrip(".!?,")
    if not w or not _is_hangul(w[-1]):
        return None
    for suf in EXCLAIM_TAIL:
        if w.endswith(suf):
            st = w[:-len(suf)]
            return (st, False) if len(st) >= 1 and _is_hangul(st[-1]) else (None, False)
    if w.endswith("니다"):
        base = w[:-2]
        if base.endswith("합"):
            return base[:-1] + "하", True
        if base.endswith("입"):
            return base[:-1] + "이", True
        if base.endswith("습"):
            return base[:-1], True
        if _has_jong(base[-1]):
            return base[:-1] + _strip_jong(base[-1]), True
        return None
    if w in ("아니에요", "아니예요", "아녜요"):
        return "아니", False
    if w.endswith("해요"):
        return w[:-2] + "하", False
    if w.endswith("이에요"):
        return w[:-3] + "이", False
    if w.endswith("예요"):
        base = w[:-2]
        if base.endswith("거"):
            base = base[:-1] + "것"
        return base + "이", False
    if w.endswith("되어요") or w.endswith("돼요"):
        return "되", False
    if w.endswith("아요") or w.endswith("어요"):
        return w[:-2], False
    if w.endswith("요"):
        st = w[:-1]
        if len(st) >= 2:
            d = _dec(st[-1])
            if d and d[2] == 0 and d[1] in VOWEL_SIMPLIFY:
                st = st[:-1] + _revowel(st[-1], VOWEL_SIMPLIFY[d[1]])
        return st, False
    if w.endswith("한다"):
        return w[:-2] + "하", False
    if w.endswith("된다"):
        return "되", False
    if w.endswith("이다"):
        return w[:-2] + "이", False
    if w.endswith("다"):
        return w[:-1], False
    return None


def to_formal(sentence):
    s = sentence.strip().rstrip(".!?")
    if not s or not _is_hangul(s[-1]):
        return None
    if any(s.endswith(x) for x in POLITE_DROP):
        return None
    toks = s.split(" ")
    got = _stem_of_last(toks[-1])
    if not got:
        return None
    st, already = got
    if already:
        return s + "."
    r = _formal_from_stem(st)
    if not r:
        return None
    return " ".join(toks[:-1] + [r])


def nominalize_last(w):
    got = _stem_of_last(w)
    if not got:
        return None
    return _nom_from_stem(got[0])


# ---------------------------------------------------------------------------
# 문장 유틸
# ---------------------------------------------------------------------------

def clean_text(s):
    s = (s or "").replace("\xa0", " ")
    s = re.sub(r"https?://\S+", " ", s)
    s = re.sub(r"\S+\.(?:com|net|kr)\b\S*", " ", s)
    s = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def split_sents(text):
    out = []
    text = (text or "").replace("...", "\u2026")
    for chunk in re.split(r"(?<=[.!?])\s+", text):
        chunk = chunk.strip()
        if not chunk:
            continue
        trunc = chunk.endswith("\u2026")
        chunk = chunk.rstrip("\u2026").strip()
        if chunk:
            out.append((chunk, trunc))
    return out


def has_price(s):
    return bool(PRICE_PAT.search(s or ""))


def _bad_sentence(s):
    if any(k in s for k in NOISE_WORDS):
        return True
    if FIRST_PERSON.search(s):
        return True
    if any(k in s for k in SUBJECTIVE):
        return True
    if any(s.endswith(x) for x in POLITE_DROP):
        return True
    if "?" in s[-4:]:
        return True
    if has_price(s):
        return True
    return False


def _grams(s, n=5):
    s = re.sub(r"[^가-힣A-Za-z0-9]", "", s)
    return {s[i:i + n] for i in range(max(0, len(s) - n + 1))}


def _overlaps(a, b, n=5):
    ga, gb = _grams(a, n), _grams(b, n)
    if not ga or not gb:
        return False
    return len(ga & gb) >= 2


SPEC_TOKEN = re.compile(r"\d{1,2}\s*(?:시|분|시간)|체크인|체크아웃|출발|도착|소요|포함|불포함|"
                        r"주소|도보|무료|주차|픽업|확정|예약")


# ---------------------------------------------------------------------------
# 항목 만들기
# ---------------------------------------------------------------------------

CLAUSE_CUT = re.compile(
    r"(?:지만|으면서|면서|었지만|았지만|는데|으니까|니까|어서|아서|해서|길래|더니|"
    r"고\s|며\s|면\s|서\s|거나|든지|,\s)")


def make_bullet(sentence, limit=50):
    s = clean_text(sentence)
    if not s or len(s) < 12:
        return None
    if _bad_sentence(s):
        return None
    s = re.sub(r"^(?:%s)\s+" % "|".join(CONNECT_HEAD), "", s).strip()
    for _ in range(4):
        toks = s.split(" ")
        if len(toks) < 2:
            return None
        nom = nominalize_last(toks[-1])
        if not nom:
            return None
        cand = " ".join(toks[:-1] + [nom]).strip(" ,;:·-—")
        if any(v in cand for v in VAGUE_ITEMS):
            return None
        if has_price(cand):
            return None
        if len(cand) <= limit:
            return cand if len(cand) >= 10 else None
        m = list(CLAUSE_CUT.finditer(cand))
        if not m:
            return None
        cand = cand[m[-1].end():].strip()
        if len(cand) >= 10:
            s = cand
        else:
            return None
    return None


def _sentences_of(lines):
    out = []
    for ln in lines:
        for sent, trunc in split_sents(clean_text(ln)):
            if not trunc:
                out.append(sent)
    return out


def _dedupe(items):
    out, seen = [], set()
    for it in items:
        key = re.sub(r"[^가-힣A-Za-z0-9]", "", it)[:14]
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


# ---------------------------------------------------------------------------
# 도입부 — 매력·경험 중심, 스펙·가격 없음
# ---------------------------------------------------------------------------

ATTRACT = ("인기", "만족", "최고", "추천", "좋은", "괜찮", "압도", "넉넉", "여유", "한눈",
           "인상", "특별", "잊지", "아깝지", "매력", "정취", "분위기", "힐링", "여운")

SPEC_IN_LEAD = re.compile(r"\d{1,2}:\d{2}|\d{1,2}\s*시|소요|체크인|체크아웃|포함|불포함|"
                          r"주소|도보|픽업|즉시확정|확정|예약|무료|주차|가격|금액|원\b")


def _lead_candidates(lines, bullets):
    out = []
    for sent in _sentences_of(lines):
        s = sent.strip()
        if len(s) < 18 or _bad_sentence(s):
            continue
        if SPEC_IN_LEAD.search(s):
            continue
        if any(_overlaps(s, b) for b in bullets):
            continue
        f = to_formal(s)
        if not f or len(f) < 25 or len(f) > 130:
            continue
        score = sum(2 for k in ATTRACT if k in f) - (1 if len(f) > 100 else 0)
        out.append((score, f))
    out.sort(key=lambda x: -x[0])
    return [f for _, f in out]


def _lead_from_lines(lines, bullets, max_len=160, max_sents=2):
    picks = _lead_candidates(lines, bullets)
    out, total = [], 0
    for f in picks:
        if len(out) >= max_sents or (out and total + len(f) > max_len):
            break
        if out and any(_overlaps(f, o, 6) for o in out):
            continue
        out.append(f)
        total += len(f)
    return out


TEMPLATES = {
    "숙소": [
        "{ci} 일정 사이에 하루는 숙소에서 온전히 쉬어가고 싶은 날에 잘 맞는 곳입니다.",
        "이동보다 휴식에 무게를 두고 {ci} 여행을 즐기려는 분께 권하고 싶은 숙소입니다.",
    ],
    "투어·티켓": [
        "{ci}에서 하루를 알차게 쓰고 싶을 때 가장 먼저 떠오르는 코스입니다.",
        "직접 발품 팔지 않아도 {ci}의 대표 장면을 한 번에 담을 수 있는 구성입니다.",
    ],
    "여행 정보": [
        "{ci} 여행을 앞두고 일정과 준비물을 한 번에 정리해 두면 좋은 내용을 모았습니다.",
        "{ci}을 처음 찾는 분이 헷갈리기 쉬운 부분을 미리 짚어 두었습니다.",
    ],
}


def _template_lead(entry):
    ty = entry.get("ty", "")
    place = (entry.get("ci") or entry.get("c") or "여행지").strip()
    pool = TEMPLATES.get(ty) or ["{ci} 여행을 준비하며 미리 확인하면 좋은 내용을 정리했습니다."]
    idx = abs(hash(str(entry.get("slug") or entry.get("t")))) % len(pool)
    return [pool[idx].format(ci=place)]


# ---------------------------------------------------------------------------
# 섹션
# ---------------------------------------------------------------------------

HEAD_MAP = (
    (("기본", "주소", "위치 안내", "개요"), "기본 정보"),
    (("코스", "일정", "동선", "스케줄"), "코스 안내"),
    (("추천", "이런 분", "어울리는"), "이런 분께 추천해요"),
    (("포함", "불포함", "혜택", "옵션"), "기본 정보"),
    (("객실", "시설", "룸", "부대", "특장", "장점", "포인트", "매력", "강점"), "특장점"),
)


def canon_head(head, ty):
    h = re.sub(r"^[\dIVX]+[.)]\s*", "", head or "").strip()
    for keys, name in HEAD_MAP:
        if any(k in h for k in keys):
            return name
    return "특장점"


INFO_KEYS = ("주소", "위치", "체크인", "체크아웃", "운영", "출발", "소요", "도보", "분 거리",
             "주차", "무료", "포함", "불포함", "예약", "확정", "입장", "이용 시간", "휴무",
             "구성", "소요 시간", "차량", "픽업")


def _info_items(lines, limit=56):
    items = []
    for sent in _sentences_of(lines):
        if has_price(sent):
            sent = PRICE_PAT.sub("", sent)
            sent = re.sub(r"\s{2,}", " ", sent).strip(" ,·—-")
            if len(sent) < 6:
                continue
        s = sent.strip(" .")
        if len(s) < 4:
            continue
        if len(s) <= limit:
            items.append(s)
        else:
            b = make_bullet(s, limit)
            if b:
                items.append(b)
    return _dedupe(items)


def _fact_line(sent):
    """사실 문장 → '기본 정보' 한 줄. 가격 제거, 필요하면 명사형."""
    s = clean_text(sent)
    if has_price(s):
        s = PRICE_PAT.sub("", s)
        s = re.sub(r"\s{2,}", " ", s).strip(" ,·—")
    return s.strip(" .")


def _rec_items(lines, limit=44):
    items = []
    for sent in _sentences_of(lines):
        s = PRICE_PAT.sub("", sent)
        s = re.sub(r"(?:에게|께|한테)?\s*(?:추천|권해)\s*(?:드립니다|합니다|드려요|해요|드림)$", "", s)
        s = s.strip(" .")
        if not s:
            continue
        for piece in re.split(r",\s|\s및\s|·|/", s):
            p = piece.strip(" .")
            p = re.sub(r"^(?:%s)\s+" % "|".join(CONNECT_HEAD), "", p)
            p = re.sub(r"(?:에게|께)\s*(?:추천|권해)\s*(?:드립니다|합니다)?$", "", p).strip(" .")
            if len(p) < 6 or len(p) > limit:
                continue
            if p.endswith(("요", "다", "까", "죠", "네", "며", "고", "서", "면", "니")):
                continue
            if not _is_hangul(p[0]):
                continue
            if any(k in p for k in ("추천", "아래", "블로그", "가격")):
                continue
            items.append(p)
    return _dedupe(items)


def _fallback_rec(entry):
    ty = entry.get("ty", "")
    place = (entry.get("ci") or entry.get("c") or "이 지역").strip()
    table = {
        "숙소": [f"{place}에서 묵을 곳을 찾는 분", "가족·연인과 함께 움직이는 여행자"],
        "투어·티켓": [f"{place} 일정에 하루를 더 쓰고 싶은 분", "이동과 예약을 한 번에 정리하려는 분"],
        "여행 정보": [f"{place} 여행을 준비하는 분", "일정과 경비를 미리 확인하려는 분"],
    }
    return table.get(ty) or [f"{place} 여행을 준비하는 분"]


def _fill_points(entry, items, need=3):
    place = (entry.get("ci") or entry.get("c") or "").strip()
    ty = entry.get("ty", "")
    extra = []
    if place and ty:
        extra.append(f"{place} {ty} 일정에 맞춰 확인할 수 있는 항목")
    for k in (entry.get("kw") or [])[:3]:
        k = str(k).strip()
        if k and 2 <= len(k) <= 24 and not has_price(k):
            extra.append(k)
    return _dedupe(items + extra)[:need]


# ---------------------------------------------------------------------------
# 메인
# ---------------------------------------------------------------------------

def normalize_ds(ds, entry):
    """raw ds → 규격화된 ds 텍스트 (render_desc가 HTML로 바꾼다)."""
    ds = (ds or "").strip()
    ty = entry.get("ty", "")

    lead_lines, sections = [], []
    for raw_block in re.split(r"\n\s*\n", ds):
        lines = [ln.strip() for ln in raw_block.split("\n") if ln.strip()]
        if not lines:
            continue
        head = lines[0] if len(lines) > 1 else None
        body = lines[1:] if head else lines
        if head is None:
            lead_lines.extend(body)
        elif re.search(r"^(상품 ?소개|소개|개요)$", head) and not sections:
            lead_lines.extend(body)
        else:
            sections.append((canon_head(head, ty), body))

    grouped = {}
    for head, body in sections:
        grouped.setdefault(head, []).extend(body)

    # 1) 기본 정보 / 특장점·코스 안내 / 추천
    info_lines = grouped.pop("기본 정보", [])
    course_lines = grouped.pop("코스 안내", [])
    point_lines = grouped.pop("특장점", [])
    rec_lines = grouped.pop("이런 분께 추천해요", [])

    # 기본 정보에 들어갈 사실 문장은 본문 어디에 있든 끌어온다
    extra_facts = []
    if len(_info_items(info_lines)) < 3:
        for _, body in sections:
            for ln in body:
                for sent in _sentences_of([ln]):
                    if any(k in sent for k in INFO_KEYS) and len(sent) <= 60:
                        extra_facts.append(sent)
    info = _info_items(info_lines + extra_facts)[:4]

    body_head = "코스 안내" if (ty == "투어·티켓" and course_lines) else (
        "특장점" if ty == "숙소" else ("코스 안내" if course_lines else "핵심 포인트"))
    body_lines = course_lines + point_lines if body_head == "코스 안내" else point_lines
    if body_head == "핵심 포인트":
        body_lines = body_lines + course_lines

    body_items = []
    for sent in _sentences_of(body_lines):
        b = make_bullet(sent)
        if b and not any(_overlaps(b, i, 6) for i in info):
            body_items.append(b)
    body_items = _dedupe(body_items)[:5]

    # 부족하면 다른 섹션에서 보충
    if len(body_items) < 3:
        for head, body in grouped.items():
            for sent in _sentences_of(body):
                b = make_bullet(sent)
                if b and not any(_overlaps(b, i, 6) for i in info + body_items):
                    body_items.append(b)
            if len(body_items) >= 3:
                break
        body_items = _dedupe(body_items)[:5]

    if not body_items:
        body_items = _fill_points(entry, [], 3)

    if len(info) < 3:
        info = _fill_points(entry, info, 3)

    # 2) 추천
    rec = _rec_items(rec_lines)
    if len(rec) < 2:
        pool = []
        for _, body in sections:
            for ln in body:
                if any(k in ln for k in ("추천", "좋을", "어울", "적합", "잘 맞")):
                    pool.append(ln)
        rec = _dedupe(rec + _rec_items(pool))
    if len(rec) < 2:
        rec = _dedupe(rec + _fallback_rec(entry))

    # 3) 도입 — 스펙·가격·항목 중복 금지
    all_bullets = info + body_items + rec
    lead = _lead_from_lines(lead_lines, all_bullets)
    if not lead:
        for _, body in sections:
            lead = _lead_from_lines(body, all_bullets)
            if lead:
                break
    if not lead:
        lead = _template_lead(entry)

    parts = ["상품 소개\n" + " ".join(lead)]
    if info:
        parts.append("기본 정보\n" + "\n".join("✓ " + i for i in info))
    parts.append(body_head + "\n" + "\n".join("✓ " + i for i in body_items))
    parts.append("이런 분께 추천해요\n" + "\n".join("✓ " + i for i in rec[:3]))
    return "\n\n".join(parts)
