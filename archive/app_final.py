"""
소리식탁 - 음성 주문 시스템
Chrome Web Speech API 사용 (브라우저 내장 음성 인식)

흐름:
1. 시작 버튼 클릭
2. AI가 TTS로 인사
3. TTS 끝나면 자동으로 STT 시작
4. 사용자 말 끝나면 (2초 침묵) 자동 인식 완료
5. 결과를 GPT 없이 규칙 기반으로 처리
6. 다음 질문 TTS → 반복
"""

import streamlit as st
import streamlit.components.v1 as components
import json
import time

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
# 메뉴 데이터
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
    "치킨": ["치킨", "닭", "통닭"],
    "피자": ["피자"],
    "중식": ["중식", "중국", "짜장", "짬뽕", "탕수육"],
    # 타입
    "후라이드": ["후라이드", "후라이", "프라이드", "푸라이드", "프라이"],
    "양념": ["양념", "양녕"],
    "간장": ["간장"],
    "콤비네이션": ["콤비네이션", "콤비"],
    "불고기": ["불고기"],
    "페퍼로니": ["페퍼로니"],
    "짜장면": ["짜장면", "자장면", "짜장", "자장"],
    "짬뽕": ["짬뽕", "짬봉"],
    "탕수육": ["탕수육", "탕슉"],
    # 브랜드
    "BBQ": ["bbq", "비비큐", "바비큐", "비비규"],
    "교촌": ["교촌", "고촌"],
    "BHC": ["bhc", "비에이치씨"],
    "도미노": ["도미노"],
    "피자헛": ["피자헛"],
    "파파존스": ["파파존스"],
    "홍콩반점": ["홍콩반점", "홍콩"],
    "아주반점": ["아주반점", "아주"],
    "동네중국집": ["동네중국집", "동네"],
}

YES_WORDS = ["네", "응", "예", "좋아", "그래", "맞아", "어", "웅", "넹", "넵"]
NO_WORDS = ["아니", "아니요", "싫어", "됐어", "괜찮아", "필요없"]
CONFIRM_WORDS = ["주문", "결제", "확정", "진행"]
CANCEL_WORDS = ["취소", "안할래", "안 할래", "그만"]

# 수량 인식 (긴 패턴을 먼저 체크해야 함)
QUANTITY_PATTERNS = [
    # 마리 (긴 것 먼저)
    ("두마리", 2), ("두 마리", 2), ("2마리", 2),
    ("세마리", 3), ("세 마리", 3), ("3마리", 3),
    ("네마리", 4), ("네 마리", 4), ("4마리", 4),
    ("다섯마리", 5), ("다섯 마리", 5), ("5마리", 5),
    ("한마리", 1), ("한 마리", 1), ("1마리", 1),
    # 개
    ("두개", 2), ("두 개", 2), ("2개", 2),
    ("세개", 3), ("세 개", 3), ("3개", 3),
    ("네개", 4), ("네 개", 4), ("4개", 4),
    ("다섯개", 5), ("다섯 개", 5), ("5개", 5),
    ("한개", 1), ("한 개", 1), ("1개", 1),
    # 기타 표현 (짧은 것은 마지막에)
    ("둘", 2), ("이개", 2),
    ("셋", 3), ("삼개", 3),
    ("넷", 4), ("사개", 4),
    ("다섯", 5), ("오개", 5),
    ("하나", 1), ("일개", 1),
]

def normalize(text):
    return text.replace(" ", "").lower()

def find_match(text, category=None):
    """텍스트에서 매칭되는 키워드 찾기"""
    t = normalize(text)

    # 카테고리 찾기
    for key in ["치킨", "피자", "중식"]:
        for alias in ALIASES.get(key, [key]):
            if alias in t:
                return ("cat", key)

    # 타입 찾기 (카테고리가 있을 때)
    if category:
        for menu_type in MENU_DB.get(category, {}).keys():
            for alias in ALIASES.get(menu_type, [menu_type]):
                if normalize(alias) in t:
                    return ("type", menu_type)

    # 브랜드 찾기
    for brand in sum(BRANDS.values(), []):
        for alias in ALIASES.get(brand, [brand]):
            if normalize(alias) in t:
                return ("brand", brand)
        if "아무" in t or "상관" in t:
            return ("brand", "random")

    # Yes/No
    for w in YES_WORDS:
        if w in t:
            return ("yes", True)
    for w in NO_WORDS:
        if w in t:
            return ("no", True)

    # 주문 확인
    for w in CONFIRM_WORDS:
        if w in t:
            return ("confirm", True)

    # 취소
    for w in CANCEL_WORDS:
        if w in t:
            return ("cancel", True)

    # 수량 인식 (개 붙은 표현 우선)
    for pattern, num in QUANTITY_PATTERNS:
        if pattern in t:
            return ("qty", num)

    return (None, None)

# =========================
# 대화 로직
# =========================
def get_next_response(user_text):
    """사용자 입력을 처리하고 다음 AI 응답 반환"""
    slots = st.session_state.slots
    step = st.session_state.step

    match_type, match_value = find_match(user_text, slots.get("cat"))

    # 단계별 처리
    if step == "ASK_CATEGORY":
        if match_type == "cat":
            slots["cat"] = match_value
            st.session_state.step = "ASK_TYPE"
            return f"{match_value}요. 어떤 메뉴로 드릴까요?"
        return "뭘로 드릴까요?"

    elif step == "ASK_TYPE":
        if match_type == "type":
            slots["type"] = match_value
            st.session_state.step = "ASK_QUANTITY"
            return f"{match_value}요. 몇 개 드릴까요?"
        return "어떤 메뉴로 드릴까요?"

    elif step == "ASK_QUANTITY":
        qty = 1
        if match_type == "qty":
            qty = match_value
        else:
            # 숫자 직접 파싱 시도
            t = normalize(user_text)
            for pattern, num in QUANTITY_PATTERNS:
                if pattern in t:
                    qty = num
                    break
        slots["qty"] = qty
        st.session_state.step = "ASK_BRAND"
        return f"{qty}개요. 어디서 시킬까요?"

    elif step == "ASK_BRAND":
        if match_type == "brand":
            if match_value == "random":
                slots["brand"] = BRANDS[slots["cat"]][0]
            else:
                slots["brand"] = match_value
            st.session_state.step = "ASK_OPTION"
            return f"{slots['brand']}요. 콜라 추가할까요?"
        return "어디서 시킬까요?"

    elif step == "ASK_OPTION":
        if match_type == "yes":
            slots["opt"] = "콜라 추가"
        elif match_type == "no":
            slots["opt"] = "없음"
        else:
            return "콜라 추가할까요?"

        st.session_state.step = "ASK_ADDRESS"
        return "등록된 주소로 배달할까요?"

    elif step == "ASK_ADDRESS":
        if match_type == "yes":
            slots["addr"] = True
            st.session_state.step = "ASK_CONFIRM"
            # 가격 계산
            unit_price = MENU_DB[slots["cat"]][slots["type"]]
            qty = slots.get("qty", 1)
            total_price = unit_price * qty
            if slots["opt"] == "콜라 추가":
                total_price += 2000
            slots["price"] = total_price
            # 주문서 내용을 음성으로 읽어주기
            opt_text = "콜라 추가" if slots["opt"] == "콜라 추가" else "추가 옵션 없이"
            return f"주문 내용 확인해드릴게요. {slots['brand']} {slots['type']} {qty}개, {opt_text}, 마포구 성산동 우리 집으로 배달, 만나서 결제, 총 {total_price:,}원입니다. 맞으면 주문이라고 말해주세요."
        elif match_type == "no":
            return "지금은 주소 변경이 안 돼요. 등록 주소로 보낼까요?"
        return "등록된 주소로 보낼까요?"

    elif step == "ASK_CONFIRM":
        if match_type == "confirm" or match_type == "yes":
            slots["done"] = True
            st.session_state.step = "DONE"
            return f"주문 완료됐습니다! {slots['brand']} {slots['type']} {slots.get('qty', 1)}개, 총 {slots['price']:,}원, 곧 배달됩니다. 맛있게 드세요!"
        elif match_type == "cancel" or match_type == "no":
            st.session_state.step = "ASK_CATEGORY"
            st.session_state.slots = {}
            return "주문을 취소했습니다. 다시 주문하시려면 말씀해주세요. 뭐 드시겠어요?"
        return "주문하시려면 주문이라고 말해주세요. 취소하려면 취소라고 말해주세요."

    return "다시 말씀해주세요."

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
    st.session_state.waiting_for_speech = False
    st.session_state.component_key = 0

# =========================
# 스타일
# =========================
st.markdown("""
<style>
    .block-container { padding-top: 2rem; }
    h1 { text-align: center; margin-bottom: 0.5rem; }
    .subtitle { text-align: center; color: #666; margin-bottom: 1.5rem; font-size: 1.1rem; }

    .chat-container {
        max-height: 400px;
        overflow-y: auto;
        padding: 10px;
        margin-bottom: 20px;
    }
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
    .receipt h3 { margin-bottom: 15px; }
    .receipt p { margin: 8px 0; font-size: 1.1rem; }
    .price { color: #FF6B35; font-size: 1.8rem; font-weight: bold; margin-top: 15px; }

    /* 버튼 스타일 */
    .stButton > button {
        font-size: 1.2rem;
        padding: 15px 30px;
        border-radius: 12px;
    }
</style>
""", unsafe_allow_html=True)

# =========================
# TTS + STT 통합 컴포넌트
# =========================
def voice_component(tts_text=None, listen_after=True, key=0):
    """
    Web Speech API 기반 음성 컴포넌트

    1. tts_text가 있으면 먼저 TTS로 말함
    2. listen_after=True면 TTS 후 STT 시작
    3. STT 결과는 Streamlit form에 자동 입력
    """
    tts_json = json.dumps(tts_text, ensure_ascii=False) if tts_text else "null"

    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <style>
            * {{ margin: 0; padding: 0; box-sizing: border-box; }}
            body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }}
            .container {{ padding: 15px; }}
            #status {{
                padding: 20px;
                border-radius: 15px;
                text-align: center;
                font-size: 1.25rem;
                font-weight: 600;
                margin-bottom: 12px;
                transition: all 0.3s;
            }}
            .speaking {{
                background: linear-gradient(135deg, #ff9a56, #ff6b35);
                color: white;
            }}
            .listening {{
                background: linear-gradient(135deg, #667eea, #764ba2);
                color: white;
                animation: pulse 1.2s infinite;
            }}
            .done {{
                background: #4caf50;
                color: white;
            }}
            .waiting {{
                background: #f0f0f0;
                color: #666;
            }}
            .error {{
                background: #ffebee;
                color: #c62828;
            }}
            @keyframes pulse {{
                0%, 100% {{ transform: scale(1); }}
                50% {{ transform: scale(1.02); }}
            }}
            #result {{
                padding: 12px 15px;
                background: #fafafa;
                border-radius: 10px;
                min-height: 45px;
                font-size: 1.1rem;
                border: 1px solid #e0e0e0;
            }}
            #result.active {{
                border-color: #667eea;
                background: #f5f3ff;
            }}
            #hint {{
                text-align: center;
                color: #888;
                font-size: 0.95rem;
                margin-top: 10px;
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
            let retryCount = 0;
            const MAX_RETRIES = 2;

            function setStatus(text, type) {{
                statusEl.textContent = text;
                statusEl.className = type;
                resultEl.className = (type === 'listening') ? 'active' : '';
            }}

            function submitToStreamlit(text) {{
                try {{
                    // 방법 1: parent document의 텍스트 입력 필드에 직접 값 설정 후 submit
                    const parentDoc = window.parent.document;

                    // Streamlit의 텍스트 입력 찾기
                    const textInput = parentDoc.querySelector('input[data-testid="stTextInput"]')
                                   || parentDoc.querySelector('input[type="text"]');

                    if (textInput) {{
                        // React의 value setter를 우회하여 값 설정
                        const nativeInputValueSetter = Object.getOwnPropertyDescriptor(
                            window.HTMLInputElement.prototype, 'value'
                        ).set;
                        nativeInputValueSetter.call(textInput, text);

                        // input 이벤트 발생시켜 React가 인식하도록
                        const inputEvent = new Event('input', {{ bubbles: true }});
                        textInput.dispatchEvent(inputEvent);

                        // form submit 버튼 클릭
                        setTimeout(() => {{
                            const submitBtn = parentDoc.querySelector('button[kind="secondaryFormSubmit"]')
                                           || parentDoc.querySelector('form button[type="submit"]')
                                           || parentDoc.querySelector('button[data-testid="stFormSubmitButton"]');
                            if (submitBtn) {{
                                submitBtn.click();
                            }}
                        }}, 100);
                        return true;
                    }}

                    // 방법 2: URL 파라미터로 전달 (fallback)
                    const url = new URL(window.parent.location.href);
                    url.searchParams.set('speech_result', encodeURIComponent(text));
                    url.searchParams.set('_ts', Date.now());
                    window.parent.location.href = url.toString();
                }} catch(e) {{
                    console.error('Submit error:', e);
                    // 최후의 방법: alert로 결과 표시
                    alert('인식 결과: ' + text + '\\n아래 입력창에 직접 입력해주세요.');
                }}
                return true;
            }}

            function startSTT() {{
                if (!SpeechRecognition) {{
                    setStatus('브라우저가 음성 인식을 지원하지 않습니다', 'error');
                    hintEl.textContent = 'Chrome 브라우저를 사용해주세요';
                    return;
                }}

                recognition = new SpeechRecognition();
                recognition.lang = 'ko-KR';
                recognition.continuous = false;
                recognition.interimResults = true;
                recognition.maxAlternatives = 1;

                recognition.onstart = () => {{
                    setStatus('🎤 듣고 있어요... 말씀하세요!', 'listening');
                    hintEl.textContent = '말이 끝나면 자동으로 인식됩니다';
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
                    resultEl.innerHTML = finalText + '<span style="color:#999">' + interim + '</span>';

                    // 침묵 타이머 리셋
                    if (silenceTimer) clearTimeout(silenceTimer);
                    silenceTimer = setTimeout(() => {{
                        if (recognition) recognition.stop();
                    }}, 2000);
                }};

                recognition.onend = () => {{
                    if (silenceTimer) clearTimeout(silenceTimer);

                    const result = finalText.trim();
                    if (result) {{
                        setStatus('✓ 인식 완료', 'done');
                        resultEl.innerHTML = result;
                        hintEl.textContent = '처리 중...';
                        setTimeout(() => submitToStreamlit(result), 200);
                    }} else {{
                        retryCount++;
                        if (retryCount < MAX_RETRIES) {{
                            setStatus('다시 말씀해주세요', 'waiting');
                            hintEl.textContent = '음성이 잘 안 들렸어요';
                            setTimeout(() => startSTT(), 600);
                        }} else {{
                            setStatus('음성 인식 실패', 'error');
                            hintEl.textContent = '아래 텍스트로 입력해주세요';
                        }}
                    }}
                }};

                recognition.onerror = (event) => {{
                    console.log('STT error:', event.error);
                    if (event.error === 'no-speech') {{
                        retryCount++;
                        if (retryCount < MAX_RETRIES) {{
                            setTimeout(() => startSTT(), 400);
                        }} else {{
                            setStatus('음성이 감지되지 않았어요', 'error');
                            hintEl.textContent = '텍스트로 입력해주세요';
                        }}
                    }} else if (event.error === 'not-allowed') {{
                        setStatus('마이크 권한이 필요합니다', 'error');
                        hintEl.textContent = '브라우저에서 마이크를 허용해주세요';
                    }}
                }};

                recognition.start();
            }}

            function speak(text, callback) {{
                setStatus('🔊 AI가 말하는 중...', 'speaking');
                resultEl.innerHTML = '';
                hintEl.textContent = '';

                window.speechSynthesis.cancel();

                const utter = new SpeechSynthesisUtterance(text);
                utter.lang = 'ko-KR';
                utter.rate = 0.95;
                utter.pitch = 1.0;

                utter.onend = () => {{
                    setStatus('말하기 완료', 'waiting');
                    if (callback) callback();
                }};

                utter.onerror = (e) => {{
                    console.error('TTS error:', e);
                    if (callback) callback();
                }};

                setTimeout(() => window.speechSynthesis.speak(utter), 100);
            }}

            // 실행
            setTimeout(() => {{
                if (ttsText) {{
                    speak(ttsText, () => {{
                        if (listenAfter) {{
                            setTimeout(() => startSTT(), 500);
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

    components.html(html, height=180)

# =========================
# 메인 UI
# =========================
st.title("🎤 소리식탁")
st.markdown('<p class="subtitle">음성으로 편하게 주문하세요</p>', unsafe_allow_html=True)

# URL 파라미터 체크 (음성 결과 fallback)
if "speech_result" in st.query_params:
    import urllib.parse
    speech = urllib.parse.unquote(st.query_params.get("speech_result", ""))
    if speech and speech != st.session_state.get("_last_speech"):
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
    st.markdown("""
    <div style="text-align: center; padding: 30px 0;">
        <p style="font-size: 1.2rem; color: #555; margin-bottom: 20px;">
            버튼을 누르면 AI가 먼저 인사합니다.<br>
            이후 <b>자동으로 음성 인식</b>이 시작돼요.
        </p>
    </div>
    """, unsafe_allow_html=True)

    if st.button("🎤 시작하기", use_container_width=True, type="primary"):
        st.session_state.started = True
        first_msg = "안녕하세요! 소리식탁입니다. 오늘 뭐 드시겠어요?"
        st.session_state.messages.append({"role": "assistant", "content": first_msg})
        st.session_state.pending_tts = first_msg
        st.session_state.component_key += 1
        st.rerun()

    st.stop()

# 대화 기록 표시
st.markdown('<div class="chat-container">', unsafe_allow_html=True)
for msg in st.session_state.messages:
    if msg["role"] == "assistant":
        st.markdown(f'<div class="msg-ai">{msg["content"]}</div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="msg-user">{msg["content"]}</div>', unsafe_allow_html=True)
st.markdown('</div>', unsafe_allow_html=True)

# 영수증 표시
if st.session_state.step in ["ASK_CONFIRM", "DONE"]:
    s = st.session_state.slots
    if s.get("cat") and s.get("type") and s.get("brand"):
        qty = s.get("qty", 1)
        price = s.get("price", MENU_DB[s["cat"]][s["type"]] * qty)
        st.markdown(f"""
        <div class="receipt">
            <h3>🧾 주문서</h3>
            <p><b>메뉴:</b> {s['brand']} {s['type']}</p>
            <p><b>수량:</b> {qty}개</p>
            <p><b>옵션:</b> {s.get('opt', '없음')}</p>
            <p><b>주소:</b> 우리 집 (마포구 성산동 ***)</p>
            <p><b>결제:</b> 만나서 결제</p>
            <p class="price">총 {price:,}원</p>
        </div>
        """, unsafe_allow_html=True)

# 음성 컴포넌트
if st.session_state.pending_tts:
    # DONE 상태면 듣기 없이 TTS만
    listen_after = st.session_state.step != "DONE"
    voice_component(
        tts_text=st.session_state.pending_tts,
        listen_after=listen_after,
        key=st.session_state.component_key
    )
    st.session_state.pending_tts = None

# 완료 화면
if st.session_state.step == "DONE":
    st.balloons()
    st.success("주문이 완료되었습니다!")
    if st.button("🏠 새 주문하기", use_container_width=True):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()
    st.stop()

# 컨트롤 버튼
col1, col2 = st.columns([3, 1])
with col1:
    if st.button("🎤 다시 듣기", use_container_width=True):
        st.session_state.component_key += 1
        # 현재 단계의 질문 다시 말하기
        if st.session_state.messages:
            last_ai = [m for m in st.session_state.messages if m["role"] == "assistant"]
            if last_ai:
                st.session_state.pending_tts = last_ai[-1]["content"]
        st.rerun()
with col2:
    if st.button("🔄 처음"):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()

# 텍스트 입력 (백업)
st.markdown("---")
st.caption("음성이 안 되면 아래에 직접 입력하세요")

with st.form("voice_form", clear_on_submit=True):
    user_input = st.text_input(
        "입력",
        placeholder="음성 결과 또는 직접 입력 (예: 치킨, 양념, BBQ)",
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
