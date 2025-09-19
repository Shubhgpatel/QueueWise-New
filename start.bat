@echo off
REM QueueWise Pro Startup Script for Windows

echo 🚀 Starting QueueWise Pro...

REM Check if virtual environment exists
if not exist "venv" (
    echo 📦 Creating virtual environment...
    python -m venv venv
)

REM Activate virtual environment
echo 🔧 Activating virtual environment...
call venv\Scripts\activate.bat

REM Install dependencies
echo 📥 Installing dependencies...
pip install -r requirements.txt

REM Start backend in background
echo 🔧 Starting backend API...
cd backend
start /B python app.py
cd ..

REM Wait a moment for backend to start
timeout /t 3 /nobreak >nul

REM Start frontend
echo 🎨 Starting frontend...
cd frontend
start /B streamlit run app.py
cd ..

echo ✅ QueueWise Pro is running!
echo 📊 Frontend: http://localhost:8501
echo 🔧 Backend API: http://localhost:8000
echo.
echo Demo Accounts:
echo   Admin: admin@queuewise.com / admin123
echo   User: user@queuewise.com / user123
echo.
echo Press any key to stop all services
pause >nul

echo 🛑 Stopping services...
taskkill /f /im python.exe >nul 2>&1
echo ✅ Services stopped
