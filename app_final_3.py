import os
import re
import json
import streamlit as st
import streamlit.components.v1 as components

try:
    from openai import OpenAI
except Exception:
    OpenAI = None


# =========================
# 페이지 설정
# =========================
st.set_page_config(
    page_title="소리식탁",
    page_icon="🎤",
    layout="centered",
    initial_sidebar_state="collapsed"
)

# =========================
# 메뉴 데이터 (데모)
# =========================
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

# =========================
# 단어 인식 매핑
# =========================
ALIASES = {
    # 카테고리
    "치킨": ["치킨", "닭", "통닭", "치킨먹", "닭고기"],
    "피자": ["피자", "피짜"],
    "중식": ["중식", "중국", "짜장", "짬뽕", "탕수육", "중국집"],
    # 타입
    "후라이드": ["후라이드", "후라이", "프라이드", "푸라이드", "프라이", "순살"],
    "양념": ["양념", "양녕", "빨간", "매운양념"],
    "간장": ["간장", "깐장"],
    "콤비네이션": ["콤비네이션", "콤비"],
    "불고기": ["불고기"],
    "페퍼로니": ["페퍼로니", "페페로니"],
    "짜장면": ["짜장면", "자장면", "짜장", "자장"],
    "짬뽕": ["짬뽕", "짬봉", "잠뽕"],
    "탕수육": ["탕수육", "탕슉", "탕수"],
    # 브랜드
    "BBQ": ["bbq", "비비큐", "바베큐", "바비큐", "비비규", "비비큐치킨"],
    "교촌": ["교촌", "고촌", "굣촌"],
    "BHC": ["bhc", "비에이치씨", "비에치씨", "비에이치시"],
    "도미노": ["도미노"],
    "피자헛": ["피자헛", "피자헛트"],
    "파파존스": ["파파존스", "파파존"],
    "홍콩반점": ["홍콩반점", "홍콩"],
    "아주반점": ["아주반점", "아주"],
    "동네중국집": ["동네중국집", "동네", "근처중국집"],
}

# =========================
# 확인/취소/확정 단어 (로컬 우선)
# =========================
# 주의: 부분 포함(in) 판정은 오인식이 많아서 최대한 "짧은 추임새" 위주로만 확장
YES_EXACT = [
    "네", "예", "응", "ㅇㅇ", "맞아", "맞아요", "맞습니다", "그래", "그래요",
    "어", "어어", "오케이", "okay", "ok", "좋아", "좋아요", "맞음", "확인"
]
NO_EXACT = [
    "아니", "아니요", "아니오", "노", "싫어", "됐어", "필요없어", "필요없", "안돼", "안됩니다", "아녀", "아냐"
]

CONFIRM_WORDS = ["주문", "결제", "확정", "진행", "할게", "할래", "해줘", "주문해", "진행해"]
CANCEL_WORDS = ["취소", "안할래", "안 할래", "그만", "안해", "중지", "멈춰", "스톱"]

# =========================
# 수량 인식: 한글 수량(1~99) + 숫자
# =========================
# 한글 숫자(고령층 발화) 파싱을 위해 단어 기반 파서를 별도로 둔다.
KOR_ONES = {
    "한": 1, "하나": 1,
    "두": 2, "둘": 2,
    "세": 3, "셋": 3,
    "네": 4, "넷": 4,
    "다섯": 5,
    "여섯": 6,
    "일곱": 7,
    "여덟": 8,
    "아홉": 9,
}
KOR_TENS = {
    "열": 10,
    "스물": 20,
    "서른": 30,
    "마흔": 40,
    "쉰": 50,
    "예순": 60,
    "일흔": 70,
    "여든": 80,
    "아흔": 90,
}
QTY_UNITS = ["개", "마리", "판", "인분"]

# 기존 패턴(짧은 고정 패턴)도 유지: 실무에서 “세개/3개/두마리”는 매우 자주 나옴
QUANTITY_PATTERNS = [
    ("두마리", 2), ("두 마리", 2), ("2마리", 2), ("이마리", 2),
    ("세마리", 3), ("세 마리", 3), ("3마리", 3), ("삼마리", 3),
    ("네마리", 4), ("네 마리", 4), ("4마리", 4), ("사마리", 4),
    ("다섯마리", 5), ("다섯 마리", 5), ("5마리", 5), ("오마리", 5),
    ("한마리", 1), ("한 마리", 1), ("1마리", 1), ("일마리", 1),

    ("네개", 4), ("네 개", 4), ("4개", 4), ("사개", 4),
    ("두개", 2), ("두 개", 2), ("2개", 2), ("이개", 2),
    ("세개", 3), ("세 개", 3), ("3개", 3), ("삼개", 3),
    ("다섯개", 5), ("다섯 개", 5), ("5개", 5), ("오개", 5),
    ("한개", 1), ("한 개", 1), ("1개", 1), ("일개", 1),

    ("두판", 2), ("두 판", 2), ("2판", 2),
    ("세판", 3), ("세 판", 3), ("3판", 3),
    ("한판", 1), ("한 판", 1), ("1판", 1),

    ("이인분", 2), ("2인분", 2), ("두인분", 2),
    ("삼인분", 3), ("3인분", 3), ("세인분", 3),
    ("일인분", 1), ("1인분", 1), ("한인분", 1),
]

# =========================
# 유틸
# =========================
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

def is_too_short_noise(text: str) -> bool:
    # STT가 종종 "sp", "bgc" 같은 짧은 토큰을 뱉는 케이스 대응
    raw = (text or "").strip()
    if raw == "":
        return True
    if len(raw) <= 1:
        return True
    if re.fullmatch(r"[a-zA-Z]{1,3}", raw) is not None:
        return True
    return False

# =========================
# OpenAI client (키는 secrets/env에서만)
# =========================
def get_openai_client():
    if OpenAI is None:
        return None

    key = None

    # secrets.toml 우선
    try:
        if "OPENAI_API_KEY" in st.secrets:
            key = st.secrets.get("OPENAI_API_KEY")
    except Exception:
        key = None

    # env fallback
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
    # 로컬 파서가 실패했을 때만 호출
    client = get_openai_client()
    if client is None:
        return None
    if options is None:
        return None

    text = (user_text or "").strip()
    if not text:
        return None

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
            temperature=0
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

# =========================
# 파서들
# =========================
def parse_yes_no(text: str):
    t = normalize(text)

    # 명시적 거절 우선
    i = 0
    while i < len(NO_EXACT):
        w = normalize(NO_EXACT[i])
        if t == w:
            return "no"
        i += 1

    # 명시적 긍정
    i = 0
    while i < len(YES_EXACT):
        w = normalize(YES_EXACT[i])
        if t == w:
            return "yes"
        i += 1

    # "네네/넵넵/예예" 같은 반복형
    if re.fullmatch(r"(네|넵|예|응|ㅇㅇ)+", t) is not None:
        return "yes"

    # "아니아니/아니요아니요" 같은 반복형
    if re.fullmatch(r"(아니|아니요|아니오)+", t) is not None:
        return "no"

    return None

def parse_confirm_cancel(text: str):
    t = normalize(text)

    # confirm
    i = 0
    while i < len(CONFIRM_WORDS):
        w = normalize(CONFIRM_WORDS[i])
        if w in t:
            return "confirm"
        i += 1

    # cancel
    i = 0
    while i < len(CANCEL_WORDS):
        w = normalize(CANCEL_WORDS[i])
        if w in t:
            return "cancel"
        i += 1

    yn = parse_yes_no(text)
    if yn == "yes":
        return "confirm"
    if yn == "no":
        return "cancel"

    return None

def parse_category(text: str):
    t = normalize(text)
    keys = ["치킨", "피자", "중식"]

    i = 0
    while i < len(keys):
        key = keys[i]
        aliases = ALIASES.get(key, [key])

        j = 0
        while j < len(aliases):
            alias = aliases[j]
            if normalize(alias) in t:
                return key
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
            alias = aliases[j]
            if normalize(alias) in t:
                return menu_type
            j += 1

        i += 1

    return None

def parse_brand(text: str, category: str):
    t = normalize(text)

    # 아무거나/상관없어/알아서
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
            alias = aliases[j]
            if normalize(alias) in t:
                return brand
            j += 1

        i += 1

    return None

def detect_preference(text: str):
    t = normalize(text)
    if ("제일싼" in t) or ("가장싼" in t) or ("싼데" in t) or ("저렴" in t):
        return "cheapest"
    if ("빠른" in t) or ("빨리" in t) or ("최대한빨리" in t):
        return "fastest"
    return None

def parse_korean_number_core(t: str):
    # t는 normalize된 문자열(공백/구두점 제거)
    # 1) "열두", "스물세", "서른한" 등 처리
    tens_val = 0
    ones_val = 0
    tens_key = None

    # tens 먼저 검사
    tk_list = list(KOR_TENS.keys())
    i = 0
    while i < len(tk_list):
        tk = tk_list[i]
        if t.startswith(tk):
            tens_key = tk
            tens_val = KOR_TENS[tk]
            break
        i += 1

    if tens_key is not None:
        rest = t[len(tens_key):]
        if rest == "":
            return tens_val

        ok_list = list(KOR_ONES.keys())
        j = 0
        while j < len(ok_list):
            ok = ok_list[j]
            if rest == ok:
                ones_val = KOR_ONES[ok]
                return tens_val + ones_val
            j += 1

        # "열세"처럼 축약/붙여말하기를 ones에서 못 잡는 경우가 있어 부분 매칭도 허용(짧게)
        j = 0
        while j < len(ok_list):
            ok = ok_list[j]
            if rest.startswith(ok):
                ones_val = KOR_ONES[ok]
                return tens_val + ones_val
            j += 1

        return tens_val

    # tens가 없으면 ones만
    ok_list = list(KOR_ONES.keys())
    j = 0
    while j < len(ok_list):
        ok = ok_list[j]
        if t.startswith(ok):
            return KOR_ONES[ok]
        j += 1

    return None

def parse_quantity(text: str):
    # 0) 고정 패턴(두마리/세개 등) 먼저
    t_norm = normalize(text)

    i = 0
    while i < len(QUANTITY_PATTERNS):
        pattern, num = QUANTITY_PATTERNS[i]
        if normalize(pattern) in t_norm:
            return num
        i += 1

    # 1) 숫자(아라비아) 우선: "13", "13마리", "14개" 등
    m = re.search(r"\d+", text or "")
    if m:
        num = int(m.group())
        if 1 <= num <= 99:
            return num

    # 2) 한글 수량: "열두개", "열세개", "스물세개", "서른한개", "열세" 등
    # 단위가 붙는 경우 단위를 떼고 파싱
    t = t_norm

    # "열세개" 같은 케이스에서 단위를 제거
    u = 0
    while u < len(QTY_UNITS):
        unit = QTY_UNITS[u]
        t = t.replace(normalize(unit), "")
        u += 1

    # "열세" / "열세개" / "열세마리" 등 파싱
    kn = parse_korean_number_core(t)
    if kn is not None:
        if 1 <= kn <= 99:
            return kn

    # 3) "열세개"를 "열" + "세"로 따로 인식하는 케이스 방지용 보강
    # 예: "열세개" normalize -> "열세개" -> unit 제거 -> "열세"
    # 위에서 이미 처리됨

    return None

# =========================
# 로컬 실패 시 LLM fallback 연결
# =========================
def resolve_category_with_fallback(user_text: str):
    cat = parse_category(user_text)
    if cat:
        return cat
    options = ["치킨", "피자", "중식"]
    picked = llm_pick_from_options(user_text, "category", options)
    return picked

def resolve_brand_with_fallback(user_text: str, category: str):
    brand = parse_brand(user_text, category)
    if brand:
        return brand
    if category is None:
        return None
    options = BRANDS.get(category, [])
    picked = llm_pick_from_options(user_text, "brand", options)
    return picked

def resolve_type_with_fallback(user_text: str, category: str):
    t = parse_menu_type(user_text, category)
    if t:
        return t
    if category is None:
        return None
    options = list(MENU_DB.get(category, {}).keys())
    picked = llm_pick_from_options(user_text, "menu_type", options)
    return picked

def resolve_yesno_with_fallback(user_text: str):
    yn = parse_yes_no(user_text)
    if yn:
        return yn
    options = ["yes", "no"]
    picked = llm_pick_from_options(user_text, "yes_no", options)
    if picked == "yes":
        return "yes"
    if picked == "no":
        return "no"
    return None

def resolve_confirm_cancel_with_fallback(user_text: str):
    cc = parse_confirm_cancel(user_text)
    if cc:
        return cc
    options = ["confirm", "cancel"]
    picked = llm_pick_from_options(user_text, "confirm_cancel", options)
    if picked == "confirm":
        return "confirm"
    if picked == "cancel":
        return "cancel"
    return None

# =========================
# 대화 로직 (브랜드 먼저 흐름)
# =========================
def get_next_response(user_text: str) -> str:
    # 0) 음성 미인식/침묵 대응
    if user_text == "__NO_SPEECH__":
        return (
            "죄송해요. 목소리가 잘 들리지 않아요. "
            "다시 한 번 말씀해 주세요. "
            "말씀하기 어려우시면 화면 아래 입력칸에 글자로 적어주셔도 돼요."
        )

    # 0-1) 잡음/너무 짧은 입력 대응
    if is_too_short_noise(user_text):
        return (
            "죄송해요. 잘 못 들었어요. "
            "조금 더 또렷하게 다시 말씀해 주세요. "
            "말씀하기 어려우시면 화면 아래 입력칸에 글자로 적어주셔도 돼요."
        )

    slots = st.session_state.slots
    step = st.session_state.step

    # 1) 카테고리
    if step == "ASK_CATEGORY":
        cat = resolve_category_with_fallback(user_text)
        if cat:
            slots["pending_cat"] = cat
            st.session_state.step = "CONFIRM_CATEGORY"
            return f"{cat}이라고 들었습니다. 맞으면 네, 아니면 아니요라고 말씀해주세요."
        return "죄송합니다. 치킨, 피자, 중식 중에 뭘 드시겠어요?"

    if step == "CONFIRM_CATEGORY":
        # 사용자가 값을 다시 말하면 yes 처리
        if normalize(user_text) == normalize(slots.get("pending_cat", "")):
            answer = "yes"
        else:
            answer = resolve_yesno_with_fallback(user_text)

        if answer == "yes":
            slots["cat"] = slots.pop("pending_cat")
            st.session_state.step = "ASK_BRAND"
            brand_list = ", ".join(BRANDS[slots["cat"]])
            return (
                f"네, {slots['cat']}이요. "
                f"어디서 시킬까요? {brand_list} 중에 골라주세요. "
                "아무 데나 괜찮으면 아무거나라고 하세요."
            )
        if answer == "no":
            slots.pop("pending_cat", None)
            st.session_state.step = "ASK_CATEGORY"
            return "알겠습니다. 다시 말씀해주세요. 치킨, 피자, 중식 중에 뭘 드시겠어요?"
        return "맞으면 네, 아니면 아니요로 말씀해주세요."

    # 2) 브랜드
    if step == "ASK_BRAND":
        pref = detect_preference(user_text)
        if pref == "cheapest":
            slots["pending_brand"] = BRANDS[slots["cat"]][0]
            st.session_state.step = "CONFIRM_BRAND"
            return (
                "지금은 가게별 가격 비교 데이터가 없어서 "
                f"{slots['pending_brand']}로 추천할게요. 괜찮으면 네, 아니면 아니요."
            )

        brand = resolve_brand_with_fallback(user_text, slots.get("cat"))
        if brand:
            if brand == "random":
                slots["pending_brand"] = BRANDS[slots["cat"]][0]
                st.session_state.step = "CONFIRM_BRAND"
                return f"그러면 {slots['pending_brand']}로 할게요. 괜찮으면 네, 아니면 아니요."
            slots["pending_brand"] = brand
            st.session_state.step = "CONFIRM_BRAND"
            return f"{brand}이라고 들었습니다. 맞으면 네, 아니면 아니요."

        brand_list = ", ".join(BRANDS[slots["cat"]])
        return f"죄송합니다. 다시 말씀해주세요. {brand_list} 중에 어디로 할까요?"

    if step == "CONFIRM_BRAND":
        # 사용자가 브랜드를 그대로 반복하면 yes 처리
        if normalize(user_text) == normalize(slots.get("pending_brand", "")):
            answer = "yes"
        else:
            answer = resolve_yesno_with_fallback(user_text)

        if answer == "yes":
            slots["brand"] = slots.pop("pending_brand")
            st.session_state.step = "ASK_TYPE"
            menu_list = ", ".join(MENU_DB[slots["cat"]].keys())
            return f"네. {slots['brand']}에서 주문할게요. 메뉴는 {menu_list}가 있어요. 어떤 걸로 드릴까요?"
        if answer == "no":
            slots.pop("pending_brand", None)
            st.session_state.step = "ASK_BRAND"
            brand_list = ", ".join(BRANDS[slots["cat"]])
            return f"알겠습니다. {brand_list} 중에 다시 골라주세요."
        return "맞으면 네, 아니면 아니요로 말씀해주세요."

    # 3) 메뉴 타입
    if step == "ASK_TYPE":
        menu_type = resolve_type_with_fallback(user_text, slots.get("cat"))
        if menu_type:
            slots["pending_type"] = menu_type
            price = MENU_DB[slots["cat"]][menu_type]
            st.session_state.step = "CONFIRM_TYPE"
            return f"{menu_type}, 한 개에 {format_price(price)}입니다. 맞으면 네, 아니면 아니요."
        menu_list = ", ".join(MENU_DB[slots["cat"]].keys())
        return f"죄송합니다. 다시 말씀해주세요. {menu_list} 중에 뭘로 드릴까요?"

    if step == "CONFIRM_TYPE":
        if normalize(user_text) == normalize(slots.get("pending_type", "")):
            answer = "yes"
        else:
            answer = resolve_yesno_with_fallback(user_text)

        if answer == "yes":
            slots["type"] = slots.pop("pending_type")
            st.session_state.step = "ASK_QUANTITY"
            return "네, 알겠습니다. 몇 개 드릴까요? 예를 들어 한 개, 열두 개처럼 말씀해 주세요."
        if answer == "no":
            slots.pop("pending_type", None)
            st.session_state.step = "ASK_TYPE"
            menu_list = ", ".join(MENU_DB[slots["cat"]].keys())
            return f"알겠습니다. 다시 말씀해주세요. {menu_list} 중에 뭘로 드릴까요?"
        return "맞으면 네, 아니면 아니요로 말씀해주세요."

    # 4) 수량
    if step == "ASK_QUANTITY":
        qty = parse_quantity(user_text)
        if qty:
            slots["pending_qty"] = qty
            unit_price = MENU_DB[slots["cat"]][slots["type"]]
            total = unit_price * qty
            st.session_state.step = "CONFIRM_QUANTITY"
            return f"{qty}개, 총 {format_price(total)}입니다. 맞으면 네, 아니면 아니요."
        return "죄송합니다. 몇 개인지 다시 말씀해주세요. 예를 들어 두 개, 열두 개처럼요."

    if step == "CONFIRM_QUANTITY":
        # "열두개" 같은 입력을 다시 말하면 yes로 처리
        if parse_quantity(user_text) == slots.get("pending_qty", None):
            answer = "yes"
        else:
            answer = resolve_yesno_with_fallback(user_text)

        if answer == "yes":
            slots["qty"] = slots.pop("pending_qty")
            st.session_state.step = "ASK_OPTION"
            return "네. 콜라 추가하시겠어요? 2천 원입니다. 추가하시면 네, 아니면 아니요라고 말씀해주세요."
        if answer == "no":
            slots.pop("pending_qty", None)
            st.session_state.step = "ASK_QUANTITY"
            return "알겠습니다. 몇 개 드릴까요?"
        return "맞으면 네, 아니면 아니요로 말씀해주세요."

    # 5) 옵션
    if step == "ASK_OPTION":
        answer = resolve_yesno_with_fallback(user_text)
        if answer == "yes":
            slots["opt"] = "콜라 추가"
            st.session_state.step = "CONFIRM_OPTION"
            return "콜라 추가요. 맞으면 네, 아니면 아니요."
        if answer == "no":
            slots["opt"] = "없음"
            st.session_state.step = "ASK_ADDRESS"
            return "알겠습니다. 추가 없이 갈게요. 등록된 주소, 마포구 성산동으로 배달할까요? 맞으면 네, 아니면 아니요."
        return "콜라 추가하시겠어요? 네 또는 아니요로 말씀해주세요."

    if step == "CONFIRM_OPTION":
        # 옵션도 반복하면 yes 처리(“콜라”라고 말하는 케이스는 ALIASES로 확장해도 됨)
        if normalize(user_text) == normalize("콜라추가"):
            answer = "yes"
        else:
            answer = resolve_yesno_with_fallback(user_text)

        if answer == "yes":
            st.session_state.step = "ASK_ADDRESS"
            return "네. 등록된 주소, 마포구 성산동으로 배달할까요? 맞으면 네, 아니면 아니요."
        if answer == "no":
            st.session_state.step = "ASK_OPTION"
            return "그러면 콜라 추가 안 할까요? 네 또는 아니요로 말씀해주세요."
        return "맞으면 네, 아니면 아니요로 말씀해주세요."

    # 6) 주소 (지금은 고정)
    if step == "ASK_ADDRESS":
        answer = resolve_yesno_with_fallback(user_text)
        if answer == "yes":
            slots["addr"] = "마포구 성산동"
            st.session_state.step = "FINAL_CONFIRM"

            unit_price = MENU_DB[slots["cat"]][slots["type"]]
            qty = slots.get("qty", 1)
            total = unit_price * qty
            if slots.get("opt") == "콜라 추가":
                total += 2000
            slots["price"] = total

            opt_text = "콜라 추가해서" if slots.get("opt") == "콜라 추가" else "추가 옵션 없이"

            return (
                "주문 내용 확인해드릴게요. "
                f"{slots['brand']} {slots['type']} {qty}개, {opt_text}, "
                "마포구 성산동으로 배달, 만나서 결제, "
                f"총 {format_price(total)}입니다. "
                "주문하시려면 주문, 취소하시려면 취소라고 말씀해주세요."
            )

        if answer == "no":
            return (
                "죄송합니다. 지금은 주소 변경이 안 돼요. "
                "등록된 주소로 보낼까요? 맞으면 네, 아니면 아니요."
            )

        return "등록된 주소로 보낼까요? 맞으면 네, 아니면 아니요로 말씀해주세요."

    # 7) 최종 확인
    if step == "FINAL_CONFIRM":
        result = resolve_confirm_cancel_with_fallback(user_text)
        if result == "confirm":
            slots["done"] = True
            st.session_state.step = "DONE"
            qty = slots.get("qty", 1)
            return (
                "주문 완료됐습니다! "
                f"{slots['brand']} {slots['type']} {qty}개, "
                f"총 {format_price(slots['price'])}, 곧 배달됩니다. "
                "이용해주셔서 감사합니다."
            )

        if result == "cancel":
            st.session_state.step = "ASK_CATEGORY"
            st.session_state.slots = {}
            return "주문을 취소했습니다. 다시 주문하시려면 말씀해주세요. 치킨, 피자, 중식 중에 뭘 드시겠어요?"

        return "주문하시려면 주문, 취소하시려면 취소라고 말씀해주세요."

    return "죄송합니다. 다시 말씀해주세요."

# =========================
# 상태 초기화
# =========================
if "initialized" not in st.session_state:
    st.session_state.initialized = True
    st.session_state.started = False
    st.session_state.messages = []
    st.session_state.step = "ASK_CATEGORY"
    st.session_state.slots = {}
    st.session_state.pending_tts = None
    st.session_state.component_key = 0
    st.session_state._last_speech = ""

# =========================
# 스타일
# =========================
st.markdown(
    """
<style>
.block-container { padding-top: 2rem; }
h1 { text-align: center; margin-bottom: 0.5rem; }
.subtitle { text-align: center; color: #666; margin-bottom: 1.5rem; font-size: 1.1rem; }

.msg-ai {
    background: linear-gradient(135deg, #667eea, #764ba2);
    color: white;
    padding: 15px 20px;
    border-radius: 20px 20px 20px 5px;
    margin: 10px 0;
    max-width: 85%;
    font-size: 1.15rem;
    line-height: 1.5;
}
.msg-user {
    background: #e8f5e9;
    color: #2e7d32;
    padding: 12px 18px;
    border-radius: 20px 20px 5px 20px;
    margin: 10px 0 10px auto;
    max-width: 70%;
    text-align: right;
    font-size: 1.1rem;
}

.receipt {
    background: white;
    padding: 25px;
    border: 3px solid #FF6B35;
    border-radius: 15px;
    margin: 20px 0;
    box-shadow: 0 4px 15px rgba(0,0,0,0.1);
}
.receipt h3 { margin-bottom: 15px; color: #333; }
.receipt p { margin: 8px 0; font-size: 1.1rem; color: #333; }
.price { color: #FF6B35; font-size: 1.8rem; font-weight: bold; margin-top: 15px; }

.big-hint {
    background: #fff7e6;
    border: 2px solid #ffcc80;
    border-radius: 12px;
    padding: 14px 16px;
    margin-top: 12px;
    font-size: 1.05rem;
    color: #6d4c41;
}
</style>
""",
    unsafe_allow_html=True
)

# =========================
# TTS + STT 컴포넌트
# Streamlit 1.40.0: components.html에 key 인자 없음
# -> html 내부에 nonce를 넣어 재렌더링 유도
# =========================
def voice_component(tts_text=None, listen_after=True, nonce=0):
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
.container {{ padding: 15px; }}
#status {{
    padding: 18px;
    border-radius: 14px;
    text-align: center;
    font-size: 1.2rem;
    font-weight: 600;
    margin-bottom: 10px;
}}
.speaking {{ background: #ffeadb; color: #6d4c41; }}
.listening {{ background: #e8eaf6; color: #283593; }}
.done {{ background: #e8f5e9; color: #1b5e20; }}
.waiting {{ background: #f3f3f3; color: #555; }}
.error {{ background: #ffebee; color: #b71c1c; }}

#result {{
    padding: 12px 14px;
    background: #fafafa;
    border-radius: 10px;
    min-height: 44px;
    font-size: 1.05rem;
    border: 1px solid #e0e0e0;
}}
#hint {{
    text-align: center;
    color: #777;
    font-size: 0.95rem;
    margin-top: 8px;
}}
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

    const statusEl = document.getElementById('status');
    const resultEl = document.getElementById('result');
    const hintEl = document.getElementById('hint');

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    let recognition = null;
    let finalText = '';
    let silenceTimer = null;

    // 효과음(시각장애/고령층 타이밍 힌트)
    let audioCtx = null;
    function beep(freq, durMs) {{
        try {{
            if (!audioCtx) {{
                audioCtx = new (window.AudioContext || window.webkitAudioContext)();
            }}
            const osc = audioCtx.createOscillator();
            const gain = audioCtx.createGain();
            osc.type = 'sine';
            osc.frequency.value = freq;
            gain.gain.value = 0.05;
            osc.connect(gain);
            gain.connect(audioCtx.destination);
            osc.start();
            setTimeout(() => {{
                osc.stop();
            }}, durMs);
        }} catch (e) {{
            // 무시
        }}
    }}

    function setStatus(text, type) {{
        statusEl.textContent = text;
        statusEl.className = type;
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

            // 폴백: URL param
            const url = new URL(window.parent.location.href);
            url.searchParams.set('speech_result', encodeURIComponent(text));
            url.searchParams.set('_ts', Date.now());
            window.parent.location.href = url.toString();
        }} catch (e) {{
            // 무시
        }}
        return true;
    }}

    function startSTT() {{
        if (!SpeechRecognition) {{
            setStatus('이 브라우저는 음성 인식을 지원하지 않습니다', 'error');
            hintEl.textContent = '크롬 브라우저를 사용하거나 아래에 입력해 주세요';
            submitToStreamlit("__NO_SPEECH__");
            return;
        }}

        recognition = new SpeechRecognition();
        recognition.lang = 'ko-KR';
        recognition.continuous = false;
        recognition.interimResults = true;
        recognition.maxAlternatives = 1;

        recognition.onstart = () => {{
            beep(880, 120); // 듣기 시작
            setStatus('듣고 있어요. 말씀하세요.', 'listening');
            hintEl.textContent = '말이 끝나면 자동으로 인식됩니다';
            finalText = '';
            resultEl.innerHTML = '';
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

            if (interim) {{
                resultEl.innerHTML = finalText + '<span style="color:#999">' + interim + '</span>';
            }} else {{
                resultEl.innerHTML = finalText;
            }}

            if (silenceTimer) clearTimeout(silenceTimer);
            silenceTimer = setTimeout(() => {{
                if (recognition) recognition.stop();
            }}, 2200);
        }};

        recognition.onend = () => {{
            if (silenceTimer) clearTimeout(silenceTimer);

            const result = (finalText || '').trim();

            if (result) {{
                setStatus('인식 완료', 'done');
                hintEl.textContent = '처리 중...';
                setTimeout(() => submitToStreamlit(result), 220);
            }} else {{
                // 침묵/미인식: 서버가 알게 해서 TTS 안내 + 재시도 흐름으로
                setStatus('잘 못 들었어요', 'error');
                hintEl.textContent = '아래에 글자로 입력할 수도 있어요';
                setTimeout(() => submitToStreamlit("__NO_SPEECH__"), 220);
            }}
        }};

        recognition.onerror = (event) => {{
            // no-speech / not-allowed 등
            setStatus('음성 인식 오류', 'error');
            hintEl.textContent = '아래에 글자로 입력할 수도 있어요';
            setTimeout(() => submitToStreamlit("__NO_SPEECH__"), 220);
        }};

        recognition.start();
    }}

    function speak(text, callback) {{
        beep(660, 80); // 말하기 시작
        setStatus('AI가 말하는 중...', 'speaking');
        hintEl.textContent = '';
        resultEl.innerHTML = '';

        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(text);
        utter.lang = 'ko-KR';
        utter.rate = 0.92;
        utter.pitch = 1.0;

        utter.onend = () => {{
            beep(520, 80); // 말하기 끝
            setStatus('말하기 완료', 'waiting');
            if (callback) callback();
        }};

        utter.onerror = () => {{
            if (callback) callback();
        }};

        setTimeout(() => window.speechSynthesis.speak(utter), 80);
    }}

    setTimeout(() => {{
        if (ttsText) {{
            speak(ttsText, () => {{
                if (listenAfter) {{
                    setTimeout(() => startSTT(), 600);
                }}
            }});
        }} else if (listenAfter) {{
            startSTT();
        }}
    }}, 200);
}})();
</script>
</body>
</html>
"""
    components.html(html, height=190, scrolling=False)

# =========================
# 메인 UI
# =========================
st.title("🎤 소리식탁")
st.markdown('<p class="subtitle">음성으로 편하게 주문하세요</p>', unsafe_allow_html=True)

# URL 파라미터 fallback
if "speech_result" in st.query_params:
    import urllib.parse
    speech = urllib.parse.unquote(st.query_params.get("speech_result", ""))

    # STT 실패 토큰 처리(대화 로직은 건드리지 않고 안내만)
    if speech == "__NO_SPEECH__":
        msg = get_next_response("__NO_SPEECH__")
        st.session_state.messages.append({"role": "assistant", "content": msg})
        st.session_state.pending_tts = msg
        st.session_state.component_key += 1
        st.query_params.clear()
        st.rerun()

    if speech and speech != st.session_state._last_speech:
        st.session_state._last_speech = speech
        st.session_state.messages.append({"role": "user", "content": speech})
        response = get_next_response(speech)
        st.session_state.messages.append({"role": "assistant", "content": response})
        st.session_state.pending_tts = response
        st.session_state.component_key += 1
        st.query_params.clear()
        st.rerun()

# 시작 전 화면
if not st.session_state.started:
    st.markdown(
        """
<div style="text-align: center; padding: 26px 0;">
  <p style="font-size: 1.15rem; color: #555; margin-bottom: 18px;">
    버튼을 누르면 AI가 먼저 인사합니다.<br>
    이후 자동으로 음성 인식이 시작돼요.
  </p>
</div>
""",
        unsafe_allow_html=True
    )

    if st.button("시작하기", use_container_width=True, type="primary"):
        st.session_state.started = True
        first_msg = "안녕하세요! 소리식탁입니다. 치킨, 피자, 중식 중에 뭘 드시겠어요?"
        st.session_state.messages.append({"role": "assistant", "content": first_msg})
        st.session_state.pending_tts = first_msg
        st.session_state.component_key += 1
        st.rerun()

    st.stop()

# 대화 표시
i = 0
while i < len(st.session_state.messages):
    msg = st.session_state.messages[i]
    if msg["role"] == "assistant":
        st.markdown(f'<div class="msg-ai">{msg["content"]}</div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="msg-user">{msg["content"]}</div>', unsafe_allow_html=True)
    i += 1

# 영수증 표시
if st.session_state.step in ["FINAL_CONFIRM", "DONE"]:
    s = st.session_state.slots
    if s.get("cat") and s.get("type") and s.get("brand"):
        qty = s.get("qty", 1)
        base_price = MENU_DB[s["cat"]][s["type"]] * qty
        price = s.get("price", base_price)
        opt_display = s.get("opt", "없음")
        st.markdown(
            f"""
<div class="receipt">
  <h3>주문서</h3>
  <p><b>가게:</b> {s['brand']}</p>
  <p><b>메뉴:</b> {s['type']}</p>
  <p><b>수량:</b> {qty}개</p>
  <p><b>옵션:</b> {opt_display}</p>
  <p><b>주소:</b> 마포구 성산동</p>
  <p><b>결제:</b> 만나서 결제</p>
  <p class="price">총 {price:,}원</p>
</div>
""",
            unsafe_allow_html=True
        )

# 음성 컴포넌트 실행
if st.session_state.pending_tts:
    listen_after = st.session_state.step != "DONE"
    voice_component(
        tts_text=st.session_state.pending_tts,
        listen_after=listen_after,
        nonce=st.session_state.component_key
    )
    st.session_state.pending_tts = None

# 음성 실패시 텍스트 입력 유도(큰 안내)
st.markdown(
    """
<div class="big-hint">
  목소리가 잘 안 들리면, 화면 아래 입력칸에 글자로 적어주세요.
</div>
""",
    unsafe_allow_html=True
)

# 완료 화면
if st.session_state.step == "DONE":
    st.success("주문이 완료되었습니다!")
    if st.button("새 주문하기", use_container_width=True):
        keys = list(st.session_state.keys())
        j = 0
        while j < len(keys):
            del st.session_state[keys[j]]
            j += 1
        st.rerun()
    st.stop()

# 컨트롤 버튼
col1, col2 = st.columns([3, 1])

with col1:
    if st.button("다시 듣기", use_container_width=True):
        st.session_state.component_key += 1
        last_ai_text = None
        k = len(st.session_state.messages) - 1
        while k >= 0:
            if st.session_state.messages[k]["role"] == "assistant":
                last_ai_text = st.session_state.messages[k]["content"]
                break
            k -= 1
        if last_ai_text:
            st.session_state.pending_tts = last_ai_text
        st.rerun()

with col2:
    if st.button("처음", use_container_width=True):
        keys = list(st.session_state.keys())
        j = 0
        while j < len(keys):
            del st.session_state[keys[j]]
            j += 1
        st.rerun()

# 텍스트 입력 (백업)
st.markdown("---")
st.caption("음성이 안 되면 아래에 직접 입력하세요")

with st.form("voice_form", clear_on_submit=True):
    user_input = st.text_input(
        "입력",
        placeholder="예: 피자, 도미노, 불고기, 네, 열두 개, 주문",
        label_visibility="collapsed"
    )
    submit = st.form_submit_button("전송", use_container_width=True)

if submit and user_input:
    st.session_state.messages.append({"role": "user", "content": user_input})
    response = get_next_response(user_input)
    st.session_state.messages.append({"role": "assistant", "content": response})
    st.session_state.pending_tts = response
    st.session_state.component_key += 1
    st.rerun()
