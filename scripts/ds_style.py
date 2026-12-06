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

POLITE_DROP = ("텐데요", "던데요", "는데요", "인데요", "거든요", "더라고요", "더라구요", "네요", "군요", "나요",
               "까요", "시죠", "게요", "세요", "ㄹ게요", "을게요", "는지요", "을까요", "지요")

TYPE_TITLE = {"숙소": "숙소 안내", "투어·티켓": "투어 안내",
              "여행 정보": "여행 정보 안내", "축제·명소": "여행 정보 안내"}
AIRPORT_HEAD = "공항 픽업·샌딩 안내"
AIRPORT_WORDS = ("픽업", "샌딩", "리무진", "공항택시", "공항 택시", "공항버스", "공항 버스")


def section_head(entry):
    """상세 페이지 h2 — 공항 픽업·샌딩 안내 / 숙소 안내 / 투어 안내 / 여행 정보 안내."""
    sh = (entry.get("sh") or "").strip()
    if sh:
        return sh
    title = entry.get("t") or ""
    if "공항" in title and any(w in title for w in AIRPORT_WORDS):
        return AIRPORT_HEAD
    return TYPE_TITLE.get(entry.get("ty", ""), "여행 정보 안내")


def page_title(entry):
    return section_head(entry)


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

FIX_WORDS = (
    ("여행집니다", "여행지입니다"),
    ("여행집니", "여행지입니"),
    ("여행집다", "여행지다"),
    ("숙소집니다", "숙소입니다"),
    ("상품집니다", "상품입니다"),
)


_IE_IPNIDA = re.compile(r"([\uac00-\ud7a3])이입니다")


def _fix_ie(m):
    """'점이입니다' → '점입니다' (앞 글자에 받침이 있을 때만)."""
    d = _dec(m.group(1))
    if d and d[2]:
        return m.group(1) + "입니다"
    return m.group(0)


def clean_text(s):
    s = (s or "").replace("\xa0", " ")
    for a, b in FIX_WORDS:
        s = s.replace(a, b)
    s = _IE_IPNIDA.sub(_fix_ie, s)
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


# ---------------------------------------------------------------------------
# 마침표 뒤 줄바꿈 — 공통 제작 원칙 §13-1 (2026-12-06 신설)
#   문장이 마침표(`.`)로 끝나면 다음 문장을 같은 줄에 잇지 않고 `<br>`로 내린다.
#   · 소수·날짜(`1.5`, `2026.12.06`)처럼 마침표 뒤에 공백이 없는 경우는 그대로 둔다.
#   · 말줄임표(`...`)는 앞 글자가 마침표라 걸리지 않는다.
#   · 반드시 HTML escape 를 마친 문자열에 적용한다(속성·JSON-LD 에는 쓰지 않는다).
# ---------------------------------------------------------------------------
SENT_PERIOD = re.compile(r"(?<![.\u2026])\.\s+(?=[\uac00-\ud7a3A-Za-z0-9\"\u201c'(\[])")


def br_after_period(html_text):
    """마침표로 끝난 문장 뒤를 `<br>`로 줄바꿈한다(이스케이프된 HTML 조각용)."""
    return SENT_PERIOD.sub(".<br>", html_text or "")


def has_two_sentences_on_one_line(html_text):
    """`<br>` 없이 두 문장이 한 줄에 붙어 있는지 판정한다(검사용)."""
    return bool(SENT_PERIOD.search(html_text or ""))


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
    key = str(entry.get("slug") or entry.get("t") or "")
    idx = sum(ord(c) for c in key) % len(pool)
    return [pool[idx].format(ci=place)]


# ---------------------------------------------------------------------------
# 새 4단 구조 (2026-12-06 확정 · TRAVEL_STYLE.md)
#
#   소개(2줄)  →  기본 정보(3~4)  →  특장점(3~4)  →  실제 이용 후기 요약(2줄)
# ---------------------------------------------------------------------------

S_LEAD = "소개"
S_INFO = "기본 정보"
S_MERIT = "특장점"
S_REVIEW = "실제 이용 후기 요약"
OLD_HEADS = (S_LEAD, "상품 소개", S_INFO, S_MERIT, S_REVIEW, "코스 안내", "핵심 포인트",
             "이런 분께 추천해요")

LABEL = {"숙소": "숙소", "투어·티켓": "투어", "여행 정보": "여행 정보", "축제·명소": "여행지"}

LEAD_TEMPLATES = {
    "숙소": "오늘 소개할 숙소는 {place} 여행에서 하루를 온전히 쉬어가기 좋은 곳입니다.",
    "투어·티켓": "오늘 소개할 투어는 {place}에서 하루를 알차게 보내는 데 맞춰진 일정입니다.",
    "여행 정보": "오늘 소개할 여행 정보는 {place} 여행을 앞두고 미리 확인하면 도움이 되는 내용입니다.",
    "축제·명소": "오늘 소개할 여행지는 {place} 일정에 넣어두면 좋은 곳입니다.",
}

# 지명이 '전체·기타' 처럼 비어 있는 글에 쓰는 지명 없는 도입
LEAD_TEMPLATES_GENERIC = {
    "숙소": "오늘 소개할 숙소는 하루를 온전히 쉬어가기 좋은 곳입니다.",
    "투어·티켓": "오늘 소개할 투어는 하루를 알차게 보내는 데 맞춰진 일정입니다.",
    "여행 정보": "오늘 소개할 여행 정보는 여행을 앞두고 미리 확인하면 도움이 되는 내용입니다.",
    "축제·명소": "오늘 소개할 여행지는 일정에 넣어두면 좋은 곳입니다.",
}

EMPTY_PLACES = ("전체", "기타", "", "해외", "국내")


def lead_template(entry):
    ty = entry.get("ty", "")
    place = (entry.get("ci") or entry.get("c") or "").strip()
    if place in EMPTY_PLACES:
        return LEAD_TEMPLATES_GENERIC.get(ty, LEAD_TEMPLATES_GENERIC["여행 정보"])
    return LEAD_TEMPLATES.get(ty, LEAD_TEMPLATES["여행 정보"]).format(place=place)

REVIEW_FALLBACK = {
    "숙소": ["{place} 숙소를 실제로 묵은 날의 객실 사진과 동선이 정리되어 있습니다.",
            "체크인부터 조식·욕실까지 현장에서 확인한 내용이 함께 담겨 있습니다."],
    "투어·티켓": ["{place} 투어의 코스별 방문 순서와 현장 사진이 함께 정리되어 있습니다.",
               "이동 동선과 머문 시간, 현장에서 든 생각이 순서대로 담겨 있습니다."],
    "여행 정보": ["{place}에서 실제로 다녀온 날의 사진과 메모가 함께 정리되어 있습니다.",
               "현장에서 달라진 점과 미리 알았으면 한 부분까지 짚어 두었습니다."],
    "축제·명소": ["{place} 방문 당시의 분위기와 사람이 몰리는 시간대가 함께 정리되어 있습니다.",
               "현장 사진과 이동 동선이 순서대로 담겨 있습니다."],
}

ADVICE_WORDS = ("추천합니다", "추천드립니다", "권합니다", "확인하세요", "꼭 준비")

REVIEW_KEYS = ("았습니다", "었습니다", "였습니다", "해 보니", "다녀", "방문했", "이용했", "먹어",
               "느꼈", "좋았", "편했", "만족", "인상", "아쉬", "즐겼", "걸었", "봤습니다", "챙겨")

GENERIC_SUBJECT = ("상품", "호텔", "숙소", "여행", "투어", "이곳", "여기", "곳", "날", "때", "것", "분",
                   "사람", "경우", "일정", "코스", "가격", "요금", "시간", "정도", "부분", "방법",
                   "정보", "준비", "이번", "요즘", "사실", "저희", "제가", "저는", "매장", "음식",
                   "메뉴", "여객선", "배편", "입장권", "예약", "거리", "위치", "전망")

BAD_FIRST = ("된답니다", "답니다", "랍니다", "되기", "있기", "없기", "하기", "보내기", "먹기", "가기", "오기", "받기", "만들",
             "들어가", "알아보", "모르", "걸리", "맞춰", "맞는", "나서", "이어", "때문에",
             "그래서", "또한", "그리고", "하지만", "그런데", "다만", "특히", "이 ", "그 ",
             "저 ", "이곳")

BAD_ITEMS = ("현장에서 확인할 수 있는 상세 정보", "아래 후기", "기타 여행",
             "일정에 맞춰 확인할 수 있는 항목", "정도로 충분",
             "일정과 경비를 미리 확인", "추천드립니다", "ㅎㅎ", "ㅋㅋ", "바랩니다", "별밉니다",
             "모았습니다", "정리했습니다", "알려드립니다", "소개합니다", "도움이 되는 내용")

BAD_PAT = (
    re.compile(r"(?<!수하)물 포함"),      # '수하물 포함' 은 정상
    re.compile(r"<PRIVATE_PERSON>|PRIVATE_PERSON"),
    re.compile(r"(뎁니다|댑니다|뎁니|댑니)"),
    re.compile(r"[<>{}]"),
)

VALID_NIDA = ("습니다", "입니다", "됩니다", "합니다", "줍니다", "갑니다", "봅니다", "옵니다",
              "십니다", "십니까", "받습니다", "있습니다", "없습니다", "드립니다", "갖습니다",
              "줍니까", "됩니까", "갑니까", "봅니까")

LEAD_BAD_START = ("하지만", "그러나", "그런데", "다만", "그래서", "또한", "그리고", "또 ",
                  "결국", "아무튼", "참고로", "물론")

REC_TAIL = ("분", "여행자", "커플", "가족", "사람", "친구", "부부", "신혼", "여행객")
REC_KEYS = ("준비하는", "찾는", "싶은", "원하는", "여행을", "일정에", "일정과", "추천")

FACT_HINTS = (
    ("분 거리", 2), ("도보", 2), ("소요", 2), ("구간", 2), ("출발", 2), ("도착", 2),
    ("체크인", 3), ("체크아웃", 3), ("운영", 2), ("영업", 2), ("예약", 1), ("포함", 1),
    ("주차", 1), ("무료", 1), ("거리", 1), ("시간", 2), ("호선", 2), ("층", 1),
    ("위치", 1), ("매일", 1), ("오전", 1), ("오후", 1), ("부터", 1), ("까지", 1),
    ("가능", 1), ("제공", 1), ("갖추", 1), ("구비", 1), ("완비", 1), ("실", 1),
    ("정원", 1), ("수용", 1), ("역", 1), ("공항", 1), ("버스", 1), ("기차", 1),
)

JONG_NIEUN = 4


def _josa(word, with_jong, without):
    """받침 유무에 따라 조사를 고른다. (은/는, 이/가, 을/를)"""
    if not word:
        return with_jong
    ch = word[-1]
    if not _is_hangul(ch):
        return without
    d = _dec(ch)
    if not d:
        return without
    return with_jong if d[2] else without


def _soft_to_formal(word):
    """'~답니다/랍니다' → '~습니다/입니다'."""
    if word.endswith("답니다"):
        base = word[:-3]
        if not base or not _is_hangul(base[-1]):
            return None
        d = _dec(base[-1])
        if d and d[2] == JONG_NIEUN:          # '한' → '하'
            base = base[:-1] + _comp(d[0], d[1], 0)
        return _formal_from_stem(base)
    if word.endswith("랍니다"):
        base = word[:-3]
        if not base or not _is_hangul(base[-1]):
            return None
        if base in ("있", "없"):
            return base + "습니다."
        if base.endswith("이") and len(base) >= 2:
            d0 = _dec(base[-2])
            if d0 and d0[2]:                  # '방법이랍니다' → '방법입니다'
                return base[:-1] + "입니다."
        if base.endswith("하"):
            return base[:-1] + "합니다."
        d = _dec(base[-1])
        if d and d[2] == 0:                   # 받침 없으면 서술격 '~입니다'
            return base + "입니다."
        return _formal_from_stem(base)
    return None


def soften_sentence(text):
    """문장 하나를 소개 기사체로 정리한다. 실패하면 None."""
    s = clean_text(text)
    if not s:
        return None
    s = s.replace("…", "").replace("...", "")
    s = re.sub(r"\s{2,}", " ", s).strip()
    if any(k in s for k in BAD_ITEMS) or any(p.search(s) for p in BAD_PAT):
        return None
    if FIRST_PERSON.search(s):
        s = re.sub(r"^(?:(?:그래서|그런데|또한|그리고|특히|사실|아무튼|참고로|다만)\s+)?"
                   r"(?:저는|저도|제가|저희는|저희가|저희|제)\s+", "", s).strip()
        if FIRST_PERSON.search(s):
            return None
    if has_price(s):
        s2 = PRICE_PAT.sub("", s)
        s2 = re.sub(r"\s{2,}", " ", s2).strip(" ,·—")
        if len(s2) < 10:
            return None
        s = s2
    toks = s.rstrip(" .").split(" ")
    last = toks[-1].rstrip(".")
    if last.endswith("답니다") or last.endswith("랍니다"):
        f = _soft_to_formal(last)
        if f:
            s = " ".join(toks[:-1] + [f])
        else:
            return None
    if re.search(r"(답니다|랍니다)[.!]?$", s):
        return None
    if any(s.rstrip(" .").endswith(x) for x in POLITE_DROP) or s.rstrip(" .").endswith("죠"):
        return None
    if re.search(r"[요죠][.!]?$", s):
        f = to_formal(s)
        if not f:
            return None
        s = f
    if re.search(r"[요죠][.!]?$", s):
        return None
    if not s.endswith((".", "!", "?")):
        s = s + "."
    return s


def strip_connective(s):
    """문장 앞 접속사·군더더기를 떼어낸다."""
    for _ in range(3):
        t = re.sub(r"^(?:%s)[,\s]+" % "|".join(CONNECT_HEAD), "", s).strip()
        t = re.sub(r"^(?:그런데|그러나|하지만|또한|그래서|다만|특히|사실|참고로|아무튼|결국)\s+",
                   "", t).strip()
        if t == s:
            break
        s = t
    return s


FORMAL_TAIL = ("습니다", "입니다", "됩니다", "합니다", "드립니다", "십니다", "옵니다", "줍니다",
               "갑니다", "봅니다", "받습니다", "갖습니다")


def formal_ok(sentence):
    """'~습니다/입니다' 로 끝나는 문장만 도입·후기로 쓴다 (문장 파편 배제)."""
    s = (sentence or "").strip().rstrip(".!?")
    if not s:
        return False
    last = s.split(" ")[-1]
    return any(last.endswith(t) for t in FORMAL_TAIL)


def clean_item(text, limit=52):
    """✓ 항목 하나를 정리한다. 조건에 어긋나면 None."""
    s = (text or "").lstrip("✓").strip()
    s = clean_text(s)
    s = re.sub(r"^\d+[.)]\s*", "", s)
    if not s or len(s) < 6:
        return None
    if any(k in s for k in BAD_ITEMS):
        return None
    s = strip_connective(s)
    first = s.split(" ")[0]
    if any(first.startswith(k) for k in BAD_FIRST):
        return None
    if len(first) == 1 and _is_hangul(first):
        return None
    if len(first) <= 6 and first.endswith(("니", "면", "서", "며", "는데", "지만")):
        return None
    if any(p.search(s) for p in BAD_PAT):
        return None
    # '~답니다/랍니다' → '~습니다/입니다' 먼저 정리
    toks0 = s.rstrip(" .").split(" ")
    if toks0 and (toks0[-1].endswith("답니다") or toks0[-1].endswith("랍니다")):
        f0 = _soft_to_formal(toks0[-1].rstrip(" .,)"))
        if not f0:
            return None
        toks0[-1] = f0.rstrip(".")
        s = " ".join(toks0)

    if any(s.endswith(x) for x in POLITE_DROP) or s.endswith("죠"):
        return None
    if re.search(r"(해요|예요|이에요|있어요|없어요|거든요|더라고요)[.!]?$", s):
        return None
    if s.endswith(REC_TAIL) and any(k in s for k in REC_KEYS):
        return None
    if FIRST_PERSON.search(s):
        s = re.sub(r"^(?:(?:그래서|그런데|또한|그리고|특히|사실|아무튼|참고로|다만)\s+)?"
                   r"(?:저는|저도|제가|저희는|저희가|저희|제)\s+", "", s).strip()
        s = re.sub(r"\s?저는\s?", " ", s)
        s = re.sub(r"\s{2,}", " ", s).strip()
        if FIRST_PERSON.search(s) or len(s) < 10:
            return None
    if has_price(s):
        s = PRICE_PAT.sub("", s)
        s = re.sub(r"\s{2,}", " ", s).strip(" ,·—")
        if len(s) < 10:
            return None
    s = s.rstrip(" .")
    toks = s.split(" ")
    if toks and (toks[-1].endswith("답니다") or toks[-1].endswith("랍니다")):
        f = _soft_to_formal(toks[-1])
        if not f:
            return None
        toks[-1] = f.rstrip(".")
        s = " ".join(toks)
    if len(s) > limit:
        b = make_bullet(s + ".")
        if not b:
            return None
        s = b
    if len(s) < 6 or len(s) > limit + 14:
        return None
    return s


def _split_blocks(ds):
    """ds 텍스트 → (도입 줄들, [(머리글, 본문 줄들)])"""
    lead, sections = [], []
    for raw in re.split(r"\n\s*\n", ds or ""):
        lines = [ln.strip() for ln in raw.split("\n") if ln.strip()]
        if not lines:
            continue
        head = lines[0] if len(lines) > 1 else None
        body = lines[1:] if head else lines
        if head is None:
            lead.extend(body)
        elif head in (S_LEAD, "상품 소개", "소개", "개요"):
            lead.extend(body)
        else:
            sections.append((head, body))
    return lead, sections


SUBJ_BAD_TAIL = ("에서", "으로", "로", "때", "때는", "경우", "면", "며", "고", "서", "지")
SUBJ_BAD_WORD = ("하", "했", "봤", "볼", "고를", "계획", "준비", "확인", "생각", "경우", "때")


def _subject_of(sentence, title=""):
    """도입 첫 문장에서 '~은/는' 주어를 뽑는다. 제목에 있는 이름만 인정한다."""
    s = (sentence or "").strip()
    m = re.match(r"^([가-힣A-Za-z0-9·\s]{2,24}?)(?:은|는)\s", s)
    if not m:
        return None
    sub = m.group(1).strip()
    if len(sub) < 3 or len(sub) > 22 or any(g == sub for g in GENERIC_SUBJECT):
        return None
    if has_price(sub):
        return None
    if sub[-1] in "하되있없어아여져오주라":
        return None
    if re.search(r"(하는|되는|있는|없는|한|된|인|할|될|같은|위한)$", sub.split(" ")[-1]):
        return None
    if any(v in sub for v in ("이동하", "선택하", "준비하", "확인하", "찾아", "다녀",
                             "비교한", "이번에", "상품", "봤", "했", "고를", "계획")):
        return None
    if sub.endswith(SUBJ_BAD_TAIL):
        return None
    # 제목에 등장하는 고유명사만 주어로 인정 (문장 파편 방지)
    if title:
        flat_t = re.sub(r"[\s·,|｜()\[\]'\"]", "", title)
        flat_s = re.sub(r"[\s·,|｜()\[\]'\"]", "", sub)
        if flat_s not in flat_t:
            return None
    if re.fullmatch(r"\d+\s*(?:월|년|일|시|주)", sub):
        return None
    if len(re.findall(r"[가-힣]", sub)) < 2:
        return None
    return sub


def _lead3(lead_lines, entry, banned=()):
    """도입 2줄 — '오늘 소개할 ~입니다' + 원문에서 뽑은 배경 한 줄."""
    ty = entry.get("ty", "")
    place = (entry.get("ci") or entry.get("c") or "여행지").strip()
    sents = [x for x in (soften_sentence(s) for s in _sentences_of(lead_lines)) if x]

    first = None
    for s in sents:
        sub = _subject_of(s, entry.get("t", ""))
        if sub:
            first = f"오늘 소개할 {LABEL.get(ty, '여행 정보')}{_josa(LABEL.get(ty, '여행 정보'), '은', '는')} {sub}입니다."
            break

    second = None
    for s in sents:
        if any(s.startswith(k) for k in LEAD_BAD_START):
            continue
        if first and s.startswith(first[:12]):
            continue
        if any(_overlaps(s, b, 6) for b in banned):
            continue
        if 18 <= len(s) <= 150 and formal_ok(s):
            second = s
            break

    if not first:
        first = lead_template(entry)
    if not second:
        second = sents[0] if sents else None
    if second and second == first:
        second = None
    out = [first] + ([second] if second else [])
    return out


def _fact_score(item):
    score = 2 if re.search(r"\d", item) else 0
    for key, w in FACT_HINTS:
        if key in item:
            score += w
    if re.search(r"(좋|편하|만족|인상|넓|조용|깔끔|친절|훌륭|아늑|여유)", item):
        score -= 2
    return score


def split_items(items):
    """항목들을 '기본 정보'(사실) / '특장점'(매력) 으로 나눈다."""
    scored = [(i, it, _fact_score(it)) for i, it in enumerate(items)]
    chosen = [i for i, it, sc in sorted(scored, key=lambda x: (-x[2], x[0])) if sc >= 3][:4]
    facts = [items[i] for i in sorted(chosen)]
    rest = [it for it in items if it not in facts]
    if len(facts) < 3:
        for it in list(rest):
            if len(facts) >= 3:
                break
            if _fact_score(it) >= 1:
                facts.append(it)
                rest.remove(it)
        facts = [it for it in items if it in facts]
    if len(facts) < 3:
        for it in list(rest):
            if len(facts) >= 3:
                break
            facts.append(it)
            rest.remove(it)
    facts = _dedupe(facts)[:4]
    points = _dedupe([it for it in rest if it not in facts])[:4]
    # 특장점이 비면 기본 정보에서 되돌려 채운다 (기본 정보는 최소 1줄 유지)
    while len(points) < 2 and len(facts) > 2:
        points.insert(0, facts.pop())
    if not points and len(facts) == 2:
        scored2 = sorted(range(len(facts)), key=lambda i: _fact_score(facts[i]))
        points.append(facts.pop(scored2[0]))
    return facts, points


def _review3(pool, entry, used=()):
    """실제 이용 후기 요약 2줄 — 경험 문장 우선, 없으면 사실 기반 안내."""
    ty = entry.get("ty", "")
    picked = []
    for s in pool:
        if any(k in s for k in ADVICE_WORDS):
            continue
        if any(k in s for k in REVIEW_KEYS) and len(s) >= 14 and formal_ok(s):
            if any(_overlaps(s, u, 6) for u in picked + list(used)):
                continue
            picked.append(s)
        if len(picked) >= 2:
            break
    if len(picked) < 2:
        for s in pool:
            if s in picked:
                continue
            if any(_overlaps(s, u, 6) for u in picked + list(used)):
                continue
            if 16 <= len(s) <= 120 and formal_ok(s):
                picked.append(s)
            if len(picked) >= 2:
                break
    if len(picked) < 2:
        place = (entry.get("ci") or entry.get("c") or "현지").strip()
        for fb in REVIEW_FALLBACK.get(ty, REVIEW_FALLBACK["여행 정보"]):
            fb = fb.format(place=place)
            if fb not in picked:
                picked.append(fb)
            if len(picked) >= 2:
                break
    return picked[:2]


def ds_to_v3(ds, entry):
    """기존 ds(구 4단) → 새 4단. 이미 새 구조면 그대로 돌려준다(멱등)."""
    ds = (ds or "").strip()
    # 이미 새 4단이면 그대로 (멱등)
    if S_REVIEW in ds:
        return ds

    lead_lines, sections = _split_blocks(ds)
    items, rec_lines = [], []
    for head, body in sections:
        if head == "이런 분께 추천해요":
            rec_lines.extend(body)
            continue
        for ln in body:
            ln = ln.strip()
            if ln.startswith("✓"):
                items.append(ln)
            elif ln:
                items.append("✓ " + ln)
    items = _dedupe([x for x in (clean_item(i) for i in items) if x])
    if len(items) < 6:
        for ln in lead_lines:
            for sent in _sentences_of([ln]):
                c = clean_item(sent)
                if c and c not in items and len(items) < 8:
                    items.append(c)

    if len(items) < 5:
        for ln in lead_lines:
            for sent in _sentences_of([ln]):
                c = clean_item(sent)
                if c and c not in items:
                    items.append(c)

    facts, points = split_items(items)
    lead = _lead3(lead_lines, entry, banned=facts + points)
    pool = [i if i.endswith(".") else i + "." for i in items] + \
           [s for s in (soften_sentence(x) for x in _sentences_of(lead_lines)) if s]
    review = _review3(pool, entry, used=facts + points + lead)

    parts = [S_LEAD + "\n" + " ".join(lead)]
    if facts:
        parts.append(S_INFO + "\n" + "\n".join("✓ " + i for i in facts))
    if points:
        parts.append(S_MERIT + "\n" + "\n".join("✓ " + i for i in points))
    parts.append(S_REVIEW + "\n" + " ".join(review))
    return "\n\n".join(parts)


def normalize_ds(ds, entry):
    """이전 이름 유지용 별칭."""
    return ds_to_v3(ds, entry)
