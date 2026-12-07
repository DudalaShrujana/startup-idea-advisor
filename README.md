# Startup Idea Advisor

A Streamlit web app for developing a business idea with Gemini over several turns: explore strategy, analyse risks and draft a product roadmap. It runs on Google Cloud Run and calls Gemini through Vertex AI.

Live demo: https://startup-idea-advisor.streamlit.app/

![Application screenshot](app-screenshot.png)

## What it does

- Multi-turn chat: each reply is generated from the full conversation so far, so follow-up questions work.
- Configurable model: uses `gemini-3.5-flash-lite` by default. Set `GEMINI_MODELS` (comma-separated) to offer a model selector or to switch models when Google retires one.
- Prompt templates for growth strategy, risk assessment and product roadmap.
- Optional masking of email addresses and phone numbers before a message is sent (regex-based).
- On-demand checks of the last answer: a fact-check and a personal-data scan, both performed by Gemini.
- Download of the conversation as a `.txt` file.
- Optional saving of conversations to Cloud Firestore, keyed by a random session ID.

## Architecture

```
Browser --> Streamlit app (Docker container on Cloud Run)
                |-- google-genai SDK --> Vertex AI (Gemini)
                '-- firebase-admin   --> Cloud Firestore (only if SAVE_HISTORY=true)
```

Credentials come from the Cloud Run service account (Application Default Credentials). No API key is stored in the code.

## Project structure

| File | Purpose |
|---|---|
| `app.py` | Streamlit application |
| `requirements.txt` | Python dependencies |
| `Dockerfile` | Container image used by Cloud Run |

## Run locally

Requirements: Python 3.10+, the Google Cloud SDK, and a Google Cloud project with the Vertex AI API enabled.

```bash
git clone https://github.com/DudalaShrujana/startup-idea-advisor.git
cd startup-idea-advisor
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT=your-project-id

streamlit run app.py
```

## Deploy to Cloud Run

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
| `GOOGLE_CLOUD_PROJECT` | project from default credentials | GCP project used for Vertex AI |
| `GOOGLE_CLOUD_LOCATION` | `us-central1` | Vertex AI region |
| `GEMINI_MODELS` | `gemini-3.5-flash-lite` | Comma-separated model names shown in the app |
| `SAVE_HISTORY` | `false` | Save conversations to Firestore |

## Limitations

- There is no user login. Anyone with the link can use the app, so the Vertex AI calls count against the project's quota and billing. Set a billing budget alert. Each message is capped at 4,000 characters and each conversation at 20 messages.
- Saved conversations are keyed by a random session ID, not by a user account. They are not private per user.
- The fact-check and personal-data scan are done by a language model. They can miss problems or flag correct statements, and they do not search the web or verify sources.
- Email and phone masking uses simple patterns. It does not detect names, addresses or other identifiers.
- Output quality has not been systematically evaluated, and there are no automated tests yet.

## Planned improvements

- Real authentication (Firebase Authentication or Identity-Aware Proxy) with per-user storage.
- Automated tests and a CI workflow.
- A small evaluation set to compare model output quality.
- Streaming responses.
