import streamlit as st
import time
from gtts import gTTS
import base64
import io

# ==========================================
# 1. 데이터 베이스 (가격 및 매핑)
# ==========================================
MENU_DB = {
    "치킨": {"후라이드": 17000, "양념": 18000, "간장": 18000, "마늘": 19000, "파닭": 19000, "뿌링클": 20000},
    "피자": {"콤비네이션": 20000, "불고기": 22000, "페퍼로니": 21000, "치즈": 19000, "고구마": 23000},
    "중식": {"짜장면": 7000, "짬뽕": 8000, "탕수육": 15000, "볶음밥": 8000, "깐풍기": 25000}
}

PREF_MAP = {
    "매운": {"치킨": "양념", "중식": "짬뽕", "피자": "페퍼로니"},
    "얼큰": {"치킨": "양념", "중식": "짬뽕", "피자": "페퍼로니"},
    "담백": {"치킨": "후라이드", "중식": "볶음밥", "피자": "치즈"},
    "느끼": {"치킨": "후라이드", "중식": "탕수육", "피자": "치즈"},
    "짭짤": {"치킨": "간장", "중식": "짜장면", "피자": "페퍼로니"}
}

BRANDS = ["BBQ", "교촌", "BHC"]

# ==========================================
# 2. 설정 및 스타일
# ==========================================
st.set_page_config(page_title="소리식탁 (Complete)", page_icon="🍽️", layout="centered")

st.markdown("""
<style>
    p, div, button, input { font-size: 22px !important; line-height: 1.6 !important; font-family: 'Apple SD Gothic Neo', sans-serif; }

    div[data-testid="stChatMessage"]:nth-child(odd) { background-color: #FFF3E0; border-left: 5px solid #FF6B35; border-radius: 15px; }
    div[data-testid="stChatMessage"]:nth-child(even) { background-color: #E3F2FD; text-align: right; border-radius: 15px; }

    .summary-box {
        background-color: #F5F5F5; padding: 15px; border-radius: 10px;
        border-left: 4px solid #9E9E9E; margin-bottom: 15px; font-size: 18px !important; color: #333;
    }

    .receipt {
        background-color: white; padding: 30px; border: 3px solid #FF6B35; border-radius: 20px;
        margin-top: 20px; box-shadow: 0 4px 10px rgba(0,0,0,0.1);
    }

    .demo-badge {
        background-color: #333; color: #fff; padding: 8px 15px; border-radius: 20px;
        font-size: 14px !important; font-weight: bold; text-align: center; margin-bottom: 14px;
    }
</style>
""", unsafe_allow_html=True)

# ==========================================
# 3. 기능 함수 (TTS, 메시지, 요약)
# ==========================================
def speak(text: str):
    """TTS 음성 재생 (옵션으로 끌 수 있음)"""
    if not st.session_state.get("tts_on", True):
        return
    try:
        clean_text = (
            text.replace("**", "")
                .replace("*", "")
                .replace("\n", " ")
        )
        tts = gTTS(text=clean_text, lang='ko')
        audio_bytes = io.BytesIO()
        tts.write_to_fp(audio_bytes)
        audio_bytes.seek(0)
        b64 = base64.b64encode(audio_bytes.read()).decode()
        st.markdown(
            f'<audio autoplay><source src="data:audio/mp3;base64,{b64}" type="audio/mp3"></audio>',
            unsafe_allow_html=True
        )
    except:
        # 데모에서 TTS 실패해도 앱이 죽지 않게 조용히 무시
        pass

def add_msg(role: str, text: str):
    st.session_state.messages.append({"role": role, "content": text})

def get_summary_text():
    """TTS/일반 텍스트용 요약"""
    c = st.session_state.cart
    parts = []
    if c["cat"]: parts.append(c["cat"])
    if c["type"]: parts.append(c["type"])
    if c["brand"]: parts.append(c["brand"])
    if c["opt"]: parts.append(c["opt"])
    if not parts:
        return ""
    return f"지금까지: {' > '.join(parts)} / 예상 금액: {c['price']:,}원"

def get_summary_html():
    """화면용(HTML) 요약"""
    txt = get_summary_text()
    if not txt:
        return ""
    # 화면에서는 아이콘/강조 표시
    c = st.session_state.cart
    parts = []
    if c["cat"]: parts.append(c["cat"])
    if c["type"]: parts.append(c["type"])
    if c["brand"]: parts.append(c["brand"])
    if c["opt"]: parts.append(c["opt"])
    return f"""
    <div class="summary-box">
        🛒 <strong>지금까지:</strong> {' > '.join(parts)}<br>
        💰 <strong>예상 금액:</strong> {c['price']:,}원
    </div>
    """

def reset_flow_to_category():
    st.session_state.step = "CATEGORY"
    st.session_state.cart = {"cat": "", "type": "", "brand": "", "opt": "", "price": 0}
    st.session_state.page = 0
    st.session_state.temp_item = ""
    # 결제 안내 멘트/음성 중복 방지 플래그는 리셋
    st.session_state.receipt_msg_sent = False

# ==========================================
# 4. 상태 관리
# ==========================================
if "step" not in st.session_state:
    st.session_state.step = "INIT"
    st.session_state.messages = []
    st.session_state.cart = {"cat": "", "type": "", "brand": "", "opt": "", "price": 0}
    st.session_state.page = 0
    st.session_state.temp_item = ""
    # [중요] "영수증 보여줬다"가 아니라 "결제 안내 멘트를 보냈다" 플래그
    st.session_state.receipt_msg_sent = False
    # TTS 토글
    st.session_state.tts_on = True

# ==========================================
# 5. 화면 렌더링
# ==========================================
st.markdown('<div class="demo-badge">🛡️ Demo Mode: 오프라인 규칙 기반(빠른 반응) / 실서비스: LLM 결합 구조</div>', unsafe_allow_html=True)
st.title("🍽️ 소리식탁")

# (선택) 데모 중에 TTS가 불안정하면 여기서 끌 수 있게
with st.expander("⚙️ 데모 설정", expanded=False):
    st.session_state.tts_on = st.toggle("TTS(음성) 켜기", value=st.session_state.tts_on)

# 초기 인사
if not st.session_state.messages:
    welcome = "김순자님, 안녕하세요. 소리식탁이에요.\n천천히 말씀해 주시면 제가 도울게요."
    add_msg("assistant", welcome)
    speak(welcome)
    time.sleep(0.5)

    q1 = "자주 선택되는 세 가지가 있어요.\n**치킨, 피자, 중식**.\n어떤 걸로 할까요? 더 있으면 '더'라고 말해 주세요."
    add_msg("assistant", q1)
    speak(q1)
    st.session_state.step = "CATEGORY"

# 메시지 렌더링 (유저 입력은 HTML 렌더링 OFF)
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            st.markdown(msg["content"])
        else:
            st.markdown(msg["content"], unsafe_allow_html=True)

# ==========================================
# 6. 로직
# ==========================================
def process_complete_flow(user_text: str):
    txt = user_text.replace(" ", "")
    step = st.session_state.step
    cart = st.session_state.cart

    # ---------- 전역 명령어 ----------
    if "처음" in txt:
        reset_flow_to_category()
        return "네, 처음부터 다시 할게요. **치킨, 피자, 중식** 중에 골라주세요."

    if "담았어" in txt or "장바구니" in txt:
        s_html = get_summary_html()
        if not s_html:
            return "아직 담긴 게 없어요. **치킨, 피자, 중식** 중에 먼저 골라주세요."
        return f"{s_html} 계속 진행할까요?"

    if "다시" in txt:
        return "네, 다시 한 번 말씀해 주시겠어요?"

    # ---------- 이전 ----------
    if "이전" in txt:
        # CONFIRM에서 나갈 때 결제 멘트 중복 방지 플래그는 풀어둠(재진입 대비)
        if step == "CONFIRM":
            st.session_state.receipt_msg_sent = False

        if step == "TYPE":
            st.session_state.step = "CATEGORY"
            return "네, 카테고리로 돌아갈게요. **치킨, 피자, 중식** 중에 골라주세요."
        elif step in ("BRAND", "TYPE_CONFIRM"):
            st.session_state.step = "TYPE"
            return "네, 메뉴 선택으로 돌아갈게요. 원하시는 메뉴를 말씀해 주세요. (더 보려면 '더')"
        elif step == "OPTION":
            st.session_state.step = "BRAND"
            return "네, 브랜드 선택으로 돌아갈게요. **BBQ, 교촌, BHC** 중에 골라주세요. 없으면 '아무거나'."
        elif step == "ADDRESS":
            st.session_state.step = "OPTION"
            return "네, 옵션 선택으로 돌아갈게요. **콜라(2,000원)** 추가할까요?"
        elif step == "CATEGORY":
            return "지금은 첫 단계예요. **치킨, 피자, 중식** 중에 골라주세요."
        else:
            return "네, 이전 단계로 돌아갈게요. 다시 말씀해 주세요."

    # ---------- 1) 카테고리 ----------
    if step == "CATEGORY":
        if "치킨" in txt:
            cart["cat"] = "치킨"
        elif "피자" in txt:
            cart["cat"] = "피자"
        elif "중식" in txt or "짜장" in txt:
            cart["cat"] = "중식"
        else:
            return "죄송해요. 지금은 **치킨, 피자, 중식** 중에서만 골라주세요."

        st.session_state.step = "TYPE"
        st.session_state.page = 0
        items = list(MENU_DB[cart["cat"]].keys())
        return f"{cart['cat']}이요! **{', '.join(items[:3])}** 있어요.\n어떤 걸로 드시겠어요? (더 듣고 싶으면 **'더'**)"

    # ---------- 2) 세부 메뉴 ----------
    elif step == "TYPE":
        # 더보기
        if "더" in txt:
            st.session_state.page += 1
            items = list(MENU_DB[cart["cat"]].keys())
            start = st.session_state.page * 3
            page_items = items[start:start+3]
            if not page_items:
                st.session_state.page = 0
                page_items = items[:3]
                return f"더 이상 메뉴가 없어서 처음 메뉴를 다시 보여드릴게요.\n**{', '.join(page_items)}** 중에서 골라주세요."
            return f"네, **{', '.join(page_items)}**도 있어요.\n이 중에 마음에 드는 게 있나요?"

        # 맛 표현 → 추천(확인 단계)
        for pref, mapping in PREF_MAP.items():
            if pref in txt:
                recommend = mapping.get(cart["cat"])
                st.session_state.temp_item = recommend
                st.session_state.step = "TYPE_CONFIRM"
                return f"**'{pref}'** 한 거 찾으시는군요!\n그럼 **{recommend}** 어떠세요? 이걸로 담아드릴까요?"

        # 일반 선택(유사 매칭)
        found_item = None
        for item in MENU_DB[cart["cat"]].keys():
            if item in txt or txt in item:
                found_item = item
                break

        cart["type"] = found_item if found_item else user_text
        cart["price"] = MENU_DB[cart["cat"]].get(cart["type"], 18000)

        st.session_state.step = "BRAND"
        return f"{get_summary_html()} **{cart['type']}** 좋죠.\n선호하는 브랜드 있으세요?\n**{', '.join(BRANDS)}** 있고요, 없으면 **'아무거나'**."

    # ---------- 2-1) 맛표현 확인 ----------
    elif step == "TYPE_CONFIRM":
        if any(k in txt for k in ["응", "좋아", "그래", "네", "오케이"]):
            cart["type"] = st.session_state.temp_item
            cart["price"] = MENU_DB[cart["cat"]].get(cart["type"], 18000)
            st.session_state.step = "BRAND"
            return f"{get_summary_html()} 네, **{cart['type']}**으로 할게요.\n브랜드는 **{', '.join(BRANDS)}** 있어요. 없으면 '아무거나'라고 해주세요."
        else:
            st.session_state.step = "TYPE"
            return "아, 아니신가요? 그럼 어떤 메뉴로 할까요? (더 보려면 '더')"

    # ---------- 3) 브랜드 ----------
    elif step == "BRAND":
        cart["brand"] = BRANDS[0] if "아무" in txt else user_text
        st.session_state.step = "OPTION"
        return f"{get_summary_html()} **{cart['brand']}**로 할게요.\n**콜라(2,000원)** 추가할까요?"

    # ---------- 4) 옵션 ----------
    elif step == "OPTION":
        if any(k in txt for k in ["응", "추가", "네", "콜라", "좋아"]):
            cart["opt"] = "콜라 추가"
            cart["price"] += 2000
        else:
            cart["opt"] = "음료 없음"

        st.session_state.step = "ADDRESS"
        return f"{get_summary_html()} 배달은 등록된 **'우리 집'**으로 할까요?"

    # ---------- 5) 주소 ----------
    elif step == "ADDRESS":
        if any(k in txt for k in ["응", "네", "맞", "그래", "오케이"]):
            st.session_state.step = "CONFIRM"
            # CONFIRM 재진입 대비: 결제 안내 멘트 플래그 리셋
            st.session_state.receipt_msg_sent = False
            return "ENTER_CONFIRM"
        else:
            return "지금은 **'우리 집'**으로만 주문 가능해요. '네'라고 해주세요."

    # ---------- 6) 최종 확인 ----------
    elif step == "CONFIRM":
        if "주문" in txt or "주문해줘" in txt:
            st.session_state.step = "DONE"
            return "DONE"
        else:
            return "맞으면 **'주문해줘'**라고 말씀해 주세요. 수정하려면 '이전'이라고 해주세요."

    return "잘 못 들었어요. 다시 말씀해 주세요."

# ==========================================
# 7. CONFIRM(영수증) 화면: 항상 렌더링
# ==========================================
def render_receipt():
    cart = st.session_state.cart
    st.markdown(f"""
    <div class="receipt">
        <h3 style="text-align:center;">🧾 소리식탁 주문서</h3><hr>
        <p><strong>메뉴:</strong> {cart['brand']} {cart['type']}</p>
        <p><strong>옵션:</strong> {cart['opt']}</p>
        <p><strong>주소:</strong> 🏠 우리 집 (마포구 성산동)</p>
        <p><strong>결제:</strong> 💳 만나서 결제 (현금/카드)</p>
        <hr><h3 style="text-align:center;">총 {cart['price']:,}원</h3>
        <p style="font-size:14px; color:#666; text-align:center; margin-top:8px;">
            *상세 주소는 실제 서비스에서 가게에만 전달됩니다*
        </p>
    </div>
    """, unsafe_allow_html=True)

# ==========================================
# 8. 실행부
# ==========================================
# CONFIRM 단계면: 영수증은 "항상" 보여주고, 안내 멘트/TTS만 1회
if st.session_state.step == "CONFIRM":
    render_receipt()

    if not st.session_state.receipt_msg_sent:
        msg = "결제는 **만나서 결제**로 할게요.\n주문서 확인하시고, 맞으면 **'주문해줘'**라고 말씀해 주세요."
        add_msg("assistant", msg)
        speak("결제는 만나서 결제로 할게요. 주문서 확인하시고, 맞으면 주문해줘 라고 말씀해 주세요.")
        st.session_state.receipt_msg_sent = True
        # 메시지 표시를 위해 rerun (영수증은 계속 렌더되므로 사라지지 않음)
        st.rerun()

# DONE이 아니면 입력 받기
if st.session_state.step != "DONE":
    prompt = st.chat_input("여기를 누르고 F5 키를 눌러 말씀하세요")
    if prompt:
        add_msg("user", prompt)

        with st.spinner("생각 중..."):
            time.sleep(0.35)

        response = process_complete_flow(prompt)

        if response == "ENTER_CONFIRM":
            # CONFIRM 진입은 화면에서 자동으로 영수증/안내가 처리됨
            st.rerun()
        elif response == "DONE":
            st.rerun()
        else:
            add_msg("assistant", response)
            # TTS는 HTML이 아닌 텍스트만 읽게
            speak(response.replace(get_summary_html(), "").replace("<br>", " "))
            st.rerun()

# ==========================================
# 9. 피날레
# ==========================================
if st.session_state.step == "DONE":
    st.balloons()
    cart = st.session_state.cart

    final_msg = f"주문 완료! {cart['brand']} {cart['type']}, 총 {cart['price']:,}원이에요.\n배달 오시면 현금이나 카드 준비해 주세요."
    if not st.session_state.messages or st.session_state.messages[-1]["content"] != final_msg:
        add_msg("assistant", final_msg)
        speak(f"주문 완료! {cart['brand']} {cart['type']}, 총 {cart['price']:,}원이에요. 배달 오시면 현금이나 카드 준비해 주세요.")

    st.success("✅ 주문이 성공적으로 접수되었습니다.")
    if st.button("🏠 처음으로"):
        st.session_state.messages = []
        reset_flow_to_category()
        st.rerun()
