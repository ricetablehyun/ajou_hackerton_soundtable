import tempfile
import os
import streamlit as st
import hashlib
import streamlit.components.v1 as components
from openai import OpenAI
import io
import json
import time

# ==========================================
# 1. 설정 및 데이터
# ==========================================
st.set_page_config(page_title="소리식탁 (Voice)", page_icon="🎤", layout="centered")

MENU_DB = {
    "치킨": {"후라이드": 17000, "양념": 18000, "간장": 18000},
    "피자": {"콤비네이션": 20000, "불고기": 22000, "페퍼로니": 21000},
    "중식": {"짜장면": 7000, "짬뽕": 8000, "탕수육": 15000},
}
BRANDS = ["BBQ", "교촌", "BHC"]

st.markdown(
    """
<style>
    p, div, button { font-size: 22px !important; }
    .stAudioInput { width: 100% !important; }
    div[data-testid="stChatMessage"]:nth-child(odd) { background-color: #FFF3E0; border-left: 5px solid #FF6B35; border-radius: 12px; }
    div[data-testid="stChatMessage"]:nth-child(even) { background-color: #E3F2FD; text-align: right; border-radius: 12px; }
    .receipt { background: white; padding: 20px; border: 3px solid #FF6B35; border-radius: 15px; margin-top: 20px; }
    .badge { background:#333; color:#fff; padding:8px 14px; border-radius:18px; font-size:14px; display:inline-block; margin-bottom:10px; }
</style>
""",
    unsafe_allow_html=True,
)

# ==========================================
# 2. OpenAI client (한 번만 생성)
# ==========================================
@st.cache_resource
def get_client() -> OpenAI:
    api_key = st.secrets.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY가 secrets.toml에 없습니다.")
    return OpenAI(api_key=api_key)

# ==========================================
# 3. 기능 함수 (STT, TTS, 유틸)
# ==========================================
def speak_js(text: str):
    """브라우저 내장 TTS (빠름). 따옴표/개행 안전 처리."""
    safe_text = json.dumps(text.replace("\n", " "))
    js = f"""
    <script>
        try {{
            window.speechSynthesis.cancel();
            var msg = new SpeechSynthesisUtterance({safe_text});
            msg.lang = 'ko-KR';
            msg.rate = 1.0;
            window.speechSynthesis.speak(msg);
        }} catch(e) {{}}
    </script>
    """
    components.html(js, height=0)

# ==========================================
# 음성인식 정확도 향상을 위한 설정
# ==========================================
# Whisper에 힌트로 줄 예상 키워드들
SPEECH_HINTS = (
    "치킨, 피자, 중식, BBQ, 비비큐, 교촌, BHC, 비에이치씨, "
    "후라이드, 양념, 간장, 콜라, 짜장면, 짬뽕, 탕수육, "
    "네, 아니요, 응, 맞아, 우리 집, 주문해줘, 처음부터, 아무거나"
)

# 음성인식 후 교정할 단어들 (발음 유사어 → 정확한 단어)
CORRECTIONS = {
    # BBQ 변형
    "비비큐": "BBQ", "비비규": "BBQ", "bb큐": "BBQ", "삐삐큐": "BBQ",
    "삐비큐": "BBQ", "베베큐": "BBQ", "bbq": "BBQ",
    # 교촌 변형
    "고촌": "교촌", "규촌": "교촌", "교촌치킨": "교촌",
    # BHC 변형
    "삐에치씨": "BHC", "비에치씨": "BHC", "비에이치씨": "BHC",
    "삐에이치씨": "BHC", "bhc": "BHC", "비엣지씨": "BHC",
    # 후라이드 변형
    "훌라이드": "후라이드", "푸라이드": "후라이드", "프라이드": "후라이드",
    "후라이": "후라이드", "훌라이": "후라이드",
    # 양념 변형
    "양녕": "양념", "얌념": "양념",
    # 짜장면 변형
    "자장면": "짜장면", "짜장": "짜장면",
    # 짬뽕 변형
    "짬뿡": "짬뽕", "짬봉": "짬뽕",
    # 콜라 변형
    "코라": "콜라", "콜라를": "콜라",
    # 긍정 표현 변형
    "내": "네", "녜": "네", "넵": "네", "넹": "네",
}

def correct_transcription(text: str) -> str:
    """음성인식 결과를 교정하여 정확도 향상"""
    result = text
    for wrong, right in CORRECTIONS.items():
        # 대소문자 무시하고 교정
        import re
        result = re.sub(re.escape(wrong), right, result, flags=re.IGNORECASE)
    return result

def transcribe(audio_bytes: bytes) -> str:
    """
    OpenAI Audio Transcriptions로 음성 -> 텍스트 변환
    - whisper-1 모델 사용 (가장 안정적)
    - prompt 파라미터로 예상 키워드 힌트 제공
    - 후처리로 유사 발음 교정
    """
    client = get_client()

    # 시도할 형식들 (Streamlit 브라우저 환경에 따라 다름)
    formats_to_try = [
        ("audio.webm", "audio/webm"),  # Chrome/Firefox 기본
        ("audio.wav", "audio/wav"),
        ("audio.mp4", "audio/mp4"),
    ]

    last_error = None
    for filename, mime_type in formats_to_try:
        try:
            transcript = client.audio.transcriptions.create(
                model="whisper-1",
                file=(filename, audio_bytes, mime_type),
                language="ko",
                response_format="text",
                prompt=SPEECH_HINTS,  # 예상 키워드 힌트 제공
            )
            text = getattr(transcript, "text", transcript)
            raw_text = (text or "").strip()
            # 후처리: 유사 발음 교정
            corrected_text = correct_transcription(raw_text)
            return corrected_text
        except Exception as e:
            last_error = e
            continue

    return f"에러: {last_error}"

def add_msg(role: str, text: str):
    st.session_state.messages.append({"role": role, "content": text})

def is_yes(text: str) -> bool:
    t = text.replace(" ", "")
    yes_words = ["네", "응", "맞", "그래", "좋아", "ㅇㅇ", "예", "우리집", "우리집으로"]
    return any(w in t for w in yes_words)

def is_no(text: str) -> bool:
    t = text.replace(" ", "")
    no_words = ["아니", "안", "됐", "필요없", "괜찮", "빼", "노"]
    return any(w in t for w in no_words)

def normalize(text: str) -> str:
    """flow 코드 스타일: 공백 제거 + 소문자 변환"""
    return text.strip().replace(" ", "").lower()

def match_brand(text: str) -> str | None:
    """브랜드명 느슨한 매칭 (flow 코드 참고)"""
    t = normalize(text)
    if "bbq" in t or "비비큐" in t or "비비규" in t:
        return "BBQ"
    elif "교촌" in t or "고촌" in t:
        return "교촌"
    elif "bhc" in t or "비에이치" in t or "비엣지" in t:
        return "BHC"
    elif "아무" in t or "상관" in t or "추천" in t:
        return BRANDS[0]  # 기본값
    return None

def match_menu_type(text: str, category: str) -> str | None:
    """메뉴 종류 느슨한 매칭"""
    t = normalize(text)

    if category == "치킨":
        if "후라이드" in t or "후라이" in t or "프라이" in t:
            return "후라이드"
        elif "양념" in t or "양녕" in t:
            return "양념"
        elif "간장" in t:
            return "간장"
    elif category == "피자":
        if "콤비" in t or "콤비네이션" in t:
            return "콤비네이션"
        elif "불고기" in t:
            return "불고기"
        elif "페퍼로니" in t or "페페로니" in t:
            return "페퍼로니"
    elif category == "중식":
        if "짜장" in t or "자장" in t:
            return "짜장면"
        elif "짬뽕" in t or "짬봉" in t or "짬뿡" in t:
            return "짬뽕"
        elif "탕수육" in t or "탕슉" in t:
            return "탕수육"
    return None

# ==========================================
# 4. 상태 관리
# ==========================================
# step: CATEGORY -> TYPE -> BRAND -> OPTION -> ADDRESS -> CONFIRM -> DONE
if "step" not in st.session_state:
    st.session_state.step = "CATEGORY"
    st.session_state.messages = []
    st.session_state.cart = {"cat": "", "type": "", "brand": "", "opt": "", "price": 0}
    st.session_state.last_audio_hash = None
    st.session_state.receipt_shown = False

# ==========================================
# 5. 로직 (규칙 엔진)
# ==========================================
def process_voice(text: str) -> str:
    txt = text.replace(" ", "")
    step = st.session_state.step
    cart = st.session_state.cart

    # 전역 명령
    if "처음" in txt:
        st.session_state.step = "CATEGORY"
        st.session_state.cart = {"cat": "", "type": "", "brand": "", "opt": "", "price": 0}
        st.session_state.receipt_shown = False
        return "네, 처음부터 다시 할게요. 치킨, 피자, 중식 중에 골라주세요."

    # (UX) 카테고리 단계에서 '더' 말하면 에러처럼 보이지 않게 처리
    if step == "CATEGORY" and ("더" in txt or "더보여" in txt):
        return "지금은 데모라서 카테고리는 **치킨/피자/중식** 3개만 있어요. 셋 중 하나를 말해 주세요."

    # [1] 카테고리
    if step == "CATEGORY":
        if "치킨" in txt:
            cart["cat"] = "치킨"
        elif "피자" in txt:
            cart["cat"] = "피자"
        elif "중식" in txt or "짜장" in txt or "짬뽕" in txt:
            cart["cat"] = "중식"
        else:
            return "죄송해요. 치킨, 피자, 중식 중에서만 골라주세요."

        st.session_state.step = "TYPE"
        items = list(MENU_DB[cart["cat"]].keys())
        return f"{cart['cat']}이요! {', '.join(items)} 있어요. 뭐 드실래요?"

    # [2] 종류
    elif step == "TYPE":
        # 맛 표현(간단 버전)
        if "매운" in txt:
            if cart["cat"] == "치킨":
                cart["type"] = "양념"
            elif cart["cat"] == "중식":
                cart["type"] = "짬뽕"
            else:
                cart["type"] = "페퍼로니" if "페퍼로니" in MENU_DB["피자"] else list(MENU_DB["피자"].keys())[0]
            st.session_state.step = "BRAND"
            return f"매운 거 좋으시군요! 그럼 {cart['type']} 어떠세요? 브랜드는 어디로 할까요? (BBQ/교촌/BHC 또는 아무거나)"

        # 메뉴 이름이 포함되면 표준화
        found = None
        for item in MENU_DB[cart["cat"]].keys():
            if item in txt:
                found = item
                break
        cart["type"] = found if found else text

        st.session_state.step = "BRAND"
        return f"{cart['type']} 좋죠. 브랜드는 {', '.join(BRANDS)} 있어요. 어디로 할까요? 없으면 '아무거나'라고 해주세요."

    # [3] 브랜드
    elif step == "BRAND":
        cart["brand"] = BRANDS[0] if "아무" in txt else text

        # 가격은 카테고리/종류 기반으로 계산 (없으면 기본값)
        base_price = MENU_DB.get(cart["cat"], {}).get(cart["type"], 18000)
        cart["price"] = base_price

        st.session_state.step = "OPTION"
        return f"{cart['brand']}로 할게요. 콜라(2,000원) 추가할까요?"

    # [4] 옵션
    elif step == "OPTION":
        if is_yes(text) or "콜라" in txt:
            cart["opt"] = "콜라 추가"
            cart["price"] += 2000
        elif is_no(text):
            cart["opt"] = "음료 없음"
        else:
            return "콜라 추가할까요? 네/아니로 말씀해 주세요."

        st.session_state.step = "ADDRESS"
        return "배달은 등록된 '우리 집'으로 할까요?"

    # [5] 주소
    elif step == "ADDRESS":
        if is_yes(text):
            st.session_state.step = "CONFIRM"
            return "SHOW_RECEIPT"
        return "지금은 '우리 집'으로만 주문 가능해요. '네'라고 말씀해 주세요."

    # [6] 최종 확인
    elif step == "CONFIRM":
        if "주문" in txt or "결제" in txt:
            st.session_state.step = "DONE"
            return "DONE"
        return "주문하려면 '주문해줘'라고 말씀해 주세요."

    return "다시 말씀해 주세요."

# ==========================================
# 6. 화면 렌더링
# ==========================================
st.markdown('<div class="badge">🛡️ Demo Mode: 규칙 기반 / 음성 자동 전송(STT) / 브라우저 TTS</div>', unsafe_allow_html=True)
st.title("🎤 소리식탁")

# 초기 인사
if not st.session_state.messages:
    welcome = "안녕하세요! 소리식탁입니다. 치킨, 피자, 중식 중에 뭘 드시겠어요?"
    add_msg("assistant", welcome)
    speak_js(welcome)

# 대화 표시
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        # 사용자 입력은 reminder: HTML 렌더링 불필요(안전)
        st.markdown(msg["content"])

# 영수증 표시(중복 방지)
if st.session_state.step == "CONFIRM" and not st.session_state.receipt_shown:
    cart = st.session_state.cart
    st.markdown(
        f"""
    <div class="receipt">
        <h3>🧾 주문서</h3>
        <p><b>메뉴:</b> {cart['brand']} {cart['type']}</p>
        <p><b>옵션:</b> {cart['opt']}</p>
        <p><b>주소:</b> 우리 집</p>
        <p><b>결제:</b> 만나서 결제</p>
        <h3>총 {cart['price']:,}원</h3>
    </div>
    """,
        unsafe_allow_html=True,
    )

    msg = "주문서 확인해주세요. 맞으면 '주문해줘'라고 말씀해 주세요."
    add_msg("assistant", msg)
    speak_js(msg)
    st.session_state.receipt_shown = True
    st.rerun()

# ==========================================
# 7. 음성 입력 (전송 버튼 없음)
# ==========================================
st.caption("🎤 버튼을 누르고 말한 뒤, 녹음을 멈추면 자동으로 처리됩니다.")
audio_val = st.audio_input("🎤 버튼을 누르고 말씀하세요")

if audio_val is not None and st.session_state.step != "DONE":
    audio_bytes = audio_val.getvalue()
    audio_hash = hashlib.sha1(audio_bytes).hexdigest()

    if audio_hash != st.session_state.last_audio_hash:
        st.session_state.last_audio_hash = audio_hash

        with st.spinner("듣고 있어요..."):
            user_text = transcribe(audio_bytes)

        # STT 에러 처리
        if user_text.startswith("에러:"):
            add_msg("assistant", f"음성 인식에 문제가 있어요. {user_text}")
            speak_js("음성 인식에 문제가 있어요. 다시 한 번 말씀해 주세요.")
            st.rerun()

        if not user_text:
            add_msg("assistant", "죄송해요. 음성을 인식하지 못했어요. 다시 한 번 말씀해 주세요.")
            speak_js("죄송해요. 다시 한 번 말씀해 주세요.")
            st.rerun()

        add_msg("user", user_text)
        ai_reply = process_voice(user_text)

        if ai_reply == "SHOW_RECEIPT":
            st.rerun()

        elif ai_reply == "DONE":
            st.balloons()
            st.success("✅ 주문 완료!")
            speak_js("주문이 완료되었습니다. 맛있게 드세요!")
            st.rerun()

        else:
            add_msg("assistant", ai_reply)
            speak_js(ai_reply)
            st.rerun()

# ==========================================
# 8. DONE 상태에서도 마무리 안내(선택)
# ==========================================
if st.session_state.step == "DONE":
    st.info("다시 시작하려면 '처음'이라고 말해 보세요.")
