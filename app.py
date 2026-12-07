"""Startup Idea Advisor.

A Streamlit app that lets a user discuss a business idea with Gemini over
several turns, optionally fact-check or scan the last answer, and export the
conversation. Uses the Gemini Developer API when GEMINI_API_KEY is set,
otherwise Vertex AI. Hosted on Streamlit Community Cloud.
"""

import json
import os
import re
import uuid

import streamlit as st
from google import genai
from google.genai import types

st.set_page_config(page_title="Startup Idea Advisor", layout="centered")

"""Startup Idea Advisor.

A Streamlit app that lets a user discuss a business idea with Gemini over
several turns, optionally fact-check or scan the last answer, and export the
conversation. Uses the Gemini Developer API when GEMINI_API_KEY is set,
otherwise Vertex AI. Hosted on Streamlit Community Cloud.
"""

import json
import os
import re
import uuid

import streamlit as st
from google import genai
from google.genai import types

st.set_page_config(page_title="Startup Idea Advisor", layout="centered")

MODELS = [m.strip() for m in os.environ.get("GEMINI_MODELS", "gemini-3.5-flash-lite").split(",") if m.strip()]
LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
MAX_PROMPT_CHARS = 4000
MAX_USER_TURNS = 20
SAVE_HISTORY = os.environ.get("SAVE_HISTORY", "false").lower() == "true"

SYSTEM_PROMPT = (
    "You are a business strategy assistant. Help the user develop a business "
    "idea, analyse its risks, and plan a step-by-step product roadmap. Be "
    "concrete and structured. State assumptions clearly, and say when you are "
    "unsure instead of inventing numbers or sources."
)

TEMPLATES = {
    "Growth Strategy": "Provide a go-to-market and growth strategy for an AI-powered SaaS startup.",
    "Risk Assessment": "Analyse the top 5 technical and market risks of launching an automated business analytics platform.",
    "Product Roadmap": "Draft a 3-phase product roadmap for a GenAI workflow optimisation tool.",
}

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d[\s-]?){10,13}(?!\d)")


@st.cache_resource
def get_client() -> genai.Client:
    """Use Gemini Developer API if GEMINI_API_KEY is set, otherwise fall back to Vertex AI."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        try:
            api_key = st.secrets.get("GEMINI_API_KEY")
        except Exception:
            api_key = None
            
    if api_key:
        return genai.Client(api_key=api_key)

    project = os.environ.get("GOOGLE_CLOUD_PROJECT")
    if not project:
        import google.auth

        try:
            _, project = google.auth.default()
        except Exception:
            project = None
            
    if not project:
        raise RuntimeError(
            "No Gemini API key found. Set GEMINI_API_KEY in the app's secrets "
            "(Streamlit) or as an environment variable, or configure a Google "
            "Cloud project for Vertex AI."
        )
    return genai.Client(vertexai=True, project=project, location=LOCATION)


@st.cache_resource
def get_firestore():
    """Firestore client, created only when history saving is enabled."""
    import firebase_admin
    from firebase_admin import credentials, firestore

    if not firebase_admin._apps:
        cred = credentials.Certificate(dict(st.secrets["firebase"]))
        firebase_admin.initialize_app(cred)
    return firestore.client()


def mask_contact_details(text: str) -> str:
    """Deterministic masking of emails and phone numbers (regex, not AI)."""
    text = EMAIL_RE.sub("[EMAIL]", text)
    return PHONE_RE.sub("[PHONE]", text)


def to_contents(messages):
    return [
        types.Content(role=m["role"], parts=[types.Part(text=m["text"])])
        for m in messages
    ]


def generate_reply(model: str, messages) -> str:
    response = get_client().models.generate_content(
        model=model,
        contents=to_contents(messages),
        config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
    )
    return response.text or ""


def analyse(model: str, instruction: str, text: str) -> dict:
    """Ask Gemini for a JSON analysis of `text`. Returns a dict or {'raw': ...}."""
    prompt = f"{instruction}\n\nReturn only valid JSON.\n\nText:\n\"\"\"\n{text}\n\"\"\""
    response = get_client().models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    try:
        return json.loads(response.text)
    except (TypeError, json.JSONDecodeError):
        return {"raw": response.text}


def save_conversation(session_id: str, model: str, messages) -> None:
    db = get_firestore()
    db.collection("idea_advisor_sessions").document(session_id).set(
        {"session_id": session_id, "model": model, "messages": messages}
    )


def export_text(messages) -> str:
    lines = []
    for m in messages:
        speaker = "You" if m["role"] == "user" else "Assistant"
        lines.append(f"{speaker}:\n{m['text']}\n")
    return "\n".join(lines)


# ---------------------------------------------------------------- state
if "messages" not in st.session_state:
    st.session_state.messages = []
    st.session_state.session_id = uuid.uuid4().hex
    st.session_state.analysis = None
    st.session_state.pending = None

# -------------------------------------------------------------- sidebar
st.sidebar.header("Configuration")
model_choice = (
    st.sidebar.selectbox("Gemini model", MODELS)
    if len(MODELS) > 1
    else MODELS[0]
)
if len(MODELS) == 1:
    st.sidebar.caption(f"Model: {model_choice}")
mask_input = st.sidebar.checkbox(
    "Mask emails and phone numbers before sending",
    value=True,
    help="Regex-based. It does not catch names or addresses.",
)

st.sidebar.markdown("---")
st.sidebar.subheader("Prompt templates")
for label, text in TEMPLATES.items():
    if st.sidebar.button(label):
        st.session_state.pending = text

st.sidebar.markdown("---")
if st.sidebar.button("Start new conversation"):
    st.session_state.messages = []
    st.session_state.analysis = None
    st.session_state.session_id = uuid.uuid4().hex
    st.rerun()

# ----------------------------------------------------------------- main
st.title("Startup Idea Advisor")
st.write(
    "Develop a business idea with Gemini: explore strategy, analyse risks and "
    "draft a roadmap. Answers are AI-generated and should be verified before "
    "you rely on them."
)
st.caption(
    "Do not enter confidential or personal information. On the free Gemini API "
    "tier, Google may use submitted content to improve its products."
)

for m in st.session_state.messages:
    with st.chat_message("user" if m["role"] == "user" else "assistant"):
        st.write(m["text"])

typed = st.chat_input("Describe your business idea or ask a follow-up question")
user_text = typed or st.session_state.pending
st.session_state.pending = None

if user_text:
    turns = sum(1 for m in st.session_state.messages if m["role"] == "user")
    if len(user_text) > MAX_PROMPT_CHARS:
        st.warning(f"Please keep each message under {MAX_PROMPT_CHARS} characters.")
    elif turns >= MAX_USER_TURNS:
        st.warning("Conversation limit reached. Start a new conversation from the sidebar.")
    else:
        if mask_input:
            user_text = mask_contact_details(user_text)
        st.session_state.messages.append({"role": "user", "text": user_text})
        st.session_state.analysis = None
        with st.chat_message("user"):
            st.write(user_text)
        with st.chat_message("assistant"):
            with st.spinner(f"Thinking with {model_choice}..."):
                try:
                    reply = generate_reply(model_choice, st.session_state.messages)
                    st.write(reply)
                    st.session_state.messages.append({"role": "model", "text": reply})
                except Exception as exc:
                    st.session_state.messages.pop()
                    st.error(f"The model request failed: {exc}")
                    
        if SAVE_HISTORY and st.session_state.messages and st.session_state.messages[-1]["role"] == "model":
            try:
                save_conversation(
                    st.session_state.session_id, model_choice, st.session_state.messages
                )
            except Exception as exc:
                st.caption(f"Could not save to Firestore: {exc}")

# -------------------------------------------------- tools on last answer
last = st.session_state.messages[-1] if st.session_state.messages else None
if last and last["role"] == "model":
    st.markdown("---")
    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("Fact-check last answer"):
            with st.spinner("Checking..."):
                try:
                    st.session_state.analysis = (
                        "Fact check",
                        analyse(
                            model_choice,
                            "List factual claims in the text that look unsupported or "
                            "possibly wrong. JSON keys: unsupported_claims (list of "
                            "strings), how_to_verify (list of strings).",
                            last["text"],
                        ),
                    )
                except Exception as exc:
                    st.error(f"Analysis failed: {exc}")
    with col2:
        if st.button("Scan for personal data"):
            with st.spinner("Scanning..."):
                try:
                    st.session_state.analysis = (
                        "Personal data scan",
                        analyse(
                            model_choice,
                            "Check the text for personal data (names, contact details, "
                            "addresses, IDs). JSON keys: pii_detected (boolean), "
                            "types_found (list of strings).",
                            last["text"],
                        ),
                    )
                except Exception as exc:
                    st.error(f"Analysis failed: {exc}")
    with col3:
        st.download_button(
            "Download conversation",
            data=export_text(st.session_state.messages),
            file_name="startup_idea_advisor_conversation.txt",
            mime="text/plain",
        )

    if st.session_state.analysis:
        title, result = st.session_state.analysis
        st.subheader(title)
        st.caption("Generated by an AI model. Treat it as a hint, not a verdict.")
        st.json(result)
LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
MAX_PROMPT_CHARS = 4000
MAX_USER_TURNS = 20
SAVE_HISTORY = os.environ.get("SAVE_HISTORY", "false").lower() == "true"

SYSTEM_PROMPT = (
    "You are a business strategy assistant. Help the user develop a business "
    "idea, analyse its risks, and plan a step-by-step product roadmap. Be "
    "concrete and structured. State assumptions clearly, and say when you are "
    "unsure instead of inventing numbers or sources."
)

TEMPLATES = {
    "Growth Strategy": "Provide a go-to-market and growth strategy for an AI-powered SaaS startup.",
    "Risk Assessment": "Analyse the top 5 technical and market risks of launching an automated business analytics platform.",
    "Product Roadmap": "Draft a 3-phase product roadmap for a GenAI workflow optimisation tool.",
}

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d[\s-]?){10,13}(?!\d)")


@st.cache_resource
def get_client() -> genai.Client:
    """Use Gemini Developer API if GEMINI_API_KEY is set, otherwise fall back to Vertex AI."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        try:
            api_key = st.secrets.get("GEMINI_API_KEY")
        except Exception:
            api_key = None
            
    if api_key:
        return genai.Client(api_key=api_key)

    project = os.environ.get("GOOGLE_CLOUD_PROJECT")
    if not project:
        import google.auth

        try:
            _, project = google.auth.default()
        except Exception:
            project = None
            
    if not project:
        raise RuntimeError(
            "No Gemini API key found. Set GEMINI_API_KEY in the app's secrets "
            "(Streamlit) or as an environment variable, or configure a Google "
            "Cloud project for Vertex AI."
        )
    return genai.Client(vertexai=True, project=project, location=LOCATION)


@st.cache_resource
def get_firestore():
    """Firestore client, created only when history saving is enabled."""
    import firebase_admin
    from firebase_admin import credentials, firestore

    if not firebase_admin._apps:
        cred = credentials.Certificate(dict(st.secrets["firebase"]))
        firebase_admin.initialize_app(cred)
    return firestore.client()


def mask_contact_details(text: str) -> str:
    """Deterministic masking of emails and phone numbers (regex, not AI)."""
    text = EMAIL_RE.sub("[EMAIL]", text)
    return PHONE_RE.sub("[PHONE]", text)


def to_contents(messages):
    return [
        types.Content(role=m["role"], parts=[types.Part(text=m["text"])])
        for m in messages
    ]


def generate_reply(model: str, messages) -> str:
    response = get_client().models.generate_content(
        model=model,
        contents=to_contents(messages),
        config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
    )
    return response.text or ""


def analyse(model: str, instruction: str, text: str) -> dict:
    """Ask Gemini for a JSON analysis of `text`. Returns a dict or {'raw': ...}."""
    prompt = f"{instruction}\n\nReturn only valid JSON.\n\nText:\n\"\"\"\n{text}\n\"\"\""
    response = get_client().models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    try:
        return json.loads(response.text)
    except (TypeError, json.JSONDecodeError):
        return {"raw": response.text}


def save_conversation(session_id: str, model: str, messages) -> None:
    db = get_firestore()
    db.collection("idea_advisor_sessions").document(session_id).set(
        {"session_id": session_id, "model": model, "messages": messages}
    )


def export_text(messages) -> str:
    lines = []
    for m in messages:
        speaker = "You" if m["role"] == "user" else "Assistant"
        lines.append(f"{speaker}:\n{m['text']}\n")
    return "\n".join(lines)


# ---------------------------------------------------------------- state
if "messages" not in st.session_state:
    st.session_state.messages = []
    st.session_state.session_id = uuid.uuid4().hex
    st.session_state.analysis = None
    st.session_state.pending = None

# -------------------------------------------------------------- sidebar
st.sidebar.header("Configuration")
model_choice = (
    st.sidebar.selectbox("Gemini model", MODELS)
    if len(MODELS) > 1
    else MODELS[0]
)
if len(MODELS) == 1:
    st.sidebar.caption(f"Model: {model_choice}")
mask_input = st.sidebar.checkbox(
    "Mask emails and phone numbers before sending",
    value=True,
    help="Regex-based. It does not catch names or addresses.",
)

st.sidebar.markdown("---")
st.sidebar.subheader("Prompt templates")
for label, text in TEMPLATES.items():
    if st.sidebar.button(label):
        st.session_state.pending = text

st.sidebar.markdown("---")
if st.sidebar.button("Start new conversation"):
    st.session_state.messages = []
    st.session_state.analysis = None
    st.session_state.session_id = uuid.uuid4().hex
    st.rerun()

# ----------------------------------------------------------------- main
st.title("Startup Idea Advisor")
st.write(
    "Develop a business idea with Gemini: explore strategy, analyse risks and "
    "draft a roadmap. Answers are AI-generated and should be verified before "
    "you rely on them."
)
st.caption(
    "Do not enter confidential or personal information. On the free Gemini API "
    "tier, Google may use submitted content to improve its products."
)

for m in st.session_state.messages:
    with st.chat_message("user" if m["role"] == "user" else "assistant"):
        st.write(m["text"])

typed = st.chat_input("Describe your business idea or ask a follow-up question")
user_text = typed or st.session_state.pending
st.session_state.pending = None

if user_text:
    turns = sum(1 for m in st.session_state.messages if m["role"] == "user")
    if len(user_text) > MAX_PROMPT_CHARS:
        st.warning(f"Please keep each message under {MAX_PROMPT_CHARS} characters.")
    elif turns >= MAX_USER_TURNS:
        st.warning("Conversation limit reached. Start a new conversation from the sidebar.")
    else:
        if mask_input:
            user_text = mask_contact_details(user_text)
        st.session_state.messages.append({"role": "user", "text": user_text})
        st.session_state.analysis = None
        with st.chat_message("user"):
            st.write(user_text)
        with st.chat_message("assistant"):
            with st.spinner(f"Thinking with {model_choice}..."):
                try:
                    reply = generate_reply(model_choice, st.session_state.messages)
                    st.write(reply)
                    st.session_state.messages.append({"role": "model", "text": reply})
                except Exception as exc:
                    st.session_state.messages.pop()
                    st.error(f"The model request failed: {exc}")
                    
        if SAVE_HISTORY and st.session_state.messages and st.session_state.messages[-1]["role"] == "model":
            try:
                save_conversation(
                    st.session_state.session_id, model_choice, st.session_state.messages
                )
            except Exception as exc:
                st.caption(f"Could not save to Firestore: {exc}")

# -------------------------------------------------- tools on last answer
last = st.session_state.messages[-1] if st.session_state.messages else None
if last and last["role"] == "model":
    st.markdown("---")
    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("Fact-check last answer"):
            with st.spinner("Checking..."):
                try:
                    st.session_state.analysis = (
                        "Fact check",
                        analyse(
                            model_choice,
                            "List factual claims in the text that look unsupported or "
                            "possibly wrong. JSON keys: unsupported_claims (list of "
                            "strings), how_to_verify (list of strings).",
                            last["text"],
                        ),
                    )
                except Exception as exc:
                    st.error(f"Analysis failed: {exc}")
    with col2:
        if st.button("Scan for personal data"):
            with st.spinner("Scanning..."):
                try:
                    st.session_state.analysis = (
                        "Personal data scan",
                        analyse(
                            model_choice,
                            "Check the text for personal data (names, contact details, "
                            "addresses, IDs). JSON keys: pii_detected (boolean), "
                            "types_found (list of strings).",
                            last["text"],
                        ),
                    )
                except Exception as exc:
                    st.error(f"Analysis failed: {exc}")
    with col3:
        st.download_button(
            "Download conversation",
            data=export_text(st.session_state.messages),
            file_name="startup_idea_advisor_conversation.txt",
            mime="text/plain",
        )

    if st.session_state.analysis:
        title, result = st.session_state.analysis
        st.subheader(title)
        st.caption("Generated by an AI model. Treat it as a hint, not a verdict.")
        st.json(result)
