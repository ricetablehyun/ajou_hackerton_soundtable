import streamlit as st
from dataclasses import dataclass, field

# -----------------------------
# 0) 기본 데이터 (메뉴판)
# -----------------------------
CATEGORIES = ["치킨", "피자", "중식"]
CHICKEN_TYPES = ["후라이드", "양념", "간장"]
CHICKEN_BRANDS = ["BBQ", "교촌", "BHC"]

PRICES = {
    ("치킨", "양념", "BBQ"): 18000,
    ("치킨", "후라이드", "BBQ"): 17000,
}
OPTIONS = {
    "콜라": 2000
}

# -----------------------------
# 1) 상태 정의 (시나리오 단계)
# -----------------------------
STATES = [
    "START",
    "CHOOSE_CATEGORY",
    "CHOOSE_TYPE",
    "CHOOSE_BRAND",
    "CHOOSE_OPTION",
    "CONFIRM_ADDRESS",
    "CONFIRM_ORDER",
    "DONE",
]

@dataclass
class Order:
    category: str | None = None
    food_type: str | None = None
    brand: str | None = None
    option_cola: bool = False
    address_label: str = "우리 집"
    total_price: int = 0

@dataclass
class AppState:
    state: str = "START"
    order: Order = field(default_factory=Order)
    history: list[str] = field(default_factory=list)

# -----------------------------
# 2) 유틸리티 함수
# -----------------------------
def norm(text: str) -> str:
    return text.strip().replace(" ", "").lower()

def calc_price(order: Order) -> int:
    # 간단한 가격 계산 로직 (MVP용)
    base = 18000 # 기본값
    if order.option_cola:
        base += 2000
    return base

def render_receipt(o: Order) -> str:
    total = calc_price(o)
    return f"""
    <div style="background-color:#E8F5E9; padding:20px; border-radius:10px; border:2px solid #4CAF50;">
        <h3 style="text-align:center;">✅ 주문 완료!</h3>
        <hr>
        <p><strong>메뉴:</strong> {o.brand} {o.food_type}</p>
        <p><strong>옵션:</strong> {'콜라 추가' if o.option_cola else '없음'}</p>
        <p><strong>주소:</strong> {o.address_label} (마포구 성산동 ***)</p>
        <p><strong>결제:</strong> 만나서 결제 (카드/현금)</p>
        <h3 style="text-align:center; color:#FF6B35;">총 {total:,}원</h3>
    </div>
    """

# -----------------------------
# 3) AI의 멘트 (단계별 대본)
# -----------------------------
def get_ai_message(state: str, s: AppState) -> str:
    if state == "START":
        return "김순자님, 안녕하세요. 소리식탁이에요. 😊\n천천히 말씀해 주시면 제가 도울게요."
    if state == "CHOOSE_CATEGORY":
        return f"자주 드시는 3가지를 가져왔어요.\n**{', '.join(CATEGORIES)}**.\n어떤 걸로 할까요?"
    if state == "CHOOSE_TYPE":
        return f"{s.order.category}이요! 맛있는 선택이에요.\n**{', '.join(CHICKEN_TYPES)}** 있어요.\n어떤 걸로 드시겠어요?"
    if state == "CHOOSE_BRAND":
        return f"{s.order.food_type} 치킨 좋죠.\n선호하는 브랜드 있으세요?\n**{', '.join(CHICKEN_BRANDS)}** 있고요,\n없으면 **'아무거나'**라고 해주세요."
    if state == "CHOOSE_OPTION":
        return f"{s.order.brand}로 할게요.\n시원한 **콜라(2,000원)** 추가할까요?"
    if state == "CONFIRM_ADDRESS":
        return f"네, 알겠습니다.\n배달은 등록된 **'{s.order.address_label}'**으로 보낼까요?\n천천히 확인해 주세요."
    if state == "CONFIRM_ORDER":
        total = calc_price(s.order)
        menu_name = f"{s.order.brand} {s.order.food_type}"
        if s.order.option_cola: menu_name += " + 콜라"
        return f"주문서 만들었어요.\n**{menu_name}**, 총 **{total:,}원**.\n결제는 배달원에게 **'만나서 결제'** 하시면 돼요.\n\n이대로 주문할까요?"
    if state == "DONE":
        return "주문이 완료되었습니다! 🎉\n약 30분 뒤에 도착해요. 맛있게 드세요!"
    return "오류가 났어요."

# -----------------------------
# 4) 입력 처리 로직 (뇌)
# -----------------------------
def process_input(user_text: str):
    s = st.session_state.app
    t = norm(user_text)
    
    # 사용자 말 기록
    s.history.append({"role": "user", "text": user_text})

    # [공통 명령어]
    if "처음" in t or "다시" in t:
        s.state = "CHOOSE_CATEGORY"
        s.order = Order()
        s.history.append({"role": "ai", "text": "네, 처음부터 다시 시작할게요."})
        return

    # [단계별 로직]
    if s.state == "START":
        s.state = "CHOOSE_CATEGORY"

    elif s.state == "CHOOSE_CATEGORY":
        if "치킨" in t: s.order.category = "치킨"; s.state = "CHOOSE_TYPE"
        elif "피자" in t: s.order.category = "피자"; s.state = "CHOOSE_TYPE" # 로직 동일하게 처리
        elif "중식" in t: s.order.category = "중식"; s.state = "CHOOSE_TYPE"
        else: s.history.append({"role": "ai", "text": "죄송해요, 지금은 치킨, 피자, 중식만 돼요."})

    elif s.state == "CHOOSE_TYPE":
        if "양념" in t: s.order.food_type = "양념"; s.state = "CHOOSE_BRAND"
        elif "후라이드" in t: s.order.food_type = "후라이드"; s.state = "CHOOSE_BRAND"
        elif "간장" in t: s.order.food_type = "간장"; s.state = "CHOOSE_BRAND"
        else: s.history.append({"role": "ai", "text": "후라이드, 양념, 간장 중에 골라주세요."})

    elif s.state == "CHOOSE_BRAND":
        if "비비큐" in t or "bbq" in t: s.order.brand = "BBQ"
        elif "교촌" in t: s.order.brand = "교촌"
        elif "bhc" in t: s.order.brand = "BHC"
        else: s.order.brand = "BBQ" # 아무거나 or 인식불가시 기본값
        s.state = "CHOOSE_OPTION"

    elif s.state == "CHOOSE_OPTION":
        if "응" in t or "추가" in t or "네" in t: s.order.option_cola = True
        s.state = "CONFIRM_ADDRESS"

    elif s.state == "CONFIRM_ADDRESS":
        if "응" in t or "네" in t or "맞아" in t: s.state = "CONFIRM_ORDER"
        else: s.history.append({"role": "ai", "text": "주소는 '우리 집'으로만 가능해요. 네 라고 해주세요."})

    elif s.state == "CONFIRM_ORDER":
        if "주문" in t or "응" in t or "네" in t: s.state = "DONE"

    # AI 답변 생성 및 기록
    ai_msg = get_ai_message(s.state, s)
    s.history.append({"role": "ai", "text": ai_msg})

# -----------------------------
# 5) 화면 그리기 (UI)
# -----------------------------
st.set_page_config(page_title="소리식탁", page_icon="🍽️")

# 스타일 적용
st.markdown("""
<style>
    p, div, button, input { font-size: 24px !important; line-height: 1.6 !important; }
    .stChatMessage { margin-bottom: 10px; }
    div[data-testid="stChatMessage"]:nth-child(odd) { background-color: #FFF3E0; border-left: 5px solid #FF6B35; }
    div[data-testid="stChatMessage"]:nth-child(even) { background-color: #E3F2FD; text-align: right; }
</style>
""", unsafe_allow_html=True)

st.title("🍽️ 소리식탁")

# 세션 초기화
if "app" not in st.session_state:
    st.session_state.app = AppState()
    # 첫 인사 추가
    st.session_state.app.history.append({"role": "ai", "text": get_ai_message("START", st.session_state.app)})

# 대화 기록 표시
for msg in st.session_state.app.history:
    with st.chat_message(msg["role"]):
        st.markdown(msg["text"])

# 주문 완료 영수증
if st.session_state.app.state == "DONE":
    st.markdown(render_receipt(st.session_state.app.order), unsafe_allow_html=True)
    if st.button("🏠 처음으로"):
        st.session_state.app = AppState()
        st.rerun()
    st.stop()

# 입력창 (음성 받아쓰기용)
user_input = st.chat_input("말씀해 주세요 (마이크 버튼 + 말하기)")
if user_input:
    process_input(user_input)
    st.rerun()