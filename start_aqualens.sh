#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo "=== AquaLens one-command launcher (Linux/macOS) ==="

if [ ! -d backend/.venv ]; then
  echo "Creating Python virtual environment..."
  python3 -m venv backend/.venv
fi
# shellcheck disable=SC1091
source backend/.venv/bin/activate
if [ ! -f backend/.venv/deps_installed.flag ]; then
  echo "Installing Python dependencies (first run only)..."
  python -m pip install -r backend/requirements.txt
  touch backend/.venv/deps_installed.flag
fi

if [ ! -f backend/ml_pipeline/artifacts/metrics.json ] || [ ! -f backend/ml_pipeline/artifacts/et_pipeline.joblib ] || [ ! -f backend/ml_pipeline/artifacts/rf_pipeline.joblib ]; then
  echo "Training calibrated ML ensemble (first run only)..."
  (cd backend/ml_pipeline && python train_models.py)
fi
if [ ! -f backend/app/static/samples/clear_tap.png ]; then
  (cd backend && python -m app.static.generate_samples)
fi

cleanup() {
  echo "Stopping AquaLens..."
  kill "${BACKEND_PID:-}" "${FRONTEND_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "Starting backend on http://127.0.0.1:8000 ..."
(cd backend && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000) &
BACKEND_PID=$!

cd frontend
if [ ! -d node_modules ]; then
  echo "Installing frontend dependencies..."
  npm install
fi
echo "Starting frontend on http://localhost:5173 ..."
npm run dev &
FRONTEND_PID=$!

echo
echo "AquaLens is running:"
echo "  Frontend  http://localhost:5173"
echo "  Backend   http://127.0.0.1:8000/api/health"
echo "  Demo logins: admin@aqualens.local/Admin@123  researcher@aqualens.local/Research@123  citizen@aqualens.local/Citizen@123"
wait
