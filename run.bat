@echo off
cd /d %~dp0backend
python -m pip install -r requirements.txt
echo.
echo EduSphere starting... open http://127.0.0.1:5000 in your browser.
echo Demo logins are on the sign-in screen. Press Ctrl+C to stop.
echo.
python app.py
pause
