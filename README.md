# NovaDesk AI — Web & Desktop Voice Assistant

A Python voice and text assistant powered by **Flask**, **Web Speech API**, and **edge-tts**, capable of running system controls, web searches, WhatsApp chat automation, alarms, Pomodoro timers, and local CSV/PDF analysis.

## Project Structure
- `app.py` — Flask backend server bridging the web UI with `assistant.py`
- `assistant.py` — Core command parser, automation engine, and neural TTS
- `templates/index.html` — Frontend chat interface
- `static/style.css` — Dark-mode UI styling
- `static/script.js` — Fetch API calls and browser microphone recognition

## Setup & Run Locally
1. Create and activate a virtual environment:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1