# Startup Idea Advisor

A Streamlit web app for developing a business idea with Gemini over several turns: explore strategy, analyse risks and draft a product roadmap. It is hosted on Streamlit Community Cloud and can call Gemini through the Gemini Developer API (`GEMINI_API_KEY`) or through Vertex AI.

Live demo: https://startup-idea-advisor.streamlit.app/

![Application screenshot](app-screenshot.png)

## What it does

- **Multi-turn chat:** each reply is generated from the full conversation so far, so follow-up questions work.
- **Configurable model:** uses `gemini-3.5-flash-lite` by default. Set `GEMINI_MODELS` (comma-separated) to offer a model selector or to switch models when Google retires one.
- **Prompt templates** for growth strategy, risk assessment and product roadmap.
- **Optional masking** of email addresses and phone numbers before a message is sent (regex-based).
- **On-demand checks** of the last answer: a fact-check and a personal-data scan, both performed by Gemini.
- **Download** of the conversation as a `.txt` file.
- **Optional saving** of conversations to Cloud Firestore, keyed by a random session ID.

## Architecture

```text
Browser --> Streamlit app (Streamlit Community Cloud)
                |-- google-genai SDK --> Gemini Developer API or Vertex AI
                '-- firebase-admin   --> Cloud Firestore (only if SAVE_HISTORY=true)
```

API keys and Google Cloud credentials are supplied through the hosting environment (Streamlit secrets or Cloud Run environment variables). They are never stored in the repository.

## Project structure

| File | Purpose |
|---|---|
| `app.py` | Streamlit application |
| `requirements.txt` | Python dependencies |
| `Dockerfile` | Container image for Cloud Run (alternative hosting) |

## Run locally

Requirements: Python 3.10+, and either a Google AI Studio API key or a Google Cloud project with the Vertex AI API enabled.

```bash
git clone https://github.com/DudalaShrujana/startup-idea-advisor.git
cd startup-idea-advisor
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Choose one way to authenticate:

```bash
# Option A: Gemini Developer API key
export GEMINI_API_KEY=your-gemini-api-key

# Option B: Vertex AI
gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT=your-project-id
```

Then start the app:

```bash
streamlit run app.py
```

## Hosting

The live demo runs on Streamlit Community Cloud, deployed directly from this repository (`app.py` and `requirements.txt`). Secrets such as `GEMINI_API_KEY` are set in the app's Secrets settings, not in the code.

### Alternative: deploy to Cloud Run

A `Dockerfile` is included for containerised hosting on Google Cloud Run.

```bash
gcloud services enable run.googleapis.com aiplatform.googleapis.com cloudbuild.googleapis.com

gcloud run deploy startup-idea-advisor \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --max-instances 2 \
  --set-env-vars GOOGLE_CLOUD_PROJECT=your-project-id
```

The Cloud Run service account needs the **Vertex AI User** role (`roles/aiplatform.user`). To save conversations, also enable Firestore, grant the **Cloud Datastore User** role, and add `SAVE_HISTORY=true` to the environment variables.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | unset | Google AI Studio API key. Used if set; otherwise the app falls back to Vertex AI |
| `GOOGLE_CLOUD_PROJECT` | project from default credentials | Google Cloud project used for Vertex AI |
| `GOOGLE_CLOUD_LOCATION` | `us-central1` | Vertex AI region |
| `GEMINI_MODELS` | `gemini-3.5-flash-lite` | Comma-separated model names shown in the app |
| `SAVE_HISTORY` | `false` | Save conversations to Firestore |

## Limitations

- Do not enter confidential or personal information. On the free Gemini API tier, Google may use submitted content to improve its products.
- There is no user login. Anyone with the link can use the app, so API calls count against the configured quota and billing. Each message is capped at 4,000 characters and each conversation at 20 messages.
- Saved conversations are keyed by a random session ID, not by a user account. They are not private per user.
- The fact-check and personal-data scan are done by a language model. They can miss problems or flag correct statements, and they do not search the web or verify sources.
- Email and phone masking uses simple patterns. It does not detect names, addresses or other identifiers.
- Output quality has not been systematically evaluated, and there are no automated tests yet.

## Planned improvements

- Real authentication (Firebase Authentication or Identity-Aware Proxy) with per-user storage.
- Automated tests and a CI workflow.
- A small evaluation set to compare model output quality.
- Streaming responses.
