import streamlit as st
import streamlit.components.v1 as components
from streamlit_webrtc import webrtc_streamer, WebRtcMode, AudioProcessorBase
import av
import numpy as np
import soundfile as sf
from io import BytesIO
import time
import json
import re
import queue
import webrtcvad
from openai import OpenAI

# =========================
# 기본 설정
# =========================
st.set_page_config(page_title="소리식탁", page_icon="🎤", layout="centered")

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

st.markdown("""
<style>
  .receipt { background: white; padding: 20px; border: 3px solid #FF6B35; border-radius: 15px; margin: 20px 0; }
  .status { padding: 10px 14px; border-radius: 12px; margin-top: 10px; font-weight: 700; }
  .on { background: #1f2937; color: #fff; border: 1px solid #374151; }
  .off { background: #111827; color: #9ca3af; border: 1px solid #374151; }
</style>
""", unsafe_allow_html=True)

# =========================
# OpenAI Client
# =========================
@st.cache_resource
def get_client():
    api_key = st.secrets.get("OPENAI_API_KEY")
    if not api_key:
        st.error("OPENAI_API_KEY가 secrets.toml에 없습니다.")
        return None
    return OpenAI(api_key=api_key)

# =========================
# 브라우저 TTS
# =========================
def speak(text: str):
    safe_text = json.dumps(text.replace("\n", " "))
    components.html(f"""
    <script>
      try {{
        const t = {safe_text};
        const run = () => {{
          window.speechSynthesis.cancel();
          window.speechSynthesis.resume();
          const msg = new SpeechSynthesisUtterance(t);
          msg.lang = 'ko-KR';
          msg.rate = 0.95;
          window.speechSynthesis.speak(msg);
        }};
        setTimeout(run, 150);
      }} catch(e) {{}}
    </script>
    """, height=0)

# =========================
# STT (OpenAI)
# =========================
STEP_PROMPTS = {
    "ASK_CATEGORY": "치킨 피자 중식",
    "ASK_TYPE": "후라이드 양념 간장 콤비네이션 불고기 페퍼로니 짜장면 짬뽕 탕수육",
    "ASK_BRAND": "BBQ 교촌 BHC 도미노 피자헛 파파존스 홍콩반점 아주반점 동네중국집 아무거나",
    "ASK_OPTION": "네 아니요 콜라 추가 빼줘 필요없어",
    "ASK_ADDRESS": "네 아니요 맞아 보내줘",
    "ASK_CONFIRM": "주문해줘 주문확정 결제해줘",
}

STT_CORRECTIONS = {
    "비비큐": "BBQ", "바비큐": "BBQ", "비비규": "BBQ",
    "고촌": "교촌", "굣촌": "교촌",
    "비에이치씨": "BHC", "비에치씨": "BHC",
    "프라이드": "후라이드", "후라이": "후라이드", "푸라이드": "후라이드",
    "양녕": "양념", "얌념": "양념",
    "자장면": "짜장면", "짜장": "짜장면", "자장": "짜장면",
    "짬봉": "짬뽕", "짬뿡": "짬뽕",
    "탕슉": "탕수육",
    "내": "네", "넹": "네", "넵": "네",
}

def correct_stt_result(text: str) -> str:
    out = text
    for wrong, right in STT_CORRECTIONS.items():
        out = re.sub(re.escape(wrong), right, out, flags=re.IGNORECASE)
    return out

def transcribe_wav_bytes(wav_bytes: bytes, step: str) -> str:
    client = get_client()
    if not client:
        return ""
    prompt = STEP_PROMPTS.get(step, "")

    bio = BytesIO(wav_bytes)
    bio.name = "speech.wav"

    for model in ["gpt-4o-mini-transcribe", "whisper-1"]:
        try:
            result = client.audio.transcriptions.create(
                model=model,
                file=bio,
                language="ko",
                prompt=prompt,
                response_format="text",
                temperature=0.0,
            )
            text = (getattr(result, "text", result) or "").strip()
            text = re.sub(r"[^가-힣a-zA-Z0-9\s]", "", text).strip()
            return correct_stt_result(text)
        except Exception:
            bio.seek(0)

    return ""

def is_garbage_stt(text: str) -> bool:
    if not text:
        return True
    t = text.strip()
    if len(t) > 120:
        return True
    hangul = len(re.findall(r"[가-힣]", t))
    return hangul == 0

# =========================
# 슬롯 추출(중요)
# =========================
ALIASES_CAT = {
    "치킨": ["치킨", "닭", "통닭", "chicken"],
    "피자": ["피자", "pizza", "피쟈"],
    "중식": ["중식", "중국", "짜장", "짜장면", "짬뽕", "탕수육", "자장", "자장면"],
}

ALIASES_TYPE = {
    "후라이드": ["후라이드", "후라이", "프라이드", "푸라이드"],
    "양념": ["양념", "양녕", "얌념"],
    "간장": ["간장"],
    "콤비네이션": ["콤비네이션", "콤비"],
    "불고기": ["불고기"],
    "페퍼로니": ["페퍼로니", "페페로니"],
    "짜장면": ["짜장면", "자장면", "짜장", "자장"],
    "짬뽕": ["짬뽕", "짬봉", "짬뿡"],
    "탕수육": ["탕수육", "탕슉", "탕수"],
}

ALIASES_BRAND = {
    "BBQ": ["bbq", "비비큐", "바비큐"],
    "교촌": ["교촌", "굣촌", "고촌"],
    "BHC": ["bhc", "비에이치씨", "비에치씨", "뿌링클"],
    "도미노": ["도미노", "도미노피자"],
    "피자헛": ["피자헛"],
    "파파존스": ["파파존스"],
    "홍콩반점": ["홍콩반점", "홍콩"],
    "아주반점": ["아주반점", "아주"],
    "동네중국집": ["동네중국집", "동네중식"],
}

YES_WORDS = ["네", "응", "그래", "예", "좋아", "ok", "yes", "맞아", "보내"]
NO_WORDS = ["아니", "아니요", "됐", "괜찮", "필요없", "빼", "안", "no", "노"]

def normalize(text: str) -> str:
    return text.replace(" ", "").lower()

def extract_slots(utt: str, slots: dict) -> dict:
    """사용자 발화에서 cat/type/brand/yesno/confirm 같은 정보를 최대한 뽑아서 채움"""
    txt = normalize(utt)

    # category
    if not slots.get("cat"):
        for cat, ws in ALIASES_CAT.items():
            if any(w in txt for w in ws):
                slots["cat"] = cat
                break

    # type (cat이 있어야 menu 범위를 좁힐 수 있음)
    if slots.get("cat") and not slots.get("type"):
        possible = MENU_DB[slots["cat"]].keys()
        for t in possible:
            aliases = ALIASES_TYPE.get(t, [t])
            if any(a.replace(" ", "").lower() in txt for a in aliases):
                slots["type"] = t
                break

    # brand (cat이 있으면 그 cat 브랜드만 우선)
    if slots.get("cat") and not slots.get("brand"):
        candidates = set(BRANDS[slots["cat"]])
        for b in candidates:
            aliases = ALIASES_BRAND.get(b, [b])
            if any(a.replace(" ", "").lower() in txt for a in aliases):
                slots["brand"] = b
                break
        if ("아무" in txt or "상관" in txt) and not slots.get("brand"):
            slots["brand"] = BRANDS[slots["cat"]][0]

    # option yes/no
    if any(w in txt for w in YES_WORDS):
        slots["_yes"] = True
    if any(w in txt for w in NO_WORDS):
        slots["_no"] = True

    # confirm
    if any(w in txt for w in ["주문해줘", "주문확정", "결제해줘"]):
        slots["_confirm"] = True

    return slots

# =========================
# 다음 질문 생성(중요)
# =========================
def calc_price(slots: dict) -> int:
    base = MENU_DB[slots["cat"]][slots["type"]]
    if slots.get("opt") == "콜라 추가":
        return base + 2000
    return base

def next_prompt(slots: dict) -> tuple[str, str]:
    """
    slots 상태에 따라:
    - (assistant_text, next_step_key) 반환
    next_step_key는 STT prompt step(ASK_*)에 사용
    """
    # 완료 단계
    if slots.get("done"):
        return ("✅ 주문이 완료되었습니다! 맛있게 드세요!", "ASK_CONFIRM")

    # 1) 카테고리
    if not slots.get("cat"):
        return ("오늘 뭐 드시겠어요? 치킨, 피자, 중식 중에 말씀해 주세요.", "ASK_CATEGORY")

    # 2) 타입
    if not slots.get("type"):
        items = ", ".join(MENU_DB[slots["cat"]].keys())
        return (f"{slots['cat']} 좋아요! {items} 중에 뭐 드실래요?", "ASK_TYPE")

    # 3) 브랜드
    if not slots.get("brand"):
        brands = ", ".join(BRANDS[slots["cat"]])
        return (f"{slots['type']} 좋네요. 근처 브랜드는 {brands}예요. 어디로 할까요? (아무거나도 가능)", "ASK_BRAND")

    # 4) 옵션(콜라)
    if not slots.get("opt"):
        return (f"{slots['brand']}로 진행할게요! 콜라 2천원 추가할까요? (네/아니요)", "ASK_OPTION")

    # 5) 주소 확인
    if not slots.get("addr_ok"):
        return ("배달은 등록된 우리 집(마포구 성산동 ***)으로 보내드릴까요? (네/아니요)", "ASK_ADDRESS")

    # 6) 최종 확인
    if not slots.get("confirm"):
        slots["price"] = calc_price(slots)
        return ("주문서 확인해주세요! 맞으면 '주문해줘'라고 말해 주세요.", "ASK_CONFIRM")

    # confirm == True
    slots["done"] = True
    return ("✅ 주문이 완료되었습니다! 맛있게 드세요!", "ASK_CONFIRM")

def handle_user_utterance(utt: str):
    slots = st.session_state.slots
    slots = extract_slots(utt, slots)

    step = st.session_state.step

    # step별로 yes/no를 적용해서 slots를 확정
    if step == "ASK_OPTION":
        if slots.get("_yes") and not slots.get("opt"):
            slots["opt"] = "콜라 추가"
        elif slots.get("_no") and not slots.get("opt"):
            slots["opt"] = "음료 없음"

        # yes/no 못 알아들었으면 다시 질문
        if not slots.get("opt"):
            st.session_state.step = "ASK_OPTION"
            return "콜라 추가할까요? 네 또는 아니요로 말해 주세요."

    if step == "ASK_ADDRESS":
        if slots.get("_yes"):
            slots["addr_ok"] = True
        elif slots.get("_no"):
            # 주소 변경은 아직 없으니 설득
            st.session_state.step = "ASK_ADDRESS"
            return "지금은 주소 변경 기능이 없어요. 등록 주소로 진행하려면 '네'라고 말해 주세요."

        if not slots.get("addr_ok"):
            st.session_state.step = "ASK_ADDRESS"
            return "등록된 주소로 보낼까요? 네 또는 아니요로 말해 주세요."

    if step == "ASK_CONFIRM":
        if slots.get("_confirm"):
            slots["confirm"] = True
        if not slots.get("confirm"):
            st.session_state.step = "ASK_CONFIRM"
            return "주문하려면 '주문해줘' 또는 '주문확정'이라고 말해 주세요."

    st.session_state.slots = slots
    assistant_text, next_step = next_prompt(slots)
    st.session_state.step = next_step
    return assistant_text

# =========================
# VAD + WebRTC (원샷)
# =========================
SAMPLE_RATE = 16000
VAD_MODE = 2
SILENCE_SEC_TO_END = 0.8
MIN_SPEECH_SEC = 0.25

def to_wav_bytes(pcm16_bytes: bytes) -> bytes:
    audio = np.frombuffer(pcm16_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    bio = BytesIO()
    sf.write(bio, audio, SAMPLE_RATE, format="WAV", subtype="PCM_16")
    return bio.getvalue()

class OneShotVADProcessor(AudioProcessorBase):
    def __init__(self):
        self.vad = webrtcvad.Vad(VAD_MODE)
        self.q = queue.Queue()
        self.speech_started = False
        self.last_voice_ts = 0.0
        self.buf = bytearray()
        self.resampler = av.audio.resampler.AudioResampler(
            format="s16",
            layout="mono",
            rate=SAMPLE_RATE,
        )

    def recv(self, frame: av.AudioFrame) -> av.AudioFrame:
        if not st.session_state.get("listening", False):
            return frame

        if time.time() < st.session_state.get("mic_block_until", 0.0):
            return frame

        f2 = self.resampler.resample(frame)
        if f2 is None:
            return frame
        if isinstance(f2, list):
            if not f2:
                return frame
            f2 = f2[0]

        pcm = f2.to_ndarray()
        if pcm.ndim > 1:
            pcm = pcm.reshape(-1)
        pcm_bytes = pcm.tobytes()

        now = time.time()
        step = 640  # 20ms @ 16kHz, s16

        for i in range(0, len(pcm_bytes) - step + 1, step):
            fr20 = pcm_bytes[i:i+step]
            voiced = self.vad.is_speech(fr20, SAMPLE_RATE)
            if voiced:
                self.speech_started = True
                self.last_voice_ts = now
            if self.speech_started:
                self.buf.extend(fr20)

        if self.speech_started and (now - self.last_voice_ts) > SILENCE_SEC_TO_END:
            dur_sec = len(self.buf) / (SAMPLE_RATE * 2)
            pcm_out = bytes(self.buf)
            self.buf = bytearray()
            self.speech_started = False
            self.last_voice_ts = 0.0

            if dur_sec >= MIN_SPEECH_SEC:
                self.q.put(pcm_out)
            else:
                self.q.put(b"__TOO_SHORT__")

        return frame

# =========================
# 상태 초기화
# =========================
if "started" not in st.session_state:
    st.session_state.started = False
    st.session_state.messages = []
    st.session_state.listening = False
    st.session_state.mic_block_until = 0.0
    st.session_state.step = "ASK_CATEGORY"
    st.session_state.slots = {
        "cat": "", "type": "", "brand": "",
        "opt": "", "addr_ok": False,
        "confirm": False, "done": False, "price": 0
    }
    st.session_state.should_speak = None

# =========================
# UI
# =========================
st.title("🎤 소리식탁 (턴 기반 음성 대화)")

# 시작 버튼
if not st.session_state.started:
    if st.button("🎤 시작하기", use_container_width=True, type="primary"):
        st.session_state.started = True
        first = "안녕하세요! 소리식탁입니다. 오늘 뭐 드시겠어요? 치킨, 피자, 중식 중에 말씀해 주세요."
        st.session_state.messages.append({"role": "assistant", "content": first})
        st.session_state.should_speak = first
        st.rerun()
    st.stop()

# WebRTC 항상 ON
webrtc_ctx = webrtc_streamer(
    key="voice",
    mode=WebRtcMode.SENDONLY,
    media_stream_constraints={"audio": True, "video": False},
    audio_processor_factory=OneShotVADProcessor,
    async_processing=True,
    desired_playing_state=True,  # 자동 START
)

# 상태 표시(중요: 사용자가 지금 뭘 해야 하는지 보이게)
status_cls = "on" if st.session_state.listening else "off"
status_txt = "🎙️ 듣는 중… (말 끝나면 자동 전송)" if st.session_state.listening else "대기 (AI가 질문하면 말해줘)"
st.markdown(f'<div class="status {status_cls}">{status_txt}</div>', unsafe_allow_html=True)

# 대화 출력
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# 영수증 출력
if st.session_state.step == "ASK_CONFIRM" and st.session_state.slots.get("brand"):
    s = st.session_state.slots
    price = calc_price(s) if (s.get("cat") and s.get("type")) else 0
    st.markdown(f"""
    <div class="receipt">
        <h3>🧾 주문서</h3>
        <p><b>메뉴:</b> {s['brand']} {s['type']}</p>
        <p><b>옵션:</b> {s['opt']}</p>
        <p><b>주소:</b> 우리 집 (마포구 성산동 ***)</p>
        <p><b>결제:</b> 만나서 결제</p>
        <h2 style="color: #FF6B35;">총 {price:,}원</h2>
    </div>
    """, unsafe_allow_html=True)

# AI가 말할 게 있으면 말하고 → 그 직후 자동 듣기 ON
if st.session_state.should_speak:
    msg = st.session_state.should_speak
    speak(msg)
    lock_sec = min(5.5, 1.4 + len(msg) * 0.05)
    st.session_state.mic_block_until = time.time() + lock_sec
    st.session_state.should_speak = None

    # 자동 청취 시작
    st.session_state.listening = True

# 취소 버튼
if st.button("🛑 취소(듣기 중단)", use_container_width=True):
    st.session_state.listening = False
    st.rerun()

# 큐 폴링: 발화 종료되면 STT → 응답 생성 → AI 말하기 예약
if webrtc_ctx and webrtc_ctx.audio_processor:
    ap = webrtc_ctx.audio_processor

    try:
        item = ap.q.get_nowait()
    except queue.Empty:
        item = None

    if item is not None:
        st.session_state.listening = False

        if item == b"__TOO_SHORT__":
            err = "너무 짧게 들렸어요. 한 번만 더 또박또박 말해 주세요."
            st.session_state.messages.append({"role": "assistant", "content": err})
            st.session_state.should_speak = err
            st.rerun()

        wav_bytes = to_wav_bytes(item)
        with st.spinner("🎧 인식 중..."):
            user_text = transcribe_wav_bytes(wav_bytes, st.session_state.step)

        if is_garbage_stt(user_text):
            err = "잘 못 들었어요. 2~4단어로 짧게 다시 말해 주세요. (예: '치킨', '양념', 'BBQ')"
            st.session_state.messages.append({"role": "assistant", "content": err})
            st.session_state.should_speak = err
            st.rerun()

        st.session_state.messages.append({"role": "user", "content": user_text})

        assistant_text = handle_user_utterance(user_text)
        st.session_state.messages.append({"role": "assistant", "content": assistant_text})
        st.session_state.should_speak = assistant_text

        st.rerun()

# 텍스트 백업
st.markdown("---")
with st.form("text_form", clear_on_submit=True):
    t = st.text_input("텍스트로도 가능", placeholder="예: 치킨 / 양념 / BBQ / 아니요 / 네 / 주문해줘", label_visibility="collapsed")
    ok = st.form_submit_button("전송", use_container_width=True)

if ok and t:
    st.session_state.messages.append({"role": "user", "content": t})
    assistant_text = handle_user_utterance(t)
    st.session_state.messages.append({"role": "assistant", "content": assistant_text})
    st.session_state.should_speak = assistant_text
    st.rerun()
