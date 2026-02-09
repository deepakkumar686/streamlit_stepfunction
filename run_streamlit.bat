@echo off
REM Run Streamlit Batch Processor (Windows)

echo 🚀 Starting Streamlit Batch Processor...
echo.

REM Check if virtual environment exists
if exist venv\Scripts\activate.bat (
    echo ✅ Activating virtual environment...
    call venv\Scripts\activate.bat
)

REM Check if requirements are installed
python -c "import streamlit" 2>nul
if errorlevel 1 (
    echo 📦 Installing requirements...
    pip install -r requirements_streamlit.txt
)

echo.
echo 🌐 Launching Streamlit application...
echo    The app will open in your default browser
echo    Press Ctrl+C to stop the server
echo.

REM Run Streamlit
streamlit run streamlit_batch_processor.py

