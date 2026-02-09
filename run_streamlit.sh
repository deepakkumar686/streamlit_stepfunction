#!/bin/bash
# Run Streamlit Batch Processor

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

VENV_DIR="$SCRIPT_DIR/venv"

echo "🚀 Starting Streamlit Batch Processor..."
echo ""

# Create virtual environment if it doesn't exist
if [ ! -d "$VENV_DIR" ]; then
    echo "📦 Creating virtual environment..."
    python3 -m venv "$VENV_DIR"
    echo "✅ Virtual environment created."
    echo ""
fi

# Activate virtual environment
echo "✅ Activating virtual environment..."
source "$VENV_DIR/bin/activate"

# Install/upgrade requirements if needed
if ! python3 -c "import streamlit" 2>/dev/null; then
    echo "📦 Installing requirements..."
    pip install --upgrade pip
    pip install -r requirements_streamlit.txt
    echo ""
    echo "✅ Requirements installed."
fi

echo ""
echo "🌐 Launching Streamlit application..."
echo "   The app will open in your default browser"
echo "   Press Ctrl+C to stop the server"
echo ""

# Run Streamlit
streamlit run streamlit_batch_processor.py
