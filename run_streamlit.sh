#!/bin/bash
# Run Streamlit Batch Processor

echo "🚀 Starting Streamlit Batch Processor..."
echo ""

# Check if virtual environment exists
if [ -d "venv" ]; then
    echo "✅ Activating virtual environment..."
    source venv/bin/activate
fi

# Check if requirements are installed
if ! python -c "import streamlit" 2>/dev/null; then
    echo "📦 Installing requirements..."
    pip install -r requirements_streamlit.txt
fi

echo ""
echo "🌐 Launching Streamlit application..."
echo "   The app will open in your default browser"
echo "   Press Ctrl+C to stop the server"
echo ""

# Run Streamlit
streamlit run streamlit_batch_processor.py

