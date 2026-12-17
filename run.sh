#!/bin/sh
# EduSphere one-command start: Linux, macOS, Android (Termux).
# Frontend is pre-built, so only Python is needed.
cd "$(dirname "$0")/backend" || exit 1
python3 -m pip install -r requirements.txt || pip install -r requirements.txt
echo ""
echo "EduSphere starting..."
echo "  On this device:        http://127.0.0.1:5000"
echo "  On other devices (same Wi-Fi): use this device's IP, e.g. http://192.168.1.10:5000"
echo "  Demo logins are on the sign-in screen. Press Ctrl+C to stop."
echo ""
python3 app.py || python app.py
