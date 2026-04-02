# Medbay

Medbay is a full-stack hospital workflow + prescription safety platform.

It includes role-based modules (front desk, nursing, doctors, lab, billing, pharmacy, patient access) and a medication safety flow that combines DDInter data with your trained model.

## Quick start for GitHub users (Windows)

After cloning, run this from the repo root:

```powershell
powershell -ExecutionPolicy Bypass -File .\start-medbay.ps1
```

What this launcher does for you:

1. Detects the project path automatically (no hardcoded local path).
2. Creates `.venv` if missing.
3. Installs backend dependencies from `requirements.txt`.
4. Installs frontend dependencies if `frontend/node_modules` is missing.
5. Starts backend and frontend in separate windows.

You can also double-click `run.bat`.

## Key files at the repo root

- `app.py` - backend entry point
- `train_chchminer_model.py` - training script
- `rebuild_brain_from_raw.py` - brain/oracle rebuild script
- `medbay_onefile_app.py` - single-command app/train/build helper
- `start-medbay.ps1` and `run.bat` - easiest local launchers

## Main folders

- `frontend/` - React app
- `data/` - datasets and knowledge files
- `artifacts/` - model checkpoints, embeddings, bridge outputs
- `scripts/` - utility scripts (analysis/debug)
- `docs/` - deployment and operational docs

## Manual run (if you prefer separate commands)

Backend:

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Frontend:

```powershell
cd frontend
npm install
npm start
```

Default URLs:

- Backend: `http://127.0.0.1:8000`
- Frontend: `http://localhost:3000`

## Build Windows EXE installer

From the repo root:

```powershell
python medbay_onefile_app.py desktop --mode build --open-folder
```

Expected output (top-level):

- `dist-desktop/Medbay-Desktop-0.1.0.exe`

## Build Android APK

From the repo root:

```powershell
python medbay_onefile_app.py apk --variant debug --open-folder
```

## Rebuild brain and retrain model

Rebuild knowledge files:

```powershell
python rebuild_brain_from_raw.py
```

Train model artifacts:

```powershell
python medbay_onefile_app.py train
```

## Deployment

Deployment walkthrough is in `docs/DEPLOYMENT.md`.

## If something fails

1. Confirm Python and Node are installed and available on PATH.
2. Confirm required runtime files exist under `data/` and `artifacts/`.
3. Check backend health at `http://127.0.0.1:8000/health`.
