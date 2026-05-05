import os
import re
import json
import streamlit as st
import streamlit.components.v1 as components

try:
    from openai import OpenAI
except Exception:
    OpenAI = None


# =========================================================
# 페이지 설정
# =========================================================
st.set_page_config(
    page_title="소리식탁",
    page_icon="🎤",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# =========================================================
# 데이터 (데모)
# =========================================================
MENU_DB = {
    "치킨": {"후라이드": 17000, "양념": 18000, "간장": 18000},
    "피자": {"콤비네이션": 20000, "불고기": 22000, "페퍼로니": 21000},
    "중식": {"짜장면": 7000, "짬뽕": 8000, "탕수육": 15000},
}

BRANDS = {
    "치킨": ["BBQ", "교촌", "BHC"],
    "피자": ["도미노", "피자헛", "파파존스"],
    "중식": ["홍콩반점", "아주반점", "동네중국집"],
}

ALIASES = {
    # 카테고리
    "치킨": ["치킨", "닭", "통닭", "치킨먹", "닭고기"],
    "피자": ["피자", "피짜"],
    "중식": ["중식", "중국", "짜장", "짬뽕", "탕수육", "중국집"],
    # 메뉴
    "후라이드": ["후라이드", "후라이", "프라이드", "푸라이드", "프라이", "순살"],
    "양념": ["양념", "양녕", "빨간", "레드"],
    "간장": ["간장", "깐장"],
    "콤비네이션": ["콤비네이션", "콤비"],
    "불고기": ["불고기"],
    "페퍼로니": ["페퍼로니", "페페로니"],
    "짜장면": ["짜장면", "자장면", "짜장", "자장"],
    "짬뽕": ["짬뽕", "짬봉", "잠뽕"],
    "탕수육": ["탕수육", "탕슉", "탕수"],
    # 브랜드
    "BBQ": ["bbq", "비비큐", "바베큐", "바비큐", "비비규"],
    "교촌": ["교촌", "고촌", "굣촌"],
    "BHC": ["bhc", "비에이치씨", "비에치씨", "비에이치시"],
    "도미노": ["도미노"],
    "피자헛": ["피자헛", "피자헛트"],
    "파파존스": ["파파존스", "파파존"],
    "홍콩반점": ["홍콩반점", "홍콩"],
    "아주반점": ["아주반점", "아주"],
    "동네중국집": ["동네중국집", "동네", "근처중국집", "아무데나중국집"],
}

# =========================================================
# 예/아니오/명령 단어
# - "네"는 인식이 약할 수 있어서 문구는 "맞아요/아니요" 중심으로
# - 실제 파싱은 "네네", "맞아요", "응", "오케이" 등 폭넓게 수용
# =========================================================
YES_WORDS = [
    "맞아", "맞아요", "맞습니다", "정확", "그렇", "그래", "응", "예", "넵", "넹",
    "ㅇㅇ", "오케이", "좋아", "좋아요", "됐다", "되네", "가자", "진행", "해"
]
YES_REPEAT = [
    "네네", "넵넵", "예예", "응응", "그래그래", "맞아요", "맞습니다", "오케이", "좋아요",
    "네네네", "네네네네", "응응응"
]
NO_WORDS = ["아니", "아니요", "아니오", "틀려", "아녀", "아냐", "노", "싫어", "됐어", "필요없", "그만"]
CONFIRM_WORDS = ["주문", "결제", "확정", "진행", "할게", "할래", "해줘", "주문해", "가자"]
CANCEL_WORDS = ["취소", "안할래", "안 할래", "그만", "안해", "중단"]

RESET_WORDS = ["처음", "처음부터", "리셋", "다시시작"]
REPEAT_WORDS = ["다시", "한번더", "한 번 더", "다시말해", "다시 말해"]

ADD_MORE_WORDS = ["추가", "더", "더담아", "더 담아", "또", "하나더", "하나 더", "계속"]
CHECKOUT_WORDS = ["결제", "주문", "마무리", "끝", "이대로", "이걸로", "완료"]


# =========================================================
# 유틸
# =========================================================
def normalize(text: str) -> str:
    if text is None:
        return ""
    t = text.strip().lower()
    t = re.sub(r"\s+", "", t)
    t = re.sub(r"[^\w가-힣]", "", t)
    return t

def format_price(price: int) -> str:
    if price >= 10000:
        man = price // 10000
        rest = price % 10000
        if rest == 0:
            return f"{man}만 원"
        if rest >= 1000:
            chun = rest // 1000
            return f"{man}만 {chun}천 원"
        return f"{man}만 {rest}원"
    if price >= 1000:
        chun = price // 1000
        rest = price % 1000
        if rest == 0:
            return f"{chun}천 원"
        return f"{chun}천 {rest}원"
    return f"{price}원"

def stage_label(step: str) -> str:
    mapping = {
        "ASK_ADDRESS": "주소 받기",
        "CONFIRM_ADDRESS": "주소 확인",
        "ASK_CATEGORY": "음식 종류 고르기",
        "CONFIRM_CATEGORY": "음식 종류 확인",
        "ASK_BRAND": "가게 고르기",
        "CONFIRM_BRAND": "가게 확인",
        "ASK_TYPE": "메뉴 고르기",
        "CONFIRM_TYPE": "메뉴 확인",
        "ASK_QUANTITY": "수량 고르기",
        "CONFIRM_QUANTITY": "수량 확인",
        "ASK_OPTION": "옵션 고르기",
        "CONFIRM_OPTION": "옵션 확인",
        "ITEM_ADDED": "장바구니",
        "FINAL_CONFIRM_CART": "최종 주문 확인",
        "DONE": "완료",
    }
    return mapping.get(step, "진행 중")

def safe_join(items, sep=", "):
    s = ""
    i = 0
    while i < len(items):
        s += items[i]
        if i != len(items) - 1:
            s += sep
        i += 1
    return s


# =========================================================
# 숫자(수량) 파싱 강화: "열두 개", "스물한개" 등 (1~50)
# =========================================================
def parse_korean_number(token: str):
    t = normalize(token)

    # '개/마리/판/인분' 제거
    t = re.sub(r"(개|마리|판|인분)$", "", t)

    # 바로 숫자
    m = re.search(r"\d+", token or "")
    if m:
        try:
            v = int(m.group())
            if 1 <= v <= 50:
                return v
        except Exception:
            return None

    # 단위 매핑
    ones = {
        "한": 1, "하나": 1, "일": 1,
        "두": 2, "둘": 2, "이": 2,
        "세": 3, "셋": 3, "삼": 3,
        "네": 4, "넷": 4, "사": 4,
        "다섯": 5, "오": 5,
        "여섯": 6, "육": 6,
        "일곱": 7, "칠": 7,
        "여덟": 8, "팔": 8,
        "아홉": 9, "구": 9,
    }
    tens = {
        "열": 10, "십": 10,
        "스물": 20, "이십": 20,
        "서른": 30, "삼십": 30,
        "마흔": 40, "사십": 40,
        "쉰": 50, "오십": 50,
    }

    # 정확히 일치
    if t in tens:
        return tens[t]
    if t in ones:
        return ones[t]

    # 결합형: "열두", "스물한", "서른셋" 등
    # 먼저 tens 접두어 찾기
    ten_val = None
    ten_key = None
    k = list(tens.keys())
    i = 0
    while i < len(k):
        key = k[i]
        if t.startswith(key):
            ten_val = tens[key]
            ten_key = key
            break
        i += 1

    if ten_val is not None:
        rest = t[len(ten_key):]
        if rest == "":
            return ten_val
        # rest가 ones에 매칭되는지
        # "한" vs "하나" 등 처리 위해 긴 키부터 검사
        one_keys = list(ones.keys())
        # 길이 내림차순 정렬 대신 수동: 긴 것 먼저
        order = ["하나", "다섯", "여섯", "일곱", "여덟", "아홉", "둘", "셋", "넷", "한", "두", "세", "네", "일", "이", "삼", "사", "오", "육", "칠", "팔", "구"]
        j = 0
        while j < len(order):
            ok = order[j]
            if rest == ok:
                v = ten_val + ones[ok]
                if 1 <= v <= 50:
                    return v
            j += 1

    return None

def parse_quantity(text: str):
    if not text:
        return None

    t = (text or "").strip()

    # 대표 패턴: "...개/마리/판/인분"
    m = re.search(r"([0-9]+)\s*(개|마리|판|인분)", t)
    if m:
        try:
            v = int(m.group(1))
            if 1 <= v <= 50:
                return v
        except Exception:
            pass

    m2 = re.search(r"([가-힣]+)\s*(개|마리|판|인분)", t)
    if m2:
        v = parse_korean_number(m2.group(0))
        if v is not None:
            return v

    # 그냥 숫자만: "13"
    m3 = re.search(r"\d+", t)
    if m3:
        try:
            v = int(m3.group())
            if 1 <= v <= 50:
                return v
        except Exception:
            return None

    # 한글 숫자만: "열두", "셋"
    v2 = parse_korean_number(t)
    if v2 is not None:
        return v2

    return None


# =========================================================
# yes/no / intent 파서
# =========================================================
def parse_global_command(text: str):
    t = normalize(text)
    i = 0
    while i < len(RESET_WORDS):
        if normalize(RESET_WORDS[i]) in t:
            return "reset"
        i += 1
    j = 0
    while j < len(REPEAT_WORDS):
        if normalize(REPEAT_WORDS[j]) in t:
            return "repeat"
        j += 1
    return None

def parse_yes_no(text: str):
    t_raw = (text or "").strip()
    t = normalize(t_raw)

    # 반복형 즉답
    i = 0
    while i < len(YES_REPEAT):
        w = YES_REPEAT[i]
        if normalize(w) == t:
            return "yes"
        i += 1

    # no 우선
    i = 0
    while i < len(NO_WORDS):
        w = NO_WORDS[i]
        if normalize(w) in t:
            return "no"
        i += 1

    # yes
    # (주의) "네"는 "네 개"랑 충돌할 수 있으나,
    # 여기서는 '수량 단계'에서만 quantity parser를 먼저 타게 해서 충돌 낮춤
    # 또한 normalize에서 구두점 제거됨
    i = 0
    while i < len(YES_WORDS):
        w = YES_WORDS[i]
        if normalize(w) in t:
            return "yes"
        i += 1

    # "네" 단독은 아주 짧아서 STT가 씹을 수 있음 (그래도 텍스트 입력에선 잘 됨)
    if t == "네":
        return "yes"

    return None

def parse_confirm_cancel(text: str):
    t = normalize(text)

    i = 0
    while i < len(CANCEL_WORDS):
        w = CANCEL_WORDS[i]
        if normalize(w) in t:
            return "cancel"
        i += 1

    i = 0
    while i < len(CONFIRM_WORDS):
        w = CONFIRM_WORDS[i]
        if normalize(w) in t:
            return "confirm"
        i += 1

    # yes/no도 주문/취소로 해석
    yn = parse_yes_no(text)
    if yn == "yes":
        return "confirm"
    if yn == "no":
        return "cancel"

    return None

def parse_add_or_checkout(text: str):
    t = normalize(text)

    i = 0
    while i < len(ADD_MORE_WORDS):
        if normalize(ADD_MORE_WORDS[i]) in t:
            return "add"
        i += 1

    j = 0
    while j < len(CHECKOUT_WORDS):
        if normalize(CHECKOUT_WORDS[j]) in t:
            return "checkout"
        j += 1

    cc = parse_confirm_cancel(text)
    if cc == "confirm":
        return "checkout"
    if cc == "cancel":
        return "add"

    return None


# =========================================================
# 카테고리/브랜드/메뉴 파서
# =========================================================
def parse_category(text: str):
    t = normalize(text)
    keys = ["치킨", "피자", "중식"]
    i = 0
    while i < len(keys):
        key = keys[i]
        aliases = ALIASES.get(key, [key])
        j = 0
        while j < len(aliases):
            if normalize(aliases[j]) in t:
                return key
            j += 1
        i += 1
    return None

def parse_brand(text: str, category: str):
    t = normalize(text)

    if ("아무" in t) or ("상관" in t) or ("알아서" in t):
        return "random"

    if category is None:
        return None
    if category not in BRANDS:
        return None

    brand_list = BRANDS[category]
    i = 0
    while i < len(brand_list):
        brand = brand_list[i]
        aliases = ALIASES.get(brand, [brand])
        j = 0
        while j < len(aliases):
            if normalize(aliases[j]) in t:
                return brand
            j += 1
        i += 1
    return None

def parse_menu_type(text: str, category: str):
    t = normalize(text)
    if category is None:
        return None
    if category not in MENU_DB:
        return None
    menu_keys = list(MENU_DB[category].keys())
    i = 0
    while i < len(menu_keys):
        menu_type = menu_keys[i]
        aliases = ALIASES.get(menu_type, [menu_type])
        j = 0
        while j < len(aliases):
            if normalize(aliases[j]) in t:
                return menu_type
            j += 1
        i += 1
    return None


# =========================================================
# (선택) OpenAI LLM fallback - 실패 시에만 사용
# - 키는 secrets/env에서만 읽음 (코드에 직접 넣지 않음)
# =========================================================
def get_openai_client():
    if OpenAI is None:
        return None

    key = None
    try:
        if "OPENAI_API_KEY" in st.secrets:
            key = st.secrets.get("OPENAI_API_KEY")
    except Exception:
        key = None

    if not key:
        key = os.getenv("OPENAI_API_KEY")

    if not key:
        return None

    try:
        return OpenAI(api_key=key)
    except Exception:
        return None

def get_openai_model():
    model = None
    try:
        if "OPENAI_MODEL" in st.secrets:
            model = st.secrets.get("OPENAI_MODEL")
    except Exception:
        model = None

    if not model:
        model = os.getenv("OPENAI_MODEL")
    if not model:
        model = "gpt-4o-mini"
    return model

def llm_pick_from_options(user_text: str, kind: str, options: list):
    client = get_openai_client()
    if client is None:
        return None
    if options is None:
        return None

    text = (user_text or "").strip()
    if not text:
        return None

    # 옵션 문자열 만들기 (컴프리헨션 금지)
    opt_lines = ""
    i = 0
    while i < len(options):
        opt_lines += f"- {options[i]}\n"
        i += 1

    system_msg = (
        "You are a strict classifier for a Korean voice ordering app. "
        "Return ONLY JSON. No extra text."
    )
    user_msg = (
        f"User said: {text}\n\n"
        f"Task: choose the best match for kind='{kind}' from the options.\n"
        "If none fits, return null.\n\n"
        f"Options:\n{opt_lines}\n\n"
        'Return JSON exactly like: {"selected": "ONE_OF_OPTIONS_OR_NULL"}'
    )

    model = get_openai_model()

    try:
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_msg},
            ],
            temperature=0,
        )
        content = resp.choices[0].message.content
        data = json.loads(content)
        selected = data.get("selected", None)
        if selected is None:
            return None

        j = 0
        while j < len(options):
            if options[j] == selected:
                return selected
            j += 1
        return None
    except Exception:
        return None


def resolve_category(user_text: str):
    v = parse_category(user_text)
    if v:
        return v
    return llm_pick_from_options(user_text, "category", ["치킨", "피자", "중식"])

def resolve_brand(user_text: str, category: str):
    v = parse_brand(user_text, category)
    if v:
        return v
    if category is None:
        return None
    return llm_pick_from_options(user_text, "brand", BRANDS.get(category, []))

def resolve_type(user_text: str, category: str):
    v = parse_menu_type(user_text, category)
    if v:
        return v
    if category is None:
        return None
    return llm_pick_from_options(user_text, "menu_type", list(MENU_DB.get(category, {}).keys()))

def resolve_yesno(user_text: str):
    v = parse_yes_no(user_text)
    if v:
        return v
    picked = llm_pick_from_options(user_text, "yes_no", ["yes", "no"])
    if picked == "yes":
        return "yes"
    if picked == "no":
        return "no"
    return None

def resolve_confirm_cancel(user_text: str):
    v = parse_confirm_cancel(user_text)
    if v:
        return v
    picked = llm_pick_from_options(user_text, "confirm_cancel", ["confirm", "cancel"])
    if picked == "confirm":
        return "confirm"
    if picked == "cancel":
        return "cancel"
    return None


# =========================================================
# 주소 처리: 나눠 말해도 OK (버퍼 누적)
# - "인천" 같이 짧으면 더 자세히 요청
# =========================================================
def looks_like_complete_address(addr: str) -> bool:
    if not addr:
        return False
    a = addr.strip()
    # 너무 짧으면 미완
    if len(a) < 4:
        return False

    # 한국 주소 단서 (대략)
    has_area = ("구" in a) or ("군" in a) or ("시" in a)
    has_detail = ("동" in a) or ("로" in a) or ("길" in a) or ("번길" in a)
    # "인천 미추홀구"도 가능하게 (detail 없으면 한 번 더 유도)
    if has_area and has_detail:
        return True
    return False

def append_address_buffer(new_text: str):
    if "addr_buffer" not in st.session_state.slots:
        st.session_state.slots["addr_buffer"] = ""

    buf = st.session_state.slots["addr_buffer"]
    nt = (new_text or "").strip()
    if not nt:
        return buf

    # 중복 방지: 같은 말 반복이면 그대로
    if normalize(nt) == normalize(buf):
        return buf

    if buf == "":
        buf = nt
    else:
        buf = buf.strip() + " " + nt.strip()

    st.session_state.slots["addr_buffer"] = buf
    return buf


# =========================================================
# 장바구니 유틸
# =========================================================
def cart_total(cart):
    total = 0
    i = 0
    while i < len(cart):
        item = cart[i]
        try:
            total += int(item.get("item_total", 0))
        except Exception:
            pass
        i += 1
    return total

def cart_summary_text(cart):
    # 음성용 요약 (너무 길면 부담)
    # 예: "BBQ 후라이드 2개, 도미노 불고기 1개"
    parts = ""
    i = 0
    while i < len(cart):
        it = cart[i]
        brand = it.get("brand", "")
        mtype = it.get("type", "")
        qty = it.get("qty", 1)
        seg = f"{brand} {mtype} {qty}개"
        if parts == "":
            parts = seg
        else:
            parts = parts + ", " + seg
        i += 1
    return parts


# =========================================================
# 대화 로직
# =========================================================
def hard_reset_state():
    st.session_state.started = False
    st.session_state.messages = []
    st.session_state.step = "ASK_ADDRESS"
    st.session_state.slots = {}
    st.session_state.cart = []
    st.session_state.pending_tts = None
    st.session_state.component_key = 0
    st.session_state._last_speech = ""
    st.session_state.last_ai = ""
    st.session_state.last_prompt = ""

def say_and_store(text: str):
    st.session_state.pending_tts = text
    st.session_state.last_ai = text

def fallback_no_speech_reply():
    # 마지막 질문을 다시 덧붙여 줘서 사용자가 길을 잃지 않게
    lp = st.session_state.last_prompt if "last_prompt" in st.session_state else ""
    base = (
        "죄송해요. 목소리가 잘 들리지 않아요. "
        "조금 더 천천히 또렷하게 다시 말씀해 주세요. "
        "말씀하기 어려우시면 화면 아래 입력칸에 글자로 적어주셔도 돼요."
    )
    if lp:
        return base + " " + lp
    return base

def get_next_response(user_text: str) -> str:
    # 전역 명령 먼저 처리
    cmd = parse_global_command(user_text)
    if cmd == "reset":
        # 시작부터 다시: 주소부터
        st.session_state.step = "ASK_ADDRESS"
        st.session_state.slots = {}
        st.session_state.cart = []
        st.session_state.last_prompt = ""
        return "처음부터 다시 할게요. 먼저 배달받을 주소를 말씀해 주세요. 예: 인천 미추홀구"

    if cmd == "repeat":
        # 메인 루프에서 마지막 AI 다시 말하도록 처리
        return "__REPEAT__"

    # 음성 인식 실패 키워드
    if user_text == "__NO_SPEECH__":
        return fallback_no_speech_reply()

    slots = st.session_state.slots
    step = st.session_state.step

    # 0) 주소
    if step == "ASK_ADDRESS":
        # 주소 버퍼 누적 (나눠 말하기)
        buf = append_address_buffer(user_text)

        # 완성도 낮으면 더 받기
        if not looks_like_complete_address(buf):
            st.session_state.last_prompt = "주소를 천천히 말씀해 주세요. 예: 인천 미추홀구 용현동"
            return "좋아요. 조금 더 자세히 말씀해 주세요. 예: 용현동 "

        slots["pending_addr"] = buf
        st.session_state.step = "CONFIRM_ADDRESS"
        st.session_state.last_prompt = "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
        return f"{buf}로 배달할까요? 맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."

    if step == "CONFIRM_ADDRESS":
        yn = resolve_yesno(user_text)
        if yn == "yes":
            addr = slots.pop("pending_addr")
            slots["addr"] = addr
            slots["addr_buffer"] = addr
            st.session_state.step = "ASK_CATEGORY"
            st.session_state.last_prompt = "메뉴를 골라주세요."
            return f"{addr}로 배달할게요. 메뉴를 골라주세요."
        if yn == "no":
            slots.pop("pending_addr", None)
            slots["addr_buffer"] = ""
            st.session_state.step = "ASK_ADDRESS"
            st.session_state.last_prompt = "주소를 다시 말씀해 주세요."
            return "알겠습니다. 주소를 다시 말씀해 주세요. 예: 인천 미추홀구"
        st.session_state.last_prompt = "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
        return "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."

    # 1) 카테고리
    if step == "ASK_CATEGORY":
        cat = resolve_category(user_text)
        if cat:
            slots["pending_cat"] = cat
            st.session_state.step = "CONFIRM_CATEGORY"
            st.session_state.last_prompt = "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
            return f"{cat}이라고 들었습니다. 맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
        st.session_state.last_prompt = "메뉴를 골라주세요."
        return "메뉴를 골라주세요."

    if step == "CONFIRM_CATEGORY":
        yn = resolve_yesno(user_text)
        if yn == "yes":
            slots["cat"] = slots.pop("pending_cat")
            st.session_state.step = "ASK_BRAND"
            brand_list = safe_join(BRANDS[slots["cat"]])
            st.session_state.last_prompt = f"{brand_list} 중에서 골라주세요."
            return f"좋아요. {brand_list} 중에서 가게를 골라주세요."
        if yn == "no":
            slots.pop("pending_cat", None)
            st.session_state.step = "ASK_CATEGORY"
            st.session_state.last_prompt = "메뉴를 다시 골라주세요. "
            return "알겠습니다. 메뉴를 다시 골라주세요."
        st.session_state.last_prompt = "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
        return "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."

    # 2) 브랜드
    if step == "ASK_BRAND":
        brand = resolve_brand(user_text, slots.get("cat"))
        if brand:
            if brand == "random":
                # 랜덤은 첫 번째로
                slots["pending_brand"] = BRANDS[slots["cat"]][0]
                st.session_state.step = "CONFIRM_BRAND"
                st.session_state.last_prompt = "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
                return f"그러면 {slots['pending_brand']}로 할게요. 맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."

            slots["pending_brand"] = brand
            st.session_state.step = "CONFIRM_BRAND"
            st.session_state.last_prompt = "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
            return f"{brand} 맞나요? 맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."

        brand_list = safe_join(BRANDS[slots["cat"]])
        st.session_state.last_prompt = f"{brand_list} 중에서 골라주세요."
        return f"죄송해요. {brand_list} 중에서 가게를 골라주세요."

    if step == "CONFIRM_BRAND":
        yn = resolve_yesno(user_text)
        if yn == "yes":
            slots["brand"] = slots.pop("pending_brand")
            st.session_state.step = "ASK_TYPE"
            menu_list = safe_join(list(MENU_DB[slots["cat"]].keys()))
            st.session_state.last_prompt = f"{menu_list} 중에서 골라주세요."
            return f"좋아요. {menu_list} 중에서 메뉴를 골라주세요."
        if yn == "no":
            slots.pop("pending_brand", None)
            st.session_state.step = "ASK_BRAND"
            brand_list = safe_join(BRANDS[slots["cat"]])
            st.session_state.last_prompt = f"{brand_list} 중에서 다시 골라주세요."
            return f"알겠습니다. {brand_list} 중에서 다시 골라주세요."
        st.session_state.last_prompt = "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
        return "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."

    # 3) 메뉴 타입
    if step == "ASK_TYPE":
        mtype = resolve_type(user_text, slots.get("cat"))
        if mtype:
            slots["pending_type"] = mtype
            price = MENU_DB[slots["cat"]][mtype]
            st.session_state.step = "CONFIRM_TYPE"
            st.session_state.last_prompt = "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
            return f"{mtype} 맞나요? 한 개에 {format_price(price)}입니다. 맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
        menu_list = safe_join(list(MENU_DB[slots["cat"]].keys()))
        st.session_state.last_prompt = f"{menu_list} 중에서 골라주세요."
        return f"죄송해요. {menu_list} 중에서 메뉴를 골라주세요."

    if step == "CONFIRM_TYPE":
        yn = resolve_yesno(user_text)
        if yn == "yes":
            slots["type"] = slots.pop("pending_type")
            st.session_state.step = "ASK_QUANTITY"
            st.session_state.last_prompt = "몇 개로 드릴까요? 예: 두 개, 열두 개"
            return "좋아요. 몇 개로 드릴까요? 예: 두 개, 열두 개"
        if yn == "no":
            slots.pop("pending_type", None)
            st.session_state.step = "ASK_TYPE"
            menu_list = safe_join(list(MENU_DB[slots["cat"]].keys()))
            st.session_state.last_prompt = f"{menu_list} 중에서 다시 골라주세요."
            return f"알겠습니다. {menu_list} 중에서 다시 골라주세요."
        st.session_state.last_prompt = "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
        return "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."

    # 4) 수량
    if step == "ASK_QUANTITY":
        qty = parse_quantity(user_text)
        if qty is not None:
            slots["pending_qty"] = qty
            unit_price = MENU_DB[slots["cat"]][slots["type"]]
            total = unit_price * qty
            st.session_state.step = "CONFIRM_QUANTITY"
            st.session_state.last_prompt = "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
            return f"{qty}개 맞나요? 총 {format_price(total)}입니다. 맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
        st.session_state.last_prompt = "몇 개인지 다시 말씀해 주세요. 예: 두 개, 열두 개"
        return "죄송해요. 몇 개인지 다시 말씀해 주세요. 예: 두 개, 열두 개"

    if step == "CONFIRM_QUANTITY":
        yn = resolve_yesno(user_text)
        if yn == "yes":
            slots["qty"] = slots.pop("pending_qty")
            st.session_state.step = "ASK_OPTION"
            st.session_state.last_prompt = "콜라를 추가할까요? 맞아요 또는 아니요로 말씀해 주세요."
            return "콜라를 추가할까요? 맞아요 또는 아니요로 말씀해 주세요."
        if yn == "no":
            slots.pop("pending_qty", None)
            st.session_state.step = "ASK_QUANTITY"
            st.session_state.last_prompt = "몇 개로 드릴까요?"
            return "알겠습니다. 몇 개로 드릴까요?"
        st.session_state.last_prompt = "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
        return "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."

    # 5) 옵션
    if step == "ASK_OPTION":
        yn = resolve_yesno(user_text)
        if yn == "yes":
            slots["opt"] = "콜라 추가"
            st.session_state.step = "CONFIRM_OPTION"
            st.session_state.last_prompt = "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
            return "콜라 추가 맞나요? 맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
        if yn == "no":
            slots["opt"] = "없음"
            st.session_state.step = "ITEM_ADDED"
            # 아이템 확정 → 장바구니에 넣기
            item = build_cart_item(slots)
            st.session_state.cart.append(item)
            clear_item_slots(slots)

            s = cart_summary_text(st.session_state.cart)
            total = cart_total(st.session_state.cart)
            st.session_state.last_prompt = "더 담으실래요? 추가 또는 결제라고 말씀해 주세요."
            return f"장바구니에 담았어요. 현재 {s}. 합계 {format_price(total)}. 더 담으실래요? 추가 또는 결제라고 말씀해 주세요."

        st.session_state.last_prompt = "콜라를 추가할까요? 맞아요 또는 아니요로 말씀해 주세요."
        return "콜라를 추가할까요? 맞아요 또는 아니요로 말씀해 주세요."

    if step == "CONFIRM_OPTION":
        yn = resolve_yesno(user_text)
        if yn == "yes":
            st.session_state.step = "ITEM_ADDED"
            item = build_cart_item(slots)
            st.session_state.cart.append(item)
            clear_item_slots(slots)

            s = cart_summary_text(st.session_state.cart)
            total = cart_total(st.session_state.cart)
            st.session_state.last_prompt = "더 담으실래요? 추가 또는 결제라고 말씀해 주세요."
            return f"좋아요. 장바구니에 담았어요. 현재 {s}. 합계 {format_price(total)}. 더 담으실래요? 추가 또는 결제라고 말씀해 주세요."

        if yn == "no":
            # 옵션 다시
            st.session_state.step = "ASK_OPTION"
            st.session_state.last_prompt = "콜라를 추가할까요? 맞아요 또는 아니요로 말씀해 주세요."
            return "알겠습니다. 콜라를 추가할까요? 맞아요 또는 아니요로 말씀해 주세요."

        st.session_state.last_prompt = "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."
        return "맞으면 맞아요, 아니면 아니요라고 말씀해 주세요."

    # 6) 장바구니 다음 행동
    if step == "ITEM_ADDED":
        act = parse_add_or_checkout(user_text)
        if act == "add":
            st.session_state.step = "ASK_CATEGORY"
            st.session_state.last_prompt = "메뉴를 골라주세요."
            return "좋아요. 메뉴를 골라주세요."

        if act == "checkout":
            st.session_state.step = "FINAL_CONFIRM_CART"
            total = cart_total(st.session_state.cart)
            summary = cart_summary_text(st.session_state.cart)
            addr = st.session_state.slots.get("addr", "")
            st.session_state.last_prompt = "주문하려면 주문, 더 담으려면 추가, 취소하려면 취소라고 말씀해 주세요."
            return (
                f"주문 내용을 확인할게요. {summary}. "
                f"배달 주소는 {addr}. "
                f"총 {format_price(total)}입니다. "
                "주문하려면 주문, 더 담으려면 추가, 취소하려면 취소라고 말씀해 주세요."
            )

        st.session_state.last_prompt = "더 담으실래요? 추가 또는 결제라고 말씀해 주세요."
        return "더 담으실래요? 추가 또는 결제라고 말씀해 주세요."

    # 7) 최종 주문 확인
    if step == "FINAL_CONFIRM_CART":
        t = normalize(user_text)

        if "추가" in t:
            st.session_state.step = "ASK_CATEGORY"
            st.session_state.last_prompt = "메뉴를 골라주세요."
            return "좋아요. 메뉴를 골라주세요."

        cc = resolve_confirm_cancel(user_text)
        if cc == "confirm":
            st.session_state.step = "DONE"
            total = cart_total(st.session_state.cart)
            st.session_state.last_prompt = ""
            return f"주문 완료됐습니다. 총 {format_price(total)}입니다. 이용해 주셔서 감사합니다."

        if cc == "cancel":
            # 취소: 장바구니만 비우고 주소는 유지
            st.session_state.cart = []
            st.session_state.step = "ASK_CATEGORY"
            st.session_state.last_prompt = "메뉴를 골라주세요."
            return "주문을 취소했어요. 메뉴를 다시 골라주세요."

        st.session_state.last_prompt = "주문하려면 주문, 더 담으려면 추가, 취소하려면 취소라고 말씀해 주세요."
        return "주문하려면 주문, 더 담으려면 추가, 취소하려면 취소라고 말씀해 주세요."

    return "죄송해요. 다시 말씀해 주세요."


def build_cart_item(slots: dict):
    cat = slots.get("cat", "")
    brand = slots.get("brand", "")
    mtype = slots.get("type", "")
    qty = slots.get("qty", 1)
    opt = slots.get("opt", "없음")

    unit_price = 0
    try:
        unit_price = int(MENU_DB[cat][mtype])
    except Exception:
        unit_price = 0

    item_total = unit_price * qty
    if opt == "콜라 추가":
        item_total += 2000

    return {
        "cat": cat,
        "brand": brand,
        "type": mtype,
        "qty": qty,
        "opt": opt,
        "unit_price": unit_price,
        "item_total": item_total,
    }

def clear_item_slots(slots: dict):
    # 다음 아이템을 위해 선택 정보만 비우기 (주소는 유지)
    keys = ["pending_cat", "pending_brand", "pending_type", "pending_qty", "cat", "brand", "type", "qty", "opt"]
    i = 0
    while i < len(keys):
        slots.pop(keys[i], None)
        i += 1


# =========================================================
# 상태 초기화
# =========================================================
if "initialized" not in st.session_state:
    st.session_state.initialized = True
    st.session_state.started = False
    st.session_state.messages = []
    st.session_state.step = "ASK_ADDRESS"
    st.session_state.slots = {}
    st.session_state.cart = []
    st.session_state.pending_tts = None
    st.session_state.component_key = 0
    st.session_state._last_speech = ""
    st.session_state.last_ai = ""
    st.session_state.last_prompt = ""


# =========================================================
# 스타일 / UI
# =========================================================
st.markdown(
    """
<style>
.block-container { padding-top: 1.6rem; max-width: 820px; }
h1 { text-align: center; margin-bottom: 0.4rem; }
.subtitle { text-align: center; color: #9aa0a6; margin-bottom: 1.0rem; font-size: 1.05rem; }

.helpbox {
    background: #fff2e5;
    border: 2px solid #ffb36b;
    color: #5a2d0c;
    padding: 14px 16px;
    border-radius: 14px;
    margin: 10px 0 14px 0;
    font-size: 1.02rem;
    line-height: 1.5;
}
.badge {
    display: inline-block;
    background: #111827;
    color: #e5e7eb;
    padding: 8px 12px;
    border-radius: 999px;
    font-size: 0.95rem;
    margin: 6px 0 12px 0;
}

.msg-ai {
    background: linear-gradient(135deg, #667eea, #764ba2);
    color: white;
    padding: 16px 18px;
    border-radius: 18px 18px 18px 6px;
    margin: 10px 0;
    max-width: 90%;
    font-size: 1.12rem;
    line-height: 1.55;
    word-break: keep-all;
}
.msg-user {
    background: #eaffef;
    color: #146c2e;
    padding: 14px 16px;
    border-radius: 18px 18px 6px 18px;
    margin: 10px 0 10px auto;
    max-width: 86%;
    text-align: right;
    font-size: 1.10rem;
    word-break: keep-all;
}

.note {
    text-align: center;
    color: #9aa0a6;
    margin-top: 8px;
    font-size: 0.95rem;
}

.receipt {
    background: #ffffff;
    padding: 18px 18px;
    border: 2px solid #ff6b35;
    border-radius: 14px;
    margin: 14px 0;
    box-shadow: 0 6px 18px rgba(0,0,0,0.10);
}
.receipt h3 { margin: 0 0 10px 0; color: #111827; }
.receipt .row { display: flex; justify-content: space-between; margin: 6px 0; color: #111827; font-size: 1.02rem; }
.receipt .total { margin-top: 10px; font-size: 1.20rem; font-weight: 800; color: #ff6b35; }

.stButton > button {
    font-size: 1.05rem;
    padding: 12px 16px;
    border-radius: 12px;
}
</style>
""",
    unsafe_allow_html=True,
)

st.title("🎤 소리식탁")
st.markdown('<p class="subtitle">음성으로 편하게 주문하세요</p>', unsafe_allow_html=True)

st.markdown(
    """
<div class="helpbox">
<b>도움말</b><br>
1) 말하기가 어려우면 화면 아래 입력칸에 글자로 적어도 돼요.<br>
2) 어디서든 <b>"처음"</b>이라고 말하면 처음부터 다시 시작해요.<br>
3) 어디서든 <b>"다시"</b>라고 말하면 방금 안내를 다시 들을 수 있어요.
</div>
""",
    unsafe_allow_html=True,
)

st.markdown(f'<div class="badge">지금 단계: {stage_label(st.session_state.step)}</div>', unsafe_allow_html=True)


# =========================================================
# TTS+STT 컴포넌트
# - 핵심 변경:
#   1) AI 말 시작 전에 tick(똑딱)
#   2) 주소 단계는 tts_rate 느리게, listen_delay 길게, silence_ms 크게
#   3) 인식 실패 시 __NO_SPEECH__ 전송
# =========================================================
def voice_component(tts_text=None, listen_after=True, nonce=0, silence_ms=2500, tts_rate=0.92, listen_delay_ms=520):
    tts_json = json.dumps(tts_text, ensure_ascii=False) if tts_text else "null"

    html = f"""
<!-- nonce:{nonce} -->
<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }}
.container {{ padding: 12px 12px; }}
#status {{
    padding: 14px 14px;
    border-radius: 14px;
    text-align: center;
    font-size: 1.1rem;
    font-weight: 700;
    margin-bottom: 10px;
}}
.speaking {{ background: linear-gradient(135deg, #ff9a56, #ff6b35); color: white; }}
.listening {{
    background: linear-gradient(135deg, #667eea, #764ba2);
    color: white;
    animation: pulse 1.2s infinite;
}}
.done {{ background: #22c55e; color: white; }}
.waiting {{ background: #111827; color: #e5e7eb; }}
.error {{ background: #fee2e2; color: #991b1b; }}
@keyframes pulse {{
    0%, 100% {{ transform: scale(1); }}
    50% {{ transform: scale(1.015); }}
}}
#result {{
    padding: 12px 12px;
    background: #0b1220;
    color: #e5e7eb;
    border-radius: 12px;
    min-height: 44px;
    font-size: 1.02rem;
    border: 1px solid rgba(255,255,255,0.08);
}}
#result.active {{ border-color: rgba(102,126,234,0.7); }}
#hint {{ text-align: center; color: rgba(229,231,235,0.75); font-size: 0.95rem; margin-top: 8px; }}
</style>
</head>
<body>
<div class="container">
    <div id="status" class="waiting">준비 중...</div>
    <div id="result"></div>
    <div id="hint"></div>
</div>

<script>
(function() {{
    const ttsText = {tts_json};
    const listenAfter = {str(listen_after).lower()};
    const SILENCE_MS = {int(silence_ms)};
    const TTS_RATE = {float(tts_rate)};
    const LISTEN_DELAY_MS = {int(listen_delay_ms)};

    const statusEl = document.getElementById('status');
    const resultEl = document.getElementById('result');
    const hintEl = document.getElementById('hint');

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    let recognition = null;
    let finalText = '';
    let silenceTimer = null;
    let retryCount = 0;
    const MAX_RETRIES = 2;

    // -----------------------------
    // [추가] WebAudio 안정화: AudioContext를 전역으로 유지 + resume
    // -----------------------------
    let audioCtx = null;

    function ensureAudio() {{
        try {{
            if (!audioCtx) {{
                audioCtx = new (window.AudioContext || window.webkitAudioContext)();
            }}
            if (audioCtx.state === 'suspended') {{
                audioCtx.resume().catch(() => {{}});
            }}
        }} catch (e) {{}}
    }}

    // 부모(스트림릿) 문서에서 최초 클릭/터치가 들어오면 WebAudio unlock 시도
    try {{
        const parentDoc = window.parent.document;
        const unlock = () => ensureAudio();
        parentDoc.addEventListener('pointerdown', unlock, {{ once: true, passive: true }});
        parentDoc.addEventListener('touchstart', unlock, {{ once: true, passive: true }});
        parentDoc.addEventListener('mousedown', unlock, {{ once: true, passive: true }});
    }} catch (e) {{}}

    function setStatus(text, type) {{
        statusEl.textContent = text;
        statusEl.className = type;
        resultEl.className = (type === 'listening') ? 'active' : '';
    }}
    // -----------------------------
    // [수정] beep(똑딱): ensureAudio() 후 oscillator로 소리 신호
    //  - app_final_3.py와 동일한 순서/톤:
    //    (1) STT 시작: 880Hz 120ms
    //    (2) TTS 시작 직전: 660Hz 80ms
    //    (3) TTS 종료 직후: 520Hz 80ms
    // -----------------------------
    function beep(freq=660, duration=80) {{
        try {{
            ensureAudio();
            if (!audioCtx) return;

            const osc = audioCtx.createOscillator();
            const gain = audioCtx.createGain();
            osc.type = 'sine';
            osc.frequency.value = freq;

            const now = audioCtx.currentTime;
            gain.gain.setValueAtTime(0.0001, now);
            gain.gain.linearRampToValueAtTime(0.06, now + 0.01);
            gain.gain.linearRampToValueAtTime(0.0001, now + duration / 1000);

            osc.connect(gain);
            gain.connect(audioCtx.destination);

            osc.start(now);
            osc.stop(now + duration / 1000 + 0.02);
        }} catch (e) {{}}
    }}


    function submitToStreamlit(text) {{
        try {{
            const parentDoc = window.parent.document;
            const textInput =
                parentDoc.querySelector('input[data-testid="stTextInput"]') ||
                parentDoc.querySelector('input[type="text"]');

            if (textInput) {{
                const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                setter.call(textInput, text);
                const inputEvent = new Event('input', {{ bubbles: true }});
                textInput.dispatchEvent(inputEvent);

                setTimeout(() => {{
                    const submitBtn =
                        parentDoc.querySelector('button[kind="secondaryFormSubmit"]') ||
                        parentDoc.querySelector('form button[type="submit"]') ||
                        parentDoc.querySelector('button[data-testid="stFormSubmitButton"]');

                    if (submitBtn) submitBtn.click();
                }}, 120);

                return true;
            }}

            const url = new URL(window.parent.location.href);
            url.searchParams.set('speech_result', encodeURIComponent(text));
            url.searchParams.set('_ts', Date.now());
            window.parent.location.href = url.toString();
        }} catch (e) {{
            console.error('Submit error:', e);
        }}
        return true;
    }}

    function startSTT() {{
        if (!SpeechRecognition) {{
            setStatus('이 브라우저는 음성 인식을 지원하지 않아요', 'error');
            hintEl.textContent = '아래 입력칸에 글자로 적어주세요';
            return;
        }}

        recognition = new SpeechRecognition();
        recognition.lang = 'ko-KR';
        recognition.continuous = false;
        recognition.interimResults = true;
        recognition.maxAlternatives = 1;

        recognition.onstart = () => {{
            beep(880, 120);
            setStatus('듣고 있어요. 말씀하세요.', 'listening');
            hintEl.textContent = '말이 끝나면 자동으로 인식돼요';
            finalText = '';
        }};

        recognition.onresult = (event) => {{
            let interim = '';
            for (let i = event.resultIndex; i < event.results.length; i++) {{
                const t = event.results[i][0].transcript;
                if (event.results[i].isFinal) {{
                    finalText += t;
                }} else {{
                    interim += t;
                }}
            }}
            resultEl.innerHTML = finalText + '<span style="opacity:0.6"> ' + interim + '</span>';

            if (silenceTimer) clearTimeout(silenceTimer);
            silenceTimer = setTimeout(() => {{
                if (recognition) recognition.stop();
            }}, SILENCE_MS);
        }};

        recognition.onend = () => {{
            if (silenceTimer) clearTimeout(silenceTimer);

            const result = (finalText || '').trim();

            if (result) {{
                setStatus('인식 완료', 'done');
                resultEl.innerHTML = result;
                hintEl.textContent = '처리 중...';
                setTimeout(() => submitToStreamlit(result), 200);
            }} else {{
                retryCount++;
                if (retryCount <= MAX_RETRIES) {{
                    setStatus('다시 말씀해 주세요', 'waiting');
                    hintEl.textContent = '음성이 잘 안 들렸어요';
                    setTimeout(() => submitToStreamlit('__NO_SPEECH__'), 180);
                }} else {{
                    setStatus('음성이 안 들렸어요', 'error');
                    hintEl.textContent = '아래 입력칸에 글자로 적어주세요';
                    setTimeout(() => submitToStreamlit('__NO_SPEECH__'), 180);
                }}
            }}
        }};

        recognition.onerror = (event) => {{
            console.log('STT error:', event.error);
            if (event.error === 'not-allowed') {{
                setStatus('마이크 권한이 필요해요', 'error');
                hintEl.textContent = '브라우저에서 마이크를 허용해 주세요';
            }} else {{
                setStatus('음성 인식 오류', 'error');
                hintEl.textContent = '아래 입력칸을 이용해 주세요';
            }}
        }};

        try {{
            recognition.start();
        }} catch(e) {{
            setStatus('음성 인식 시작 실패', 'error');
            hintEl.textContent = '아래 입력칸을 이용해 주세요';
        }}
    }}

    function speak(text, callback) {{
        // -----------------------------
        // [핵심] "답변 시작 직전" 틱을 확실히
        // - ensureAudio()로 unlock을 먼저 시도
        // - tick()을 TTS 직전에 1회 호출
        // -----------------------------
        ensureAudio();

        setStatus('안내 중...', 'speaking');
        resultEl.innerHTML = '';
        hintEl.textContent = '';

        try {{
            window.speechSynthesis.cancel();
            const utter = new SpeechSynthesisUtterance(text);
            utter.lang = 'ko-KR';
            utter.rate = TTS_RATE;
            utter.pitch = 1.0;

            utter.onend = () => {{
                setStatus('대기 중', 'waiting');
                setTimeout(() => {{
                    beep(520, 80);
                    if (callback) callback();
                }}, 80);
            }};
            utter.onerror = () => {{
                if (callback) callback();
            }};

            setTimeout(() => window.speechSynthesis.speak(utter), 80);
        }} catch(e) {{
            if (callback) callback();
        }}
    }}

    setTimeout(() => {{
        // 컴포넌트 로드 시점에도 오디오 unlock을 한 번 시도
        ensureAudio();

        if (ttsText) {{
            speak(ttsText, () => {{
                if (listenAfter) {{
                    setTimeout(() => startSTT(), LISTEN_DELAY_MS);
                }}
            }});
        }} else if (listenAfter) {{
            startSTT();
        }}
    }}, 180);
}})();
</script>
</body>
</html>
"""
    components.html(html, height=160, scrolling=False)



# =========================================================
# URL 파라미터 fallback
# =========================================================
if "speech_result" in st.query_params:
    import urllib.parse
    speech = urllib.parse.unquote(st.query_params.get("speech_result", ""))
    if speech and speech != st.session_state._last_speech:
        st.session_state._last_speech = speech

        # user 메시지
        st.session_state.messages.append({"role": "user", "content": speech})

        # 응답
        resp = get_next_response(speech)

        # "다시" 처리
        if resp == "__REPEAT__":
            last_ai = st.session_state.last_ai or ""
            if last_ai:
                st.session_state.pending_tts = last_ai
                st.session_state.component_key += 1
            st.query_params.clear()
            st.rerun()

        st.session_state.messages.append({"role": "assistant", "content": resp})
        say_and_store(resp)
        st.session_state.component_key += 1

        st.query_params.clear()
        st.rerun()


# =========================================================
# 시작 화면
# =========================================================
if not st.session_state.started:
    st.markdown(
        """
<div style="text-align: center; padding: 18px 0;">
  <p style="font-size: 1.1rem; color: #9aa0a6; margin-bottom: 12px;">
    시작하기를 누르면 안내가 나오고, 자동으로 음성 인식이 시작돼요.
  </p>
</div>
""",
        unsafe_allow_html=True,
    )

    if st.button("시작하기", use_container_width=True, type="primary"):
        st.session_state.started = True
        first_msg = "안녕하세요. 소리식탁입니다. 먼저 배달받을 주소를 말씀해 주세요. 예: 인천 미추홀구"
        st.session_state.messages.append({"role": "assistant", "content": first_msg})
        say_and_store(first_msg)
        st.session_state.step = "ASK_ADDRESS"
        st.session_state.component_key += 1
        st.rerun()

    st.stop()


# =========================================================
# 대화 렌더링
# =========================================================
i = 0
while i < len(st.session_state.messages):
    msg = st.session_state.messages[i]
    if msg["role"] == "assistant":
        st.markdown(f'<div class="msg-ai">{msg["content"]}</div>', unsafe_allow_html=True)
    else:
        # __NO_SPEECH__는 사용자 말풍선에 그대로 보이지 않게 처리
        if msg["content"] == "__NO_SPEECH__":
            st.markdown('<div class="msg-user" style="background:#ffe4e6;color:#9f1239;">음성이 안 들렸어요</div>', unsafe_allow_html=True)
        else:
            st.markdown(f'<div class="msg-user">{msg["content"]}</div>', unsafe_allow_html=True)
    i += 1


# =========================================================
# 장바구니(영수증) 표시
# =========================================================
if len(st.session_state.cart) > 0:
    st.markdown('<div class="receipt"><h3>장바구니</h3>', unsafe_allow_html=True)

    c = st.session_state.cart
    idx = 0
    while idx < len(c):
        it = c[idx]
        left = f"{it.get('brand','')} {it.get('type','')} x{it.get('qty',1)}"
        opt = it.get("opt", "없음")
        if opt == "콜라 추가":
            left = left + " +콜라"
        right = f"{int(it.get('item_total',0)):,}원"
        st.markdown(f'<div class="row"><div>{left}</div><div>{right}</div></div>', unsafe_allow_html=True)
        idx += 1

    addr = st.session_state.slots.get("addr", "")
    total = cart_total(st.session_state.cart)
    st.markdown(f'<div class="row" style="opacity:0.85;"><div>주소</div><div>{addr}</div></div>', unsafe_allow_html=True)
    st.markdown(f'<div class="total">합계 {total:,}원</div></div>', unsafe_allow_html=True)


# =========================================================
# 음성 컴포넌트 실행 (단계별 튜닝)
# =========================================================
if st.session_state.pending_tts:
    listen_after = st.session_state.step != "DONE"

    silence_ms = 2500
    tts_rate = 0.92
    listen_delay_ms = 520

    # 주소 단계: 더 천천히 + 더 여유
    if st.session_state.step in ["ASK_ADDRESS", "CONFIRM_ADDRESS"]:
        silence_ms = 6500
        tts_rate = 0.82
        listen_delay_ms = 900

    voice_component(
        tts_text=st.session_state.pending_tts,
        listen_after=listen_after,
        nonce=st.session_state.component_key,
        silence_ms=silence_ms,
        tts_rate=tts_rate,
        listen_delay_ms=listen_delay_ms,
    )
    st.session_state.pending_tts = None


# =========================================================
# 완료 화면
# =========================================================
if st.session_state.step == "DONE":
    st.success("주문이 완료되었습니다!")
    if st.button("새 주문하기", use_container_width=True):
        hard_reset_state()
        st.rerun()
    st.stop()


# =========================================================
# 하단 안내 + 텍스트 입력(백업)
# =========================================================
st.markdown('<div class="note">목소리가 잘 안 들리면, 아래 입력칸에 글자로 적어주세요.</div>', unsafe_allow_html=True)

with st.form("voice_form", clear_on_submit=True):
    user_input = st.text_input(
        "입력",
        placeholder='예: "인천 미추홀구", "치킨", "bbq", "후라이드", "열두 개", "추가", "주문"',
        label_visibility="collapsed",
    )
    submit = st.form_submit_button("전송", use_container_width=True)

if submit and user_input:
    st.session_state.messages.append({"role": "user", "content": user_input})

    resp = get_next_response(user_input)

    if resp == "__REPEAT__":
        last_ai = st.session_state.last_ai or ""
        if last_ai:
            st.session_state.pending_tts = last_ai
            st.session_state.component_key += 1
        st.rerun()

    st.session_state.messages.append({"role": "assistant", "content": resp})
    say_and_store(resp)
    st.session_state.component_key += 1
    st.rerun()
