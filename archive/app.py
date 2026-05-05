"""
🍽️ 소리식탁 (Sound Table)
시각장애인과 고령층을 위한 음성 기반 배달 주문 서비스
ASCII-THON 2026
"""

import streamlit as st
from gtts import gTTS
import base64
import io

# ===== 페이지 설정 =====
st.set_page_config(
    page_title="소리식탁",
    page_icon="🍽️",
    layout="centered"
)

# ===== 스타일 설정 (큰 글씨, 큰 버튼) =====
st.markdown("""
<style>
    /* 전체 폰트 크기 키우기 */
    html, body, [class*="css"] {
        font-size: 20px;
    }
    
    /* 버튼 크게 */
    .stButton > button {
        font-size: 24px !important;
        padding: 20px 40px !important;
        border-radius: 15px !important;
        margin: 10px 5px !important;
        min-height: 70px !important;
    }
    
    /* 메인 버튼 (주황색) */
    .stButton > button[kind="primary"] {
        background-color: #FF6B35 !important;
        color: white !important;
    }
    
    /* 제목 크게 */
    h1 {
        font-size: 42px !important;
        text-align: center;
    }
    
    h2 {
        font-size: 32px !important;
    }
    
    h3 {
        font-size: 28px !important;
    }
    
    /* AI 메시지 스타일 */
    .ai-message {
        background-color: #FFF3E0;
        padding: 25px;
        border-radius: 20px;
        font-size: 24px;
        line-height: 1.8;
        margin: 20px 0;
        border-left: 5px solid #FF6B35;
    }
    
    /* 주문서 스타일 */
    .order-card {
        background-color: #FFFDE7;
        padding: 30px;
        border-radius: 20px;
        font-size: 22px;
        line-height: 2;
        border: 3px solid #FF6B35;
        margin: 20px 0;
    }
    
    /* 완료 카드 스타일 */
    .complete-card {
        background-color: #E8F5E9;
        padding: 30px;
        border-radius: 20px;
        font-size: 22px;
        line-height: 2;
        border: 3px solid #4CAF50;
        margin: 20px 0;
        text-align: center;
    }
    
    /* 입력창 크게 */
    .stTextInput > div > div > input {
        font-size: 22px !important;
        padding: 15px !important;
    }
</style>
""", unsafe_allow_html=True)

# ===== 메뉴 데이터 (하드코딩) =====
MENU_DATA = {
    "치킨": {
        "종류": ["후라이드", "양념", "간장"],
        "브랜드": {
            "BBQ": {"황금올리브": 18000, "자메이카통다리": 19000},
            "교촌": {"오리지날": 17000, "허니콤보": 18000},
            "BHC": {"뿌링클": 18000, "맛초킹": 19000}
        }
    },
    "피자": {
        "종류": ["페퍼로니", "치즈", "불고기"],
        "브랜드": {
            "도미노": {"페퍼로니피자": 22000, "치즈피자": 19000},
            "피자헛": {"페퍼로니러버": 23000, "치즈러버": 20000},
            "파파존스": {"페퍼로니클래식": 21000, "치즈클래식": 18000}
        }
    },
    "중식": {
        "종류": ["짜장면", "짬뽕", "탕수육"],
        "브랜드": {
            "홍콩반점": {"짜장면": 7000, "짬뽕": 8000, "탕수육": 15000},
            "이차돌짬뽕": {"짜장면": 7500, "짬뽕": 8500, "탕수육": 16000},
            "미정국수": {"짜장면": 6500, "짬뽕": 7500, "탕수육": 14000}
        }
    }
}

# 추가 옵션
OPTIONS = {
    "음료": {"콜라 1.25L": 2000, "사이다 1.25L": 2000, "없음": 0}
}

# 사용자 정보 (미리 저장된 정보)
USER_INFO = {
    "name": "김순자",
    "address": "서울 마포구 성산동 101-202",
    "address_alias": "우리 집",
    "address_masked": "서울 마포구 성산동 ***"
}

# ===== TTS 함수 =====
def text_to_speech(text):
    """텍스트를 음성으로 변환하여 자동 재생"""
    try:
        tts = gTTS(text=text, lang='ko')
        audio_bytes = io.BytesIO()
        tts.write_to_fp(audio_bytes)
        audio_bytes.seek(0)
        audio_base64 = base64.b64encode(audio_bytes.read()).decode()
        
        # 자동 재생 HTML
        audio_html = f"""
        <audio autoplay>
            <source src="data:audio/mp3;base64,{audio_base64}" type="audio/mp3">
        </audio>
        """
        st.markdown(audio_html, unsafe_allow_html=True)
    except Exception as e:
        st.warning("음성 출력을 사용할 수 없습니다.")

# ===== 세션 상태 초기화 =====
def init_session():
    """세션 상태 초기화"""
    if "step" not in st.session_state:
        st.session_state.step = 0
    if "category" not in st.session_state:
        st.session_state.category = None
    if "menu_type" not in st.session_state:
        st.session_state.menu_type = None
    if "brand" not in st.session_state:
        st.session_state.brand = None
    if "menu_item" not in st.session_state:
        st.session_state.menu_item = None
    if "menu_price" not in st.session_state:
        st.session_state.menu_price = 0
    if "option" not in st.session_state:
        st.session_state.option = None
    if "option_price" not in st.session_state:
        st.session_state.option_price = 0
    if "total_price" not in st.session_state:
        st.session_state.total_price = 0
    if "tts_played" not in st.session_state:
        st.session_state.tts_played = {}

def reset_session():
    """세션 완전 초기화 (처음부터)"""
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    init_session()

def go_back():
    """이전 단계로"""
    if st.session_state.step > 0:
        st.session_state.step -= 1
        # 해당 단계 데이터 초기화
        if st.session_state.step == 0:
            st.session_state.category = None
        elif st.session_state.step == 1:
            st.session_state.menu_type = None
        elif st.session_state.step == 2:
            st.session_state.brand = None
        elif st.session_state.step == 3:
            st.session_state.menu_item = None
            st.session_state.menu_price = 0
        elif st.session_state.step == 4:
            st.session_state.option = None
            st.session_state.option_price = 0

# ===== AI 메시지 출력 =====
def ai_message(text, play_tts=True):
    """AI 메시지를 화면에 표시하고 TTS로 읽어줌"""
    st.markdown(f'<div class="ai-message">🤖 {text}</div>', unsafe_allow_html=True)
    
    # TTS 재생 (각 메시지는 한 번만 재생)
    tts_key = f"tts_{st.session_state.step}_{text[:20]}"
    if play_tts and tts_key not in st.session_state.tts_played:
        text_to_speech(text)
        st.session_state.tts_played[tts_key] = True

# ===== 메인 앱 =====
def main():
    init_session()
    
    # 헤더
    st.title("🍽️ 소리식탁")
    
    # 진행 상태 표시
    progress = min(st.session_state.step / 7, 1.0)
    st.progress(progress)
    
    # 탈출 버튼 (항상 표시)
    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("🔄 처음부터", use_container_width=True):
            reset_session()
            st.rerun()
    with col2:
        if st.button("⬅️ 이전", use_container_width=True):
            go_back()
            st.rerun()
    with col3:
        if st.button("🛒 장바구니", use_container_width=True):
            # 현재 장바구니 상태 보여주기
            if st.session_state.menu_item:
                st.info(f"현재 담긴 메뉴: {st.session_state.menu_item} ({st.session_state.menu_price:,}원)")
            else:
                st.info("아직 담긴 메뉴가 없어요.")
    
    st.markdown("---")
    
    # ===== Step 0: 시작 화면 =====
    if st.session_state.step == 0:
        ai_message(f"{USER_INFO['name']}님, 안녕하세요! 소리식탁이에요. 😊\n\n천천히 말씀해 주시면 제가 도울게요.")
        
        st.markdown("### 주문을 시작할까요?")
        
        if st.button("🎤 네, 시작할게요!", type="primary", use_container_width=True):
            st.session_state.step = 1
            st.rerun()
        
        # 텍스트 입력도 가능
        st.markdown("##### 💬 또는 아래에 입력해도 돼요")
        user_input = st.text_input("입력창", placeholder="'시작'이라고 입력해 보세요", label_visibility="collapsed")
        if user_input and ("시작" in user_input or "네" in user_input or "응" in user_input):
            st.session_state.step = 1
            st.rerun()
    
    # ===== Step 1: 카테고리 선택 =====
    elif st.session_state.step == 1:
        ai_message("자주 선택되는 3가지를 가져왔어요.\n\n**치킨, 피자, 중식** 중에 어떤 걸로 할까요?\n\n천천히 골라도 괜찮아요. 😊")
        
        st.markdown("### 메뉴를 선택해 주세요")
        
        col1, col2, col3 = st.columns(3)
        with col1:
            if st.button("🍗\n\n치킨", use_container_width=True):
                st.session_state.category = "치킨"
                st.session_state.step = 2
                st.rerun()
        with col2:
            if st.button("🍕\n\n피자", use_container_width=True):
                st.session_state.category = "피자"
                st.session_state.step = 2
                st.rerun()
        with col3:
            if st.button("🥢\n\n중식", use_container_width=True):
                st.session_state.category = "중식"
                st.session_state.step = 2
                st.rerun()
        
        # 텍스트 입력
        st.markdown("##### 💬 또는 아래에 입력해도 돼요")
        user_input = st.text_input("카테고리 입력", placeholder="치킨, 피자, 중식", label_visibility="collapsed")
        if user_input:
            user_input_lower = user_input.lower()
            if "치킨" in user_input_lower or "chicken" in user_input_lower:
                st.session_state.category = "치킨"
                st.session_state.step = 2
                st.rerun()
            elif "피자" in user_input_lower or "pizza" in user_input_lower:
                st.session_state.category = "피자"
                st.session_state.step = 2
                st.rerun()
            elif "중식" in user_input_lower or "중국" in user_input_lower:
                st.session_state.category = "중식"
                st.session_state.step = 2
                st.rerun()
    
    # ===== Step 2: 세부 메뉴 선택 =====
    elif st.session_state.step == 2:
        category = st.session_state.category
        menu_types = MENU_DATA[category]["종류"]
        
        ai_message(f"{category} 선택하셨네요! 👍\n\n**{', '.join(menu_types)}** 중에 어떤 게 좋으세요?\n\n더 있으면 '더'라고 말해주세요.")
        
        st.markdown(f"### {category} 종류를 선택해 주세요")
        
        cols = st.columns(len(menu_types))
        emojis = {"후라이드": "🍗", "양념": "🌶️", "간장": "🍯", 
                  "페퍼로니": "🍕", "치즈": "🧀", "불고기": "🥩",
                  "짜장면": "🍜", "짬뽕": "🌶️", "탕수육": "🍖"}
        
        for i, menu_type in enumerate(menu_types):
            emoji = emojis.get(menu_type, "🍴")
            with cols[i]:
                if st.button(f"{emoji}\n\n{menu_type}", use_container_width=True):
                    st.session_state.menu_type = menu_type
                    st.session_state.step = 3
                    st.rerun()
        
        # 텍스트 입력
        st.markdown("##### 💬 또는 아래에 입력해도 돼요")
        user_input = st.text_input("메뉴 종류 입력", placeholder=f"{', '.join(menu_types)}", label_visibility="collapsed")
        if user_input:
            for menu_type in menu_types:
                if menu_type in user_input:
                    st.session_state.menu_type = menu_type
                    st.session_state.step = 3
                    st.rerun()
    
    # ===== Step 3: 브랜드 선택 =====
    elif st.session_state.step == 3:
        category = st.session_state.category
        brands = list(MENU_DATA[category]["브랜드"].keys())
        
        ai_message(f"{st.session_state.menu_type} 선택하셨어요! 맛있는 선택이에요! 😋\n\n선호하는 브랜드가 있으세요?\n\n**{', '.join(brands)}** 중에 골라주시거나,\n없으면 **'아무거나'**라고 해주세요.")
        
        st.markdown("### 브랜드를 선택해 주세요")
        
        cols = st.columns(len(brands) + 1)
        for i, brand in enumerate(brands):
            with cols[i]:
                if st.button(f"🏪\n\n{brand}", use_container_width=True):
                    st.session_state.brand = brand
                    # 첫 번째 메뉴 자동 선택
                    menus = MENU_DATA[category]["브랜드"][brand]
                    first_menu = list(menus.keys())[0]
                    st.session_state.menu_item = first_menu
                    st.session_state.menu_price = menus[first_menu]
                    st.session_state.step = 4
                    st.rerun()
        
        # 아무거나 버튼
        with cols[-1]:
            if st.button("🎲\n\n아무거나", use_container_width=True):
                st.session_state.brand = brands[0]  # 첫 번째 브랜드로
                menus = MENU_DATA[category]["브랜드"][brands[0]]
                first_menu = list(menus.keys())[0]
                st.session_state.menu_item = first_menu
                st.session_state.menu_price = menus[first_menu]
                st.session_state.step = 4
                st.rerun()
        
        # 텍스트 입력
        st.markdown("##### 💬 또는 아래에 입력해도 돼요")
        user_input = st.text_input("브랜드 입력", placeholder=f"{', '.join(brands)}, 아무거나", label_visibility="collapsed")
        if user_input:
            if "아무" in user_input or "상관" in user_input:
                st.session_state.brand = brands[0]
                menus = MENU_DATA[category]["브랜드"][brands[0]]
                first_menu = list(menus.keys())[0]
                st.session_state.menu_item = first_menu
                st.session_state.menu_price = menus[first_menu]
                st.session_state.step = 4
                st.rerun()
            else:
                for brand in brands:
                    if brand.lower() in user_input.lower():
                        st.session_state.brand = brand
                        menus = MENU_DATA[category]["브랜드"][brand]
                        first_menu = list(menus.keys())[0]
                        st.session_state.menu_item = first_menu
                        st.session_state.menu_price = menus[first_menu]
                        st.session_state.step = 4
                        st.rerun()
    
    # ===== Step 4: 옵션 선택 =====
    elif st.session_state.step == 4:
        price = st.session_state.menu_price
        drink_price = OPTIONS["음료"]["콜라 1.25L"]
        total_with_drink = price + drink_price
        
        ai_message(f"{st.session_state.brand} {st.session_state.menu_item}, **{price:,}원**이에요.\n\n음료 추가하시겠어요?\n콜라 추가하면 **총 {total_with_drink:,}원**이에요.")
        
        st.markdown("### 음료를 추가할까요?")
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button(f"🥤\n\n콜라 추가\n(+{drink_price:,}원)", use_container_width=True):
                st.session_state.option = "콜라 1.25L"
                st.session_state.option_price = drink_price
                st.session_state.total_price = price + drink_price
                st.session_state.step = 5
                st.rerun()
        with col2:
            if st.button("❌\n\n추가 안 함", use_container_width=True):
                st.session_state.option = "없음"
                st.session_state.option_price = 0
                st.session_state.total_price = price
                st.session_state.step = 5
                st.rerun()
        
        # 텍스트 입력
        st.markdown("##### 💬 또는 아래에 입력해도 돼요")
        user_input = st.text_input("옵션 입력", placeholder="콜라 추가, 안 할래요", label_visibility="collapsed")
        if user_input:
            if "콜라" in user_input or "추가" in user_input or "응" in user_input or "네" in user_input:
                st.session_state.option = "콜라 1.25L"
                st.session_state.option_price = drink_price
                st.session_state.total_price = price + drink_price
                st.session_state.step = 5
                st.rerun()
            elif "안" in user_input or "없" in user_input or "아니" in user_input:
                st.session_state.option = "없음"
                st.session_state.option_price = 0
                st.session_state.total_price = price
                st.session_state.step = 5
                st.rerun()
    
    # ===== Step 5: 주소 확인 =====
    elif st.session_state.step == 5:
        total = st.session_state.total_price
        option_text = f" + {st.session_state.option}" if st.session_state.option != "없음" else ""
        
        ai_message(f"지금까지 정리할게요.\n\n**{st.session_state.menu_item}{option_text}**, 총 **{total:,}원**이에요.\n\n배달은 등록된 **'{USER_INFO['address_alias']}'**으로 할까요?\n\n천천히 해도 괜찮아요. 😊")
        
        st.markdown("### 배달 주소를 확인해 주세요")
        
        st.info(f"📍 {USER_INFO['address_alias']}: {USER_INFO['address']}")
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("✅\n\n네, 맞아요", type="primary", use_container_width=True):
                st.session_state.step = 6
                st.rerun()
        with col2:
            if st.button("✏️\n\n주소 변경", use_container_width=True):
                st.warning("MVP 버전에서는 기본 주소만 지원해요. 🙏")
        
        # 텍스트 입력
        st.markdown("##### 💬 또는 아래에 입력해도 돼요")
        user_input = st.text_input("확인 입력", placeholder="네, 응, 맞아요", label_visibility="collapsed")
        if user_input:
            if "응" in user_input or "네" in user_input or "맞" in user_input or "그래" in user_input:
                st.session_state.step = 6
                st.rerun()
    
    # ===== Step 6: 주문서 확인 =====
    elif st.session_state.step == 6:
        total = st.session_state.total_price
        option_text = f"• {st.session_state.option}" if st.session_state.option != "없음" else ""
        
        ai_message("주문서를 만들었어요. 확인해 주세요!")
        
        # 주문서 카드
        order_html = f"""
        <div class="order-card">
            <h2 style="text-align: center;">🍽️ 소리식탁 주문서</h2>
            <hr>
            <p><strong>[주문 메뉴]</strong></p>
            <p>• {st.session_state.brand} {st.session_state.menu_item}</p>
            <p>{option_text}</p>
            <hr>
            <p><strong>[배달 주소]</strong></p>
            <p>🏠 {USER_INFO['address_alias']}</p>
            <p>{USER_INFO['address_masked']} (안심 처리됨)</p>
            <hr>
            <p><strong>[결제 방법]</strong></p>
            <p>💳 만나서 결제 (현금/카드)</p>
            <hr>
            <p style="font-size: 28px; text-align: center;"><strong>합계: {total:,}원</strong></p>
            <p style="font-size: 14px; color: gray; text-align: center;">*상세 주소는 가게에만 전달됩니다*</p>
        </div>
        """
        st.markdown(order_html, unsafe_allow_html=True)
        
        ai_message("이대로 주문할까요?\n\n맞으면 **'주문해줘'**, 수정하려면 **'다시'**라고 해주세요.")
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("✅\n\n주문할게요!", type="primary", use_container_width=True):
                st.session_state.step = 7
                st.rerun()
        with col2:
            if st.button("🔄\n\n다시 할게요", use_container_width=True):
                reset_session()
                st.rerun()
        
        # 텍스트 입력
        st.markdown("##### 💬 또는 아래에 입력해도 돼요")
        user_input = st.text_input("주문 확인", placeholder="주문해줘, 다시", label_visibility="collapsed")
        if user_input:
            if "주문" in user_input or "응" in user_input or "네" in user_input:
                st.session_state.step = 7
                st.rerun()
            elif "다시" in user_input or "처음" in user_input:
                reset_session()
                st.rerun()
    
    # ===== Step 7: 주문 완료 =====
    elif st.session_state.step == 7:
        total = st.session_state.total_price
        option_text = f" + {st.session_state.option}" if st.session_state.option != "없음" else ""
        
        # 완료 메시지
        complete_text = f"주문 완료됐어요! 🎉\n\n{st.session_state.brand} {st.session_state.menu_item}{option_text},\n총 **{total:,}원**.\n\n약 30분 후에 도착할 예정이에요.\n**현금이나 카드 준비해 주세요!**\n\n맛있게 드세요, {USER_INFO['name']}님! 😊"
        
        ai_message(complete_text)
        
        # 완료 카드
        complete_html = f"""
        <div class="complete-card">
            <h1>✅ 주문 완료!</h1>
            <hr>
            <p><strong>주문번호:</strong> #20240130-001</p>
            <p><strong>예상 도착:</strong> 약 30분</p>
            <p><strong>결제:</strong> 만나서 결제 ({total:,}원)</p>
        </div>
        """
        st.markdown(complete_html, unsafe_allow_html=True)
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("📞\n\n가게에 문의하기", use_container_width=True):
                st.info("📞 가게 전화번호: 02-1234-5678")
        with col2:
            if st.button("🏠\n\n처음으로", type="primary", use_container_width=True):
                reset_session()
                st.rerun()

# ===== 앱 실행 =====
if __name__ == "__main__":
    main()
