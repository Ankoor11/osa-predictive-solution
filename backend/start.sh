#!/usr/bin/env bash

# Change to the directory where the script is located
cd "$(dirname "$0")"

echo "============================================"
echo "🚀 Starting OSA Predictive Solution Backend"
echo "============================================"

# Check if venv or .venv exists, if not create .venv
if [ -d "venv" ]; then
    VENV_DIR="venv"
elif [ -d ".venv" ]; then
    VENV_DIR=".venv"
else
    echo "📦 Creating new Python virtual environment (.venv)..."
    python3 -m venv .venv
    VENV_DIR=".venv"
fi

# Activate the virtual environment
echo "🔄 Activating virtual environment ($VENV_DIR)..."
source "$VENV_DIR/bin/activate"

# Ensure pip is up to date and install dependencies
echo "📥 Installing dependencies from requirements.txt..."
python3 -m pip install --upgrade pip
pip install -r requirements.txt

# Start the FastAPI server using Uvicorn
echo "🔥 Booting FastAPI Server (http://localhost:8000)..."
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
