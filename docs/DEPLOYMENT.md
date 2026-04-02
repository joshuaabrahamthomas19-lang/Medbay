# Medbay Deployment Guide

This guide is written for the "I just pushed to GitHub and want this live now" flow.

## Deployment shape

- Frontend (`frontend/`) on Vercel
- Backend (`app.py`) on Render

## Step 1: Push to GitHub

Push the full project with the required runtime files present.

Required runtime files and folders:

- `artifacts/models/chchminer_pair_model.pth`
- `artifacts/embeddings/medbay_cache_embeddings.pt`
- `data/knowledge/clinical_knowledge_base.pkl`
- `frontend/src/data/drugSafetyGenerated.json`
- `data/reference/ddinter_downloads_code_*.csv`
- `data/reference/who_atc_ddd.csv`
- `data/reference/CommonDrugCodesForIndia_FlatFilePackage/*`

## Step 2: Deploy backend on Render

### Fast option (recommended)

1. In Render, click New -> Blueprint.
2. Select your GitHub repo.
3. Apply `render.yaml`.

### Manual option

- Environment: Python
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT`

After deploy, verify:

- `https://<your-backend>/health` returns status ok

## Step 3: Deploy frontend on Vercel

1. Import the same GitHub repository in Vercel.
2. Set Root Directory to `frontend`.
3. Add environment variable:
   - `REACT_APP_API_BASE_URL=https://<your-render-backend>.onrender.com`
4. Deploy.

Optional production env vars (only if you use Groq features):

- `REACT_APP_GROQ_API_KEY`
- `REACT_APP_GROQ_MODEL`
- `REACT_APP_GROQ_API_URL`
- `REACT_APP_GROQ_STT_API_URL`
- `REACT_APP_GROQ_STT_MODEL`

## Step 4: Smoke test

1. Open frontend URL.
2. Go to Doctor module.
3. Run a medication scan with known pairs.
4. Confirm DDInter + ML results are visible.

## Known behavior

- Backend CORS currently allows all origins, so Vercel frontend can connect directly.

## If deployment fails

1. Check Render logs first.
2. Missing-file errors usually mean required artifacts are not in the repo.
3. Re-check that all runtime files listed in Step 1 are present in GitHub.
