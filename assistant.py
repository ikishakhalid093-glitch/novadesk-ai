import os
os.environ["SE_AVOID_STATS"] = "true"

import asyncio
import base64
import csv
import ctypes
import datetime
import io
import json
import platform
import queue
import re
import shutil
import statistics
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote_plus, unquote, urlparse

import pyjokes
import pyttsx3
import wikipedia

try:
    import winsound
except ImportError:
    winsound = None

try:
    import winreg
except ImportError:
    winreg = None

try:
    import edge_tts
    EDGE_TTS_AVAILABLE = True
except ImportError:
    EDGE_TTS_AVAILABLE = False

try:
    from pypdf import PdfReader
    PYPDF_AVAILABLE = True
except ImportError:
    PYPDF_AVAILABLE = False

try:
    from PIL import ImageGrab
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

try:
    import pyautogui
except ImportError:
    pyautogui = None

try:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options as ChromeOptions
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    SELENIUM_AVAILABLE = True
except ImportError:
    SELENIUM_AVAILABLE = False


# ==============================================================================
# CONFIGURATION & PERSISTENT STORAGE
# ==============================================================================
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assistant_config.json")

VOICE_OPTIONS = {
    "Aria (English - Female)": "en-US-AriaNeural",
    "Jenny (English - Friendly)": "en-US-JennyNeural",
    "Guy (English - Male)": "en-US-GuyNeural",
    "Sonia (UK - Female)": "en-GB-SoniaNeural",
    "Uzma (Urdu - Female)": "ur-PK-UzmaNeural",
    "Asad (Urdu - Male)": "ur-PK-AsadNeural",
}

WHATSAPP_MODES = [
    "Auto (Desktop App first)",
    "WhatsApp Desktop App",
    "WhatsApp Web (Browser)",
]

DEFAULT_CONFIG = {
    "assistant_name": "NovaDesk AI",
    "voice_label": "Aria (English - Female)",
    "voice_enabled": True,
    "always_on_top": False,
    "gemini_api_key": "",
    "whatsapp_mode": "Auto (Desktop App first)",
    "whatsapp_contacts": {},
    "extra_folders": [],
    "alarms": [],
    "routines": {
        "study mode": "open geeksforgeeks, open vs code, start pomodoro",
        "coding mode": "open vs code, open github, open chatgpt",
        "break mode": "open youtube, tell me a joke",
    },
}


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            cfg.update(saved)
            if "routines" not in cfg or not isinstance(cfg["routines"], dict):
                cfg["routines"] = DEFAULT_CONFIG["routines"].copy()
            if "alarms" not in cfg or not isinstance(cfg["alarms"], list):
                cfg["alarms"] = []
            if "whatsapp_contacts" not in cfg or not isinstance(cfg["whatsapp_contacts"], dict):
                cfg["whatsapp_contacts"] = {}
        except Exception:
            pass
    return cfg


def save_config(cfg):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except Exception as e:
        print(f"Could not save config: {e}")


CONFIG = load_config()
_active_drivers = []
_ui_app = None
_pkg_lock = threading.Lock()
_alarm_lock = threading.Lock()
_alarm_ringing = threading.Event()
_last_ringing_label = "Alarm"

# One persistent Selenium-controlled Chrome session for all web commands.
# This uses a separate profile folder so it does not interfere with your
# everyday Chrome profile or an already-running Chrome window.
_browser_driver = None
_browser_lock = threading.RLock()
BROWSER_PROFILE_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "novadesk_browser_profile",
)


# ==============================================================================
# KNOWN APPS, WEBSITES & SELECTORS
# ==============================================================================
KNOWN_DOWNLOADS = {
    "snapchat": ("9PF9RTKMMQ69", "msstore"),
    "whatsapp": ("9NKSQGP7F2NH", "msstore"),
    "instagram": ("9NBLGGH5L9XT", "msstore"),
    "netflix": ("9WZDNCRFJ3TJ", "msstore"),
    "telegram": ("Telegram.TelegramDesktop", "winget"),
    "chrome": ("Google.Chrome", "winget"),
    "google chrome": ("Google.Chrome", "winget"),
    "firefox": ("Mozilla.Firefox", "winget"),
    "brave": ("Brave.Brave", "winget"),
    "vlc": ("VideoLAN.VLC", "winget"),
    "vlc media player": ("VideoLAN.VLC", "winget"),
    "spotify": ("Spotify.Spotify", "winget"),
    "discord": ("Discord.Discord", "winget"),
    "zoom": ("Zoom.Zoom", "winget"),
    "vs code": ("Microsoft.VisualStudioCode", "winget"),
    "vscode": ("Microsoft.VisualStudioCode", "winget"),
    "visual studio code": ("Microsoft.VisualStudioCode", "winget"),
    "python": ("Python.Python.3.12", "winget"),
    "git": ("Git.Git", "winget"),
    "notepad++": ("Notepad++.Notepad++", "winget"),
    "notepad plus plus": ("Notepad++.Notepad++", "winget"),
    "7zip": ("7zip.7zip", "winget"),
    "7 zip": ("7zip.7zip", "winget"),
    "winrar": ("RARLab.WinRAR", "winget"),
    "canva": ("Canva.Canva", "winget"),
    "capcut": ("ByteDance.CapCut", "winget"),
    "obs": ("OBSProject.OBSStudio", "winget"),
    "obs studio": ("OBSProject.OBSStudio", "winget"),
    "slack": ("SlackTechnologies.Slack", "winget"),
    "steam": ("Valve.Steam", "winget"),
    "postman": ("Postman.Postman", "winget"),
}

PROTECTED_APPS = {
    "windows", "microsoft store", "store", "windows security",
    "defender", "explorer", "file explorer", "powershell",
    "command prompt", "cmd", "system", "settings", "microsoft edge",
}

WEBSITES = {
    "youtube": "https://www.youtube.com/",
    "google": "https://www.google.com/",
    "gemini": "https://gemini.google.com/app",
    "googlegemini": "https://gemini.google.com/app",
    "chatgpt": "https://chatgpt.com/",
    "claude": "https://claude.ai/",
    "geeksforgeeks": "https://www.geeksforgeeks.org/",
    "gfg": "https://www.geeksforgeeks.org/",
    "w3schools": "https://www.w3schools.com/",
    "stackoverflow": "https://stackoverflow.com/",
    "wikipedia": "https://www.wikipedia.org/",
    "python": "https://www.python.org/",
    "flask": "https://flask.palletsprojects.com/",
    "django": "https://www.djangoproject.com/",
    "fastapi": "https://fastapi.tiangolo.com/",
    "github": "https://github.com/",
    "gitlab": "https://gitlab.com/",
    "kaggle": "https://www.kaggle.com/",
    "colab": "https://colab.research.google.com/",
    "googlecolab": "https://colab.research.google.com/",
    "huggingface": "https://huggingface.co/",
    "leetcode": "https://leetcode.com/",
    "hackerrank": "https://www.hackerrank.com/",
    "coursera": "https://www.coursera.org/",
    "udemy": "https://www.udemy.com/",
    "medium": "https://medium.com/",
    "canva": "https://www.canva.com/",
    "facebook": "https://www.facebook.com/",
    "instagram": "https://www.instagram.com/",
    "whatsapp": "https://web.whatsapp.com/",
    "gmail": "https://mail.google.com/",
    "drive": "https://drive.google.com/",
    "googledrive": "https://drive.google.com/",
    "linkedin": "https://www.linkedin.com/",
    "twitter": "https://x.com/",
    "x": "https://x.com/",
    "netflix": "https://www.netflix.com/",
    "amazon": "https://www.amazon.com/",
    "daraz": "https://www.daraz.pk/",
    "reddit": "https://www.reddit.com/",
    "snapchat": "https://web.snapchat.com/",
}

NATIVE_SEARCH_URLS = {
    "google": "https://www.google.com/search?q={q}",
    "youtube": "https://www.youtube.com/results?search_query={q}",
    "wikipedia": "https://en.wikipedia.org/wiki/Special:Search?search={q}",
    "github": "https://github.com/search?q={q}",
    "stackoverflow": "https://stackoverflow.com/search?q={q}",
    "reddit": "https://www.reddit.com/search/?q={q}",
    "amazon": "https://www.amazon.com/s?k={q}",
    "daraz": "https://www.daraz.pk/catalog/?q={q}",
    "kaggle": "https://www.kaggle.com/search?q={q}",
    "medium": "https://medium.com/search?q={q}",
    "coursera": "https://www.coursera.org/search?query={q}",
    "udemy": "https://www.udemy.com/courses/search/?q={q}",
    "huggingface": "https://huggingface.co/search/full-text?q={q}",
}

SEARCH_INPUT_SELECTORS = [
    "input[type='search']",
    "input[placeholder*='search' i]",
    "input[placeholder*='learn' i]",
    "input[placeholder*='what do you want' i]",
    "input[placeholder*='ask' i]",
    "input[aria-label*='search' i]",
    "input[name='q']",
    "input[name='s']",
    "input[name='search']",
    "[class*='search' i] input:not([type='hidden'])",
    "input:not([type='hidden']):not([type='checkbox']):not([type='radio']):not([type='submit']):not([type='button']):not([type='file'])",
]

SEARCH_TOGGLE_SELECTORS = [
    "img[alt*='search' i]",
    "[aria-label*='search' i]",
    "[title*='search' i]",
    "[data-testid*='search' i]",
    "button[class*='search' i]",
    "div[class*='search' i]",
    "span[class*='search' i]",
    "i[class*='search' i]",
    "[class*='gfg-icon'][class*='search' i]",
    "header button:has(svg)",
    "nav button:has(svg)",
]

WINDOWS_APPS = {
    "excel": "excel",
    "microsoft excel": "excel",
    "word": "winword",
    "microsoft word": "winword",
    "powerpoint": "powerpnt",
    "outlook": "outlook",
    "notepad": "notepad",
    "calculator": "calc",
    "paint": "mspaint",
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "msedge",
    "firefox": "firefox",
    "vs code": "code",
    "vscode": "code",
    "visual studio code": "code",
    "command prompt": "cmd",
    "terminal": "wt",
    "file explorer": "explorer",
    "explorer": "explorer",
    "settings": "ms-settings:",
    "task manager": "taskmgr",
    "spotify": "spotify",
    "vlc": "vlc",
}

MAC_APPS = {
    "excel": "Microsoft Excel",
    "word": "Microsoft Word",
    "powerpoint": "Microsoft PowerPoint",
    "chrome": "Google Chrome",
    "safari": "Safari",
    "notes": "Notes",
    "calculator": "Calculator",
    "vs code": "Visual Studio Code",
    "terminal": "Terminal",
    "spotify": "Spotify",
}

SKIP_DIRS = {
    "venv", ".venv", "env", "node_modules", ".git",
    "__pycache__", "appdata", "$recycle.bin", "system volume information",
}

FILE_EXTENSIONS = (
    ".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx",
    ".txt", ".py", ".html", ".csv", ".jpg", ".png",
)

NEW_TASK_STARTERS = (
    "open ", "launch ", "start ", "go to ", "visit ",
    "download ", "install ", "delete ", "uninstall ", "remove ",
    "set alarm", "set an alarm", "set my alarm", "wake me up",
    "cancel alarm", "stop alarm", "dismiss alarm", "show alarms", "list alarms",
    "save whatsapp", "show whatsapp", "message ", "send whatsapp",
    "shut down", "shutdown", "power off", "turn off",
    "restart", "reboot", "lock ", "sleep", "cancel shutdown", "abort shutdown",
    "play ", "analyze ", "inspect ", "summarize ", "read ",
    "set timer", "timer ", "pomodoro",
    "tell me the time", "what is time", "what is the time", "what time", "time",
    "what is the date", "what date", "today's date", "date",
    "joke", "tell a joke", "exit", "bye", "stop", "quit",
)


# ==============================================================================
# NEURAL VOICE ENGINE & WEB BRIDGE HELPERS
# ==============================================================================
class VoiceEngine:
    def __init__(self):
        self._queue = queue.Queue()
        self._running = True
        self._worker = threading.Thread(target=self._loop, daemon=True)
        self._worker.start()

    def say(self, text):
        if not text or not CONFIG.get("voice_enabled", True):
            return
        clean = re.sub(r"[*_`#>\[\]]+", "", str(text))
        clean = re.sub(r"\s+", " ", clean).strip()
        if len(clean) > 450:
            clean = clean[:450] + "..."
        self._queue.put(clean)

    def _play_mp3_windows(self, path):
        alias = f"nova_{int(time.time() * 1000)}"
        mci = ctypes.windll.winmm.mciSendStringW
        mci(f'open "{path}" type mpegvideo alias {alias}', None, 0, 0)
        try:
            mci(f"play {alias} wait", None, 0, 0)
        finally:
            mci(f"close {alias}", None, 0, 0)

    def _speak_edge_tts(self, text):
        voice_label = CONFIG.get("voice_label", "Aria (English - Female)")
        voice_id = VOICE_OPTIONS.get(voice_label, "en-US-AriaNeural")
        fd, tmp_path = tempfile.mkstemp(suffix=".mp3")
        os.close(fd)
        try:
            async def _gen():
                communicate = edge_tts.Communicate(text, voice_id)
                await communicate.save(tmp_path)

            asyncio.run(_gen())

            if platform.system() == "Windows":
                self._play_mp3_windows(tmp_path)
            elif platform.system() == "Darwin":
                subprocess.run(["afplay", tmp_path], check=False)
            else:
                subprocess.run(["mpg123", "-q", tmp_path], check=False)
            return True
        except Exception:
            return False
        finally:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except Exception:
                pass

    def _speak_offline_fallback(self, text):
        try:
            eng = pyttsx3.init()
            eng.say(text)
            eng.runAndWait()
            eng.stop()
        except Exception:
            pass

    def _loop(self):
        while self._running:
            text = self._queue.get()
            if text is None:
                break
            spoke = False
            if EDGE_TTS_AVAILABLE:
                spoke = self._speak_edge_tts(text)
            if not spoke:
                self._speak_offline_fallback(text)


VOICE = VoiceEngine()


def respond(text, speak_text=None):
    if _ui_app:
        _ui_app.post_message("Assistant", text)
    else:
        print(f"Assistant: {text}")
    VOICE.say(speak_text if speak_text is not None else text)


def set_status(status_text):
    if _ui_app:
        _ui_app.post_status(status_text)


_last_tab_keyword = None


def _extract_tab_keyword(url):
    parsed = urlparse(url)
    if parsed.query:
        for part in parsed.query.split("&"):
            if "=" in part:
                k, v = part.split("=", 1)
                if k in ("q", "search_query", "search", "k"):
                    val = unquote(v.replace("+", " ")).strip()
                    if len(val) >= 2:
                        return val
    host = parsed.netloc.lower().replace("www.", "")
    if host:
        parts = host.split(".")
        if parts[0] not in ("mail", "web", "app", "en"):
            return parts[0]
        if len(parts) >= 2:
            return parts[1]
    return ""


def _close_previous_browser_tab(keyword):
    if not keyword or platform.system() != "Windows":
        return
    safe_kw = keyword.replace("'", "''").strip()
    if len(safe_kw) < 2:
        return

    ps_script = f"""
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Windows.Forms
$kw = '{safe_kw}'.ToLower()
$wshell = New-Object -ComObject WScript.Shell
$procs = Get-Process -Name msedge, chrome -ErrorAction SilentlyContinue | Where-Object {{ $_.MainWindowHandle -ne 0 }}
foreach ($p in $procs) {{
    try {{
        $root = [System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle)
        $itemCond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::TabItem)
        $tabs = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $itemCond)
        foreach ($t in $tabs) {{
            $name = $t.Current.Name
            if ($name -and ($name -notlike '*NovaDesk*') -and ($name.ToLower().Contains($kw))) {{
                $null = $wshell.AppActivate($p.Id)
                Start-Sleep -Milliseconds 80
                $sel = $t.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern)
                $sel.Select()
                Start-Sleep -Milliseconds 120
                [System.Windows.Forms.SendKeys]::SendWait('^w')
                Start-Sleep -Milliseconds 120
                exit 0
            }}
        }}
    }} catch {{}}
}}
"""
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
            timeout=4,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except Exception:
        pass


def get_browser_driver():
    """Return the one shared Chrome driver, creating it only when needed."""
    global _browser_driver

    if not SELENIUM_AVAILABLE:
        return None

    with _browser_lock:
        # Reuse the current Chrome session if it is still alive.
        if _browser_driver is not None:
            try:
                _ = _browser_driver.current_url
                return _browser_driver
            except Exception:
                _browser_driver = None

        try:
            os.makedirs(BROWSER_PROFILE_DIR, exist_ok=True)
            options = ChromeOptions()
            options.add_argument("--start-maximized")
            options.add_argument("--log-level=3")
            options.add_argument(f"--user-data-dir={BROWSER_PROFILE_DIR}")
            options.add_experimental_option(
                "excludeSwitches", ["enable-logging"]
            )
            _browser_driver = webdriver.Chrome(options=options)
            return _browser_driver
        except Exception as e:
            _browser_driver = None
            respond(f"Could not start the persistent Chrome session: {e}")
            return None


def open_url(url):
    """Open a URL in the same persistent Chrome tab whenever Selenium is available."""
    if not url.startswith(("http://", "https://")):
        webbrowser.open(url, new=0)
        return

    driver = get_browser_driver()
    if driver is not None:
        try:
            with _browser_lock:
                driver.get(url)  # Navigates the current tab; it does not create a new tab.
            return
        except Exception as e:
            respond(f"Chrome navigation failed: {e}")

    # Fallback only. Without Selenium, the browser may choose its own tab behavior.
    webbrowser.open(url, new=0)

# ==============================================================================
# WHATSAPP CHAT AUTOMATION
# ==============================================================================
def is_whatsapp_desktop_installed():
    if platform.system() != "Windows" or winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "whatsapp"):
            return True
    except OSError:
        return False


def _normalize_phone_digits(raw_phone):
    digits = re.sub(r"\D", "", str(raw_phone))
    if not digits:
        return ""
    if len(digits) == 11 and digits.startswith("03"):
        digits = "92" + digits[1:]
    return digits


def _lookup_whatsapp_phone(contact_name):
    stripped = contact_name.strip()
    if re.fullmatch(r"[\+\d\s\-\(\)]{7,20}", stripped):
        return _normalize_phone_digits(stripped)

    contacts = CONFIG.get("whatsapp_contacts", {})
    key = stripped.lower()
    if key in contacts:
        return _normalize_phone_digits(contacts[key])

    for saved_name, saved_phone in contacts.items():
        if key == saved_name.lower() or key in saved_name.lower():
            return _normalize_phone_digits(saved_phone)
    return None


def _clean_contact_name(raw_name):
    cleaned = raw_name.strip()
    cleaned = re.sub(r"'s\b", "", cleaned, flags=re.I)
    cleaned = re.sub(
        r"^(?:the\s+|my\s+)?(?:chat\s+(?:of|with|for)\s+|conversation\s+(?:of|with)\s+|person\s+|contact\s+)",
        "",
        cleaned,
        flags=re.I,
    )
    cleaned = re.sub(r"\s+(?:chat|conversation|contact)$", "", cleaned, flags=re.I)
    return re.sub(r"\s+", " ", cleaned).strip(" .,?!")


def parse_whatsapp_chat_command(raw_cmd):
    text = raw_cmd.strip().strip(" ?!.,")
    low = text.lower()
    if "whatsapp" not in low:
        return None, None

    if re.match(r"^(?:download|install|delete|uninstall|remove)\b", low):
        return None, None

    message = None
    msg_split = re.search(
        r"\s+(?:and\s+)?(?:say|saying|send(?:\s+message)?|type|write|text)\s+(.+)$",
        text,
        flags=re.I,
    )
    if msg_split:
        message = msg_split.group(1).strip()
        text = text[:msg_split.start()].strip()

    patterns = [
        r"^(?:open|show|go to|launch|start)\s+(?:the\s+)?(?:chat|conversation|message|dm)\s+(?:of|with|for|to)\s+(.+?)\s+(?:in|on)\s+(?:my\s+)?whatsapp$",
        r"^(?:open|show|go to|launch|start)\s+(?:the\s+)?(.+?)(?:'s)?\s+(?:chat|conversation|dm)\s+(?:in|on)\s+(?:my\s+)?whatsapp$",
        r"^(?:in|on)\s+(?:my\s+)?whatsapp\s+(?:open|show|go to|find|search)\s+(?:the\s+)?(?:chat\s+(?:of|with|for)\s+)?(.+)$",
        r"^(?:open|launch|start|go to)\s+(?:my\s+)?whatsapp\s+(?:and\s+)?(?:open|show|find|search|go to)\s+(?:the\s+)?(?:chat\s+(?:of|with|for)\s+)?(.+)$",
        r"^(?:open|show|go to|launch|start)\s+(?:my\s+)?whatsapp\s+(?:chat\s+(?:of|with|for)\s+|with\s+)(.+)$",
        r"^(?:message|text|dm|chat\s+with)\s+(.+?)\s+(?:in|on)\s+(?:my\s+)?whatsapp$",
        r"^send\s+(?:a\s+)?whatsapp\s+(?:message\s+)?to\s+(.+)$",
    ]

    for pat in patterns:
        m = re.match(pat, text, flags=re.I)
        if m:
            contact = _clean_contact_name(m.group(1))
            if contact and contact.lower() not in ("whatsapp", "my whatsapp", "chat", "the chat"):
                return contact, message

    return None, None


def _automate_whatsapp_desktop_search(contact_name, message=None):
    time.sleep(2.3)
    copy_to_clipboard(contact_name)
    pyautogui.hotkey("ctrl", "f")
    time.sleep(0.45)
    pyautogui.hotkey("ctrl", "a")
    pyautogui.hotkey("ctrl", "v")
    time.sleep(1.3)
    pyautogui.press("down")
    time.sleep(0.2)
    pyautogui.press("enter")

    if message:
        time.sleep(0.7)
        copy_to_clipboard(message)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.3)
        pyautogui.press("enter")


def _automate_whatsapp_web_search(contact_name, message=None):
    time.sleep(6.0)
    copy_to_clipboard(contact_name)
    pyautogui.hotkey("ctrl", "alt", "/")
    time.sleep(0.45)
    pyautogui.hotkey("ctrl", "a")
    pyautogui.hotkey("ctrl", "v")
    time.sleep(1.4)
    pyautogui.press("enter")

    if message:
        time.sleep(0.7)
        copy_to_clipboard(message)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.3)
        pyautogui.press("enter")


def handle_whatsapp_chat_command(contact_raw, message=None):
    contact_name = _clean_contact_name(contact_raw)
    if not contact_name:
        respond("Whose chat would you like me to open in WhatsApp?")
        return

    mode = CONFIG.get("whatsapp_mode", "Auto (Desktop App first)")
    desktop_installed = is_whatsapp_desktop_installed()
    use_desktop = (
        mode == "WhatsApp Desktop App"
        or (mode == "Auto (Desktop App first)" and desktop_installed)
    )

    phone_digits = _lookup_whatsapp_phone(contact_name)
    msg_note = f" and sending '{message}'" if message else ""

    if use_desktop and not desktop_installed and mode == "WhatsApp Desktop App":
        respond("WhatsApp Desktop app is not installed. Falling back to WhatsApp Web in your browser.")
        use_desktop = False

    if use_desktop:
        if phone_digits:
            respond(f"Opening {contact_name}'s chat in WhatsApp Desktop{msg_note}.")
            uri = f"whatsapp://send?phone={phone_digits}"
            if message:
                uri += f"&text={quote_plus(message)}"
            try:
                os.startfile(uri)
                if message and pyautogui:
                    threading.Thread(
                        target=lambda: (time.sleep(2.5), pyautogui.press("enter")),
                        daemon=True,
                    ).start()
            except Exception as e:
                respond(f"Could not open WhatsApp Desktop link: {e}")
            return

        try:
            os.startfile("whatsapp://")
        except Exception:
            subprocess.Popen('start "" "whatsapp:"', shell=True)

        if pyautogui:
            respond(f"Opening WhatsApp and searching for {contact_name}'s chat{msg_note}...")
            threading.Thread(
                target=_automate_whatsapp_desktop_search,
                args=(contact_name, message),
                daemon=True,
            ).start()
        else:
            copy_to_clipboard(contact_name)
            respond(
                f"Opened WhatsApp Desktop and copied '{contact_name}' to your clipboard. "
                "Press Ctrl+F and Ctrl+V to open their chat."
            )
    else:
        if phone_digits:
            respond(f"Opening {contact_name}'s chat in WhatsApp Web{msg_note}.")
            url = f"https://web.whatsapp.com/send?phone={phone_digits}"
            if message:
                url += f"&text={quote_plus(message)}"
            open_url(url)
            return

        open_url("https://web.whatsapp.com/")
        if pyautogui:
            respond(f"Opening WhatsApp Web and searching for {contact_name}'s chat{msg_note}...")
            threading.Thread(
                target=_automate_whatsapp_web_search,
                args=(contact_name, message),
                daemon=True,
            ).start()
        else:
            copy_to_clipboard(contact_name)
            respond(
                f"Opened WhatsApp Web and copied '{contact_name}' to your clipboard. "
                "Press Ctrl+Alt+/ and Ctrl+V to open their chat."
            )


def handle_whatsapp_contact_command(cmd):
    if re.search(r"\b(?:show|list|view)\b.*\bwhatsapp\s+contacts?\b", cmd):
        contacts = CONFIG.get("whatsapp_contacts", {})
        if not contacts:
            respond(
                "No WhatsApp contacts saved yet.\n"
                "Tip: Say 'save whatsapp contact ali 03001234567' for instant one-click chat opening."
            )
        else:
            lines = ["Saved WhatsApp Contacts:"]
            for name, phone in contacts.items():
                lines.append(f"  - {name.title()}: {phone}")
            respond("\n".join(lines), speak_text=f"You have {len(contacts)} saved WhatsApp contacts.")
        return True

    save_match = re.match(
        r"^(?:save|add)\s+(?:whatsapp\s+)?contact\s+([a-zA-Z0-9 _.-]+?)\s+([\+\d\s\-\(\)]{7,20})$",
        cmd,
    )
    if save_match:
        name = save_match.group(1).strip().lower()
        raw_phone = save_match.group(2).strip()
        digits = _normalize_phone_digits(raw_phone)
        if not digits:
            respond("Please provide a valid phone number.")
            return True
        CONFIG["whatsapp_contacts"][name] = digits
        save_config(CONFIG)
        respond(f"Saved WhatsApp contact: {name.title()} ({digits}). Now say 'open chat of {name} in whatsapp'.")
        return True

    return False


# ==============================================================================
# SMART ALARM SYSTEM
# ==============================================================================
def _prune_expired_alarms():
    now = datetime.datetime.now()
    valid = []
    for item in CONFIG.get("alarms", []):
        try:
            dt = datetime.datetime.fromisoformat(item["time"])
            if dt > now - datetime.timedelta(seconds=5):
                valid.append(item)
        except Exception:
            continue
    CONFIG["alarms"] = valid
    save_config(CONFIG)


def _format_alarm_time(dt):
    now = datetime.datetime.now()
    time_part = dt.strftime("%I:%M %p").lstrip("0")
    if dt.date() == now.date():
        return f"today at {time_part}"
    if dt.date() == (now + datetime.timedelta(days=1)).date():
        return f"tomorrow at {time_part}"
    return dt.strftime("%A, %b %d at ") + time_part


def _play_alarm_loop(label, time_str):
    global _last_ringing_label
    _last_ringing_label = label
    _alarm_ringing.set()

    if _ui_app:
        _ui_app.show_alarm_banner(f"ALARM: {label} ({time_str})")

    respond(
        f"ALARM RINGING: {label} ({time_str})!\nSay 'stop alarm' or 'snooze'.",
        speak_text=f"Alarm ringing! {label}. It is {time_str}.",
    )

    deadline = time.time() + 60.0
    cycle = 0
    while _alarm_ringing.is_set() and time.time() < deadline:
        if winsound:
            for freq in (880, 1100, 1320):
                if not _alarm_ringing.is_set():
                    break
                try:
                    winsound.Beep(freq, 220)
                except Exception:
                    break
                time.sleep(0.08)
        else:
            print("\a", end="", flush=True)
            time.sleep(0.8)

        cycle += 1
        if cycle % 5 == 0 and _alarm_ringing.is_set():
            VOICE.say(f"Alarm ringing: {label}.")

        for _ in range(10):
            if not _alarm_ringing.is_set():
                break
            time.sleep(0.1)

    _alarm_ringing.clear()
    if _ui_app:
        _ui_app.hide_alarm_banner()


def stop_ringing_alarm(silent=False):
    was_ringing = _alarm_ringing.is_set()
    _alarm_ringing.clear()
    if _ui_app:
        _ui_app.hide_alarm_banner()
    if was_ringing and not silent:
        respond("Alarm dismissed.")
    return was_ringing


def _alarm_monitor_loop():
    _prune_expired_alarms()
    while True:
        now = datetime.datetime.now()
        due_alarms = []
        with _alarm_lock:
            remaining = []
            for item in CONFIG.get("alarms", []):
                try:
                    dt = datetime.datetime.fromisoformat(item["time"])
                except Exception:
                    continue
                if dt <= now:
                    due_alarms.append((dt, item.get("label", "Alarm")))
                else:
                    remaining.append(item)
            if due_alarms:
                CONFIG["alarms"] = remaining
                save_config(CONFIG)

        for dt, label in due_alarms:
            time_str = dt.strftime("%I:%M %p").lstrip("0")
            threading.Thread(target=_play_alarm_loop, args=(label, time_str), daemon=True).start()

        time.sleep(1.0)


threading.Thread(target=_alarm_monitor_loop, daemon=True).start()


def _parse_alarm_time_and_label(cmd):
    norm = cmd.lower()
    norm = re.sub(r"\ba\.?\s*m\.?\b", "am", norm)
    norm = re.sub(r"\bp\.?\s*m\.?\b", "pm", norm)
    norm = re.sub(r"\bo'?clock\b", "", norm)
    norm = re.sub(r"\s+", " ", norm).strip()

    now = datetime.datetime.now()
    target_dt = None
    matched_span = None

    rel_match = re.search(
        r"\b(?:in|after|for)\s+(\d+(?:\.\d+)?)\s*(sec|second|seconds|min|minute|minutes|hr|hrs|hour|hours)\b",
        norm,
    )
    if rel_match:
        val = float(rel_match.group(1))
        unit = rel_match.group(2)
        if unit.startswith("sec"):
            delta = datetime.timedelta(seconds=val)
        elif unit.startswith("min"):
            delta = datetime.timedelta(minutes=val)
        else:
            delta = datetime.timedelta(hours=val)
        target_dt = (now + delta).replace(microsecond=0)
        matched_span = rel_match.group(0)

    if target_dt is None:
        clock_match = re.search(
            r"\b(?:(?:at|for)\s+)?(\d{1,2})(?:[:\.](\d{2})|\s+(\d{2}))?\s*(am|pm)?\b",
            norm,
        )
        if clock_match:
            hour = int(clock_match.group(1))
            minute_str = clock_match.group(2) or clock_match.group(3)
            minute = int(minute_str) if minute_str else 0
            meridiem = clock_match.group(4)

            if 0 <= minute <= 59 and 0 <= hour <= 23:
                if meridiem:
                    if hour < 1 or hour > 12:
                        return None, None
                    if meridiem == "pm" and hour != 12:
                        hour += 12
                    elif meridiem == "am" and hour == 12:
                        hour = 0
                    candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                    if candidate <= now:
                        candidate += datetime.timedelta(days=1)
                    target_dt = candidate
                else:
                    if hour > 12 or hour == 0:
                        candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                        if candidate <= now:
                            candidate += datetime.timedelta(days=1)
                        target_dt = candidate
                    else:
                        am_h = 0 if hour == 12 else hour
                        pm_h = 12 if hour == 12 else hour + 12
                        options = []
                        for day_offset in (0, 1):
                            base = now + datetime.timedelta(days=day_offset)
                            for h in (am_h, pm_h):
                                cand = base.replace(hour=h, minute=minute, second=0, microsecond=0)
                                if cand > now:
                                    options.append(cand)
                        target_dt = min(options)

                matched_span = clock_match.group(0)

    if target_dt is None:
        return None, None

    leftover = norm
    if matched_span:
        leftover = leftover.replace(matched_span, " ", 1)
    leftover = re.sub(
        r"\b(?:set|add|create|schedule|put|make|wake\s+me\s+up|an?|my|the|alarm|tomorrow|today)\b",
        " ",
        leftover,
    )
    leftover = re.sub(r"^\s*(?:for|to|at|named|called|labeled|about)\s+", "", leftover.strip())
    leftover = re.sub(r"\s+", " ", leftover).strip(" .,?!")
    label = leftover.title() if len(leftover) >= 2 else "Alarm"

    if "tomorrow" in norm and target_dt.date() == now.date():
        target_dt += datetime.timedelta(days=1)

    return target_dt, label


def handle_alarm_command(cmd):
    if _alarm_ringing.is_set():
        if cmd in ("stop", "dismiss", "off", "ok", "okay") or re.search(r"\b(?:stop|dismiss|turn\s+off|silence)\s+(?:the\s+)?alarm\b", cmd):
            stop_ringing_alarm()
            return True
        if "snooze" in cmd:
            label = _last_ringing_label
            stop_ringing_alarm(silent=True)
            snooze_dt = (datetime.datetime.now() + datetime.timedelta(minutes=5)).replace(microsecond=0)
            with _alarm_lock:
                CONFIG["alarms"].append({"time": snooze_dt.isoformat(), "label": f"{label} (Snoozed)"})
                save_config(CONFIG)
            respond(f"Alarm snoozed for 5 minutes (will ring at {snooze_dt.strftime('%I:%M %p').lstrip('0')}).")
            return True

    if re.search(r"\b(?:stop|dismiss|turn\s+off)\s+(?:the\s+)?alarm\b", cmd):
        if not stop_ringing_alarm():
            respond("No alarm is currently ringing.")
        return True

    if re.search(r"\b(?:show|list|view|check|what)\b.*\balarms?\b", cmd) or cmd in ("alarms", "my alarms"):
        with _alarm_lock:
            alarms = sorted(CONFIG.get("alarms", []), key=lambda a: a.get("time", ""))
        if not alarms:
            respond("You have no active alarms set.")
        else:
            lines = ["Active Alarms:"]
            for idx, item in enumerate(alarms, start=1):
                dt = datetime.datetime.fromisoformat(item["time"])
                lines.append(f"  {idx}. {item.get('label', 'Alarm')} - {_format_alarm_time(dt)}")
            respond("\n".join(lines), speak_text=f"You have {len(alarms)} active alarm{'s' if len(alarms) != 1 else ''}.")
        return True

    if re.search(r"\b(?:cancel|delete|remove|clear)\b.*\balarms?\b", cmd):
        with _alarm_lock:
            count = len(CONFIG.get("alarms", []))
            if count == 0:
                respond("There are no active alarms to cancel.")
                return True
            CONFIG["alarms"] = []
            save_config(CONFIG)
        respond(f"Cancelled {count} alarm{'s' if count != 1 else ''}.")
        return True

    if re.search(r"\b(?:set|add|create|schedule|put)\b.*\balarm\b", cmd) or re.match(r"^wake\s+me\s+up\b", cmd):
        target_dt, label = _parse_alarm_time_and_label(cmd)
        if not target_dt:
            respond(
                "What time should I set the alarm for? Try saying: 'set an alarm for 7:30 AM' or 'set an alarm in 10 minutes'."
            )
            return True

        with _alarm_lock:
            CONFIG["alarms"].append({"time": target_dt.isoformat(), "label": label})
            save_config(CONFIG)

        friendly_time = _format_alarm_time(target_dt)
        label_note = f" ({label})" if label != "Alarm" else ""
        respond(f"Alarm set{label_note} for {friendly_time}.")
        return True

    return False


# ==============================================================================
# SYSTEM POWER CONTROLS
# ==============================================================================
def _parse_power_delay_seconds(cmd, default_seconds=10):
    match = re.search(r"\bin\s+(\d+)\s*(sec|second|seconds|min|minute|minutes|hr|hour|hours)\b", cmd)
    if not match:
        return default_seconds
    val = int(match.group(1))
    unit = match.group(2)
    if unit.startswith("min"):
        return max(1, val * 60)
    if unit.startswith("hr") or unit.startswith("hour"):
        return max(1, val * 3600)
    return max(1, val)


def _format_delay(seconds):
    if seconds >= 60 and seconds % 60 == 0:
        mins = seconds // 60
        return f"{mins} minute{'s' if mins != 1 else ''}"
    return f"{seconds} second{'s' if seconds != 1 else ''}"


def handle_power_command(cmd):
    if cmd.startswith(("open ", "play ", "search ", "find ", "what ", "who ", "how ", "why ", "explain ")):
        return False

    system = platform.system()
    flags = subprocess.CREATE_NO_WINDOW if system == "Windows" else 0

    if re.search(r"\b(?:cancel|abort|stop)\s+(?:the\s+)?(?:shut\s?down|restart|reboot|power\s?off)\b", cmd):
        if system == "Windows":
            res = subprocess.run(["shutdown", "/a"], capture_output=True, text=True, creationflags=flags)
            if res.returncode == 0:
                respond("Scheduled shutdown or restart has been cancelled.")
            else:
                respond("There is no shutdown or restart currently scheduled.")
        else:
            subprocess.run(["shutdown", "-c"], check=False)
            respond("Attempted to cancel scheduled shutdown.")
        return True

    if re.match(
        r"^(?:shut\s?down|power\s?off|turn\s?off)(?:\s+(?:my|the|this))?(?:\s+(?:laptop|pc|computer|system|windows|device))?(?:\s+(?:now|right now|immediately|in\s+\d+\s*(?:sec|second|seconds|min|minute|minutes|hr|hour|hours)))?$",
        cmd,
    ):
        delay = _parse_power_delay_seconds(cmd, default_seconds=10)
        if system == "Windows":
            res = subprocess.run(
                ["shutdown", "/s", "/t", str(delay)],
                capture_output=True,
                text=True,
                creationflags=flags,
            )
            if res.returncode == 0:
                respond(f"Shutting down your laptop in {_format_delay(delay)}. Say 'cancel shutdown' to abort.")
            else:
                respond(f"Could not schedule shutdown: {(res.stderr or res.stdout).strip()}")
        elif system == "Darwin":
            respond("Shutting down your Mac...")
            subprocess.Popen(["osascript", "-e", 'tell app "System Events" to shut down'])
        else:
            respond("Shutting down...")
            subprocess.Popen(["shutdown", "-h", "now"])
        return True

    if re.match(
        r"^(?:restart|reboot)(?:\s+(?:my|the|this))?(?:\s+(?:laptop|pc|computer|system|windows|device))?(?:\s+(?:now|right now|immediately|in\s+\d+\s*(?:sec|second|seconds|min|minute|minutes|hr|hour|hours)))?$",
        cmd,
    ):
        delay = _parse_power_delay_seconds(cmd, default_seconds=10)
        if system == "Windows":
            res = subprocess.run(
                ["shutdown", "/r", "/t", str(delay)],
                capture_output=True,
                text=True,
                creationflags=flags,
            )
            if res.returncode == 0:
                respond(f"Restarting your laptop in {_format_delay(delay)}. Say 'cancel restart' to abort.")
            else:
                respond(f"Could not schedule restart: {(res.stderr or res.stdout).strip()}")
        elif system == "Darwin":
            respond("Restarting your Mac...")
            subprocess.Popen(["osascript", "-e", 'tell app "System Events" to restart'])
        else:
            respond("Restarting...")
            subprocess.Popen(["shutdown", "-r", "now"])
        return True

    if re.match(
        r"^(?:put\s+(?:my|the|this)\s+(?:laptop|pc|computer|system)\s+(?:to|in)\s+sleep|sleep(?:\s+(?:my|the|this))?\s+(?:laptop|pc|computer|system)|go\s+to\s+sleep|sleep\s+mode)$",
        cmd,
    ):
        respond("Putting your laptop to sleep.")
        time.sleep(1.5)
        if system == "Windows":
            ps = "Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.Application]::SetSuspendState('Suspend', $false, $false)"
            res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=flags)
            if res.returncode != 0:
                subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], creationflags=flags)
        elif system == "Darwin":
            subprocess.Popen(["pmset", "sleepnow"])
        else:
            subprocess.Popen(["systemctl", "suspend"])
        return True

    if re.match(r"^lock(?:\s+(?:my|the|this))?(?:\s+(?:laptop|pc|computer|screen|windows|system|device))?$", cmd):
        respond("Locking your screen.")
        time.sleep(0.8)
        if system == "Windows":
            ctypes.windll.user32.LockWorkStation()
        elif system == "Darwin":
            subprocess.Popen(["pmset", "displaysleepnow"])
        else:
            subprocess.Popen(["xdg-screensaver", "lock"])
        return True

    return False


# ==============================================================================
# AUTO-DOWNLOADER & UNINSTALLER
# ==============================================================================
def _clean_app_name(raw_name):
    cleaned = raw_name.strip().lower()
    cleaned = re.sub(
        r"\b(the|my|app|application|software|program|from my laptop|from laptop|from my pc|from pc|for pc|for windows|on my laptop|on laptop|on pc|installer|setup|file)\b",
        "",
        cleaned,
    )
    return re.sub(r"\s+", " ", cleaned).strip(" .,?!")


def _parse_winget_table(stdout_text, app_name):
    clean_lines = [ln.split("\r")[-1].rstrip() for ln in stdout_text.splitlines()]
    sep_idx = -1
    for i, line in enumerate(clean_lines):
        if re.match(r"^-{10,}$", line.strip()):
            sep_idx = i
            break

    if sep_idx <= 0:
        return None, None, app_name

    header = clean_lines[sep_idx - 1]
    id_pos = header.find("Id")
    ver_pos = header.find("Version")
    src_pos = header.find("Source")

    candidates = []
    for row in clean_lines[sep_idx + 1:]:
        if not row.strip():
            continue
        pkg_name = ""
        pkg_id = ""
        pkg_src = ""

        if id_pos != -1 and ver_pos > id_pos and len(row) > id_pos:
            pkg_name = row[:id_pos].strip()
            pkg_id = row[id_pos:ver_pos].strip()
            if src_pos != -1 and len(row) > src_pos:
                pkg_src = row[src_pos:].strip()
        else:
            parts = re.split(r"\s{2,}", row.strip())
            if len(parts) >= 2:
                pkg_name = parts[0].strip()
                pkg_id = parts[1].strip()
                if parts[-1].strip().lower() in ("winget", "msstore"):
                    pkg_src = parts[-1].strip().lower()

        if pkg_id and " " not in pkg_id:
            if pkg_src not in ("winget", "msstore"):
                pkg_src = "msstore" if re.fullmatch(r"[A-Z0-9]{12}", pkg_id) else "winget"
            candidates.append((pkg_id, pkg_src, pkg_name or app_name))

    if not candidates:
        return None, None, app_name

    target_lower = app_name.lower()
    for cid, csrc, cname in candidates:
        if cname.lower() == target_lower:
            return cid, csrc, cname
    for cid, csrc, cname in candidates:
        if cname.lower().startswith(target_lower):
            return cid, csrc, cname
    return candidates[0]


def _search_winget_package(app_name):
    flags = subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0
    try:
        res = subprocess.run(
            ["winget", "search", app_name, "--accept-source-agreements"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=25,
            creationflags=flags,
        )
        return _parse_winget_table(res.stdout, app_name)
    except Exception:
        return None, None, app_name


def _find_installed_winget_package(app_name):
    flags = subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0
    try:
        res = subprocess.run(
            ["winget", "list", app_name, "--accept-source-agreements"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=25,
            creationflags=flags,
        )
        return _parse_winget_table(res.stdout, app_name)
    except Exception:
        return None, None, app_name


def _remove_appx_package(app_name):
    safe_pattern = re.sub(r"[^a-z0-9]", "", app_name.lower())
    if len(safe_pattern) < 3:
        return False, ""

    ps_script = (
        f"$pkgs = @(Get-AppxPackage | Where-Object {{ "
        f"$_.Name -like '*{safe_pattern}*' -and $_.IsFramework -eq $false -and $_.NonRemovable -eq $false }}); "
        f"if ($pkgs.Count -gt 0 -and $pkgs.Count -le 3) {{ "
        f"$pkgs | Remove-AppxPackage -ErrorAction Stop; "
        f"Write-Output ('REMOVED:' + ($pkgs.Name -join ', ')) "
        f"}} elseif ($pkgs.Count -gt 3) {{ "
        f"Write-Output ('TOO_MANY:' + $pkgs.Count) "
        f"}} else {{ Write-Output 'NOT_FOUND' }}"
    )
    flags = subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=45,
            creationflags=flags,
        )
        out = (res.stdout or "").strip()
        if "REMOVED:" in out:
            return True, out
        return False, out
    except Exception as e:
        return False, str(e)


def _download_direct_url(url):
    downloads_dir = os.path.join(os.path.expanduser("~"), "Downloads")
    os.makedirs(downloads_dir, exist_ok=True)

    parsed = urlparse(url)
    filename = unquote(os.path.basename(parsed.path)) or f"download_{int(time.time())}"
    dest = os.path.join(downloads_dir, filename)

    respond(f"Starting download: {filename} -> Downloads folder...")
    set_status(f"Downloading {filename}...")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp, open(dest, "wb") as out_f:
            shutil.copyfileobj(resp, out_f)
        size_mb = os.path.getsize(dest) / (1024 * 1024)
        respond(f"Download complete! Saved {filename} ({size_mb:.2f} MB) to {downloads_dir}.")
    except Exception as e:
        respond(f"Download failed for {url}: {e}")
    finally:
        set_status("Ready")


def _download_single_app(raw_item, installer_only=False):
    raw_item = raw_item.strip()
    if raw_item.startswith(("http://", "https://")):
        _download_direct_url(raw_item)
        return

    app_name = _clean_app_name(raw_item)
    if not app_name:
        respond("Please tell me which app or link you want me to download.")
        return

    if platform.system() != "Windows":
        respond(f"Automatic app downloads currently support Windows winget. Opening search for {app_name}.")
        open_url(f"https://www.google.com/search?q={quote_plus('download ' + app_name)}")
        return

    if not shutil.which("winget"):
        respond(
            "Windows Package Manager (winget) was not found on this PC. "
            "Install 'App Installer' from the Microsoft Store to enable automatic downloads."
        )
        open_url("ms-windows-store://pdp/?productid=9NBLGGH4NNS1")
        return

    with _pkg_lock:
        set_status(f"Finding {app_name}...")

        pkg_id = None
        pkg_src = None
        display_name = app_name.title()

        if app_name in KNOWN_DOWNLOADS:
            pkg_id, pkg_src = KNOWN_DOWNLOADS[app_name]
        else:
            pkg_id, pkg_src, display_name = _search_winget_package(app_name)

        if not pkg_id:
            respond(f"I couldn't find '{app_name}' in Windows Package Manager or the Microsoft Store. Opening download search instead.")
            open_url(f"https://www.google.com/search?q={quote_plus('download ' + app_name + ' official')}")
            set_status("Ready")
            return

        downloads_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        use_download_only = installer_only and pkg_src != "msstore"

        if use_download_only:
            cmd = [
                "winget", "download",
                "--id", pkg_id,
                "--source", pkg_src,
                "--download-directory", downloads_dir,
                "--accept-package-agreements",
                "--accept-source-agreements",
            ]
            respond(f"Downloading {display_name} installer to your Downloads folder...")
            set_status(f"Downloading {display_name}...")
        else:
            cmd = [
                "winget", "install",
                "--id", pkg_id,
                "--source", pkg_src,
                "--accept-package-agreements",
                "--accept-source-agreements",
            ]
            respond(f"Starting download and installation for {display_name} ({pkg_id}). Please wait...")
            set_status(f"Downloading {display_name}...")

        flags = subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0
        output_lines = []
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=flags,
            )

            for raw_line in proc.stdout:
                clean = raw_line.split("\r")[-1].strip()
                if not clean or re.fullmatch(r"[-\\|/█▓▒░\s.]+", clean):
                    continue
                output_lines.append(clean)
                low = clean.lower()
                if "downloading" in low:
                    set_status(f"Downloading {display_name}...")
                elif "installing" in low or "starting package install" in low:
                    set_status(f"Installing {display_name}...")

            proc.wait()
            joined = "\n".join(output_lines)
            low_joined = joined.lower()

            if proc.returncode == 0:
                if use_download_only:
                    respond(f"{display_name} installer finished downloading to {downloads_dir}!")
                else:
                    respond(f"{display_name} has been downloaded and installed! You can now say 'open {app_name}'.")
            elif "already installed" in low_joined or "no available upgrade" in low_joined:
                respond(f"{display_name} is already installed on your laptop! Say 'open {app_name}' to launch it.")
            else:
                if pkg_src == "msstore":
                    respond(
                        f"Could not complete silent Store install for {display_name}. Opening its Microsoft Store page so you can click Install.",
                        speak_text=f"Opening {display_name} in the Microsoft Store.",
                    )
                    os.startfile(f"ms-windows-store://pdp/?productid={pkg_id}")
                else:
                    tail = "\n".join(output_lines[-3:]) if output_lines else "Unknown error."
                    respond(f"Download for {display_name} did not finish:\n{tail}")
        except Exception as e:
            respond(f"Error while downloading {display_name}: {e}")
        finally:
            set_status("Ready")


def _uninstall_single_app(raw_item):
    app_name = _clean_app_name(raw_item)
    if not app_name:
        respond("Please tell me which app you want me to uninstall.")
        return

    if app_name in PROTECTED_APPS:
        respond(f"For system safety, I will not uninstall '{app_name}'.")
        return

    if platform.system() != "Windows":
        respond("Automatic app uninstall currently supports Windows only.")
        return

    with _pkg_lock:
        display_name = app_name.title()
        respond(f"Uninstalling {display_name}. Please wait...")
        set_status(f"Uninstalling {display_name}...")

        pkg_id = None
        pkg_src = None
        if app_name in KNOWN_DOWNLOADS:
            pkg_id, pkg_src = KNOWN_DOWNLOADS[app_name]
        elif shutil.which("winget"):
            pkg_id, pkg_src, display_name = _find_installed_winget_package(app_name)

        flags = subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0
        winget_ok = False
        last_output = ""

        if shutil.which("winget"):
            attempts = []
            if pkg_id:
                attempts.append(["winget", "uninstall", "--id", pkg_id, "--accept-source-agreements"])
            attempts.append(["winget", "uninstall", "--name", app_name, "--accept-source-agreements"])

            for cmd in attempts:
                try:
                    res = subprocess.run(
                        cmd,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=90,
                        creationflags=flags,
                    )
                    lines = [ln.split("\r")[-1].strip() for ln in (res.stdout or "").splitlines() if ln.strip()]
                    last_output = "\n".join(lines[-3:])
                    if res.returncode == 0:
                        winget_ok = True
                        break
                except Exception as e:
                    last_output = str(e)

        if winget_ok:
            respond(f"{display_name} has been uninstalled from your laptop.")
            set_status("Ready")
            return

        removed, appx_info = _remove_appx_package(app_name)
        if removed:
            respond(f"{display_name} has been uninstalled from your laptop.")
            set_status("Ready")
            return

        if "no installed package found" in last_output.lower() or appx_info == "NOT_FOUND":
            respond(
                f"I couldn't find '{display_name}' installed on this laptop. "
                "Opening Windows Installed Apps settings so you can verify.",
                speak_text=f"I couldn't find {display_name} installed. Opening Installed Apps settings.",
            )
        else:
            respond(
                f"Could not uninstall {display_name} automatically. Opening Windows Installed Apps settings.\n{last_output}",
                speak_text=f"Could not uninstall {display_name} automatically. Opening Installed Apps settings.",
            )
        try:
            subprocess.Popen('start "" "ms-settings:appsfeatures"', shell=True)
        except Exception:
            pass
        set_status("Ready")


def handle_download_command(raw_target):
    raw_target = raw_target.strip()
    if not raw_target:
        respond("What would you like me to download?")
        return

    if raw_target.startswith(("http://", "https://")):
        threading.Thread(target=_download_direct_url, args=(raw_target,), daemon=True).start()
        return

    installer_only = bool(re.search(r"\b(installer|setup file|only download)\b", raw_target.lower()))
    items = [p.strip() for p in re.split(r"\s*(?:,|;|\band\b)\s*", raw_target) if p.strip()]

    def _run_all():
        for item in items:
            _download_single_app(item, installer_only=installer_only)

    threading.Thread(target=_run_all, daemon=True).start()


def handle_uninstall_command(raw_target):
    raw_target = raw_target.strip()
    if not raw_target:
        respond("What would you like me to uninstall?")
        return

    items = [p.strip() for p in re.split(r"\s*(?:,|;|\band\b)\s*", raw_target) if p.strip()]

    def _run_all():
        for item in items:
            _uninstall_single_app(item)

    threading.Thread(target=_run_all, daemon=True).start()


# ==============================================================================
# AI BRAIN & SCREEN AWARENESS
# ==============================================================================
def call_gemini_api(prompt, image_bytes=None):
    api_key = CONFIG.get("gemini_api_key", "").strip()
    if not api_key:
        return None

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={api_key}"
    )

    parts = [{"text": prompt}]
    if image_bytes:
        parts.append({
            "inline_data": {
                "mime_type": "image/png",
                "data": base64.b64encode(image_bytes).decode("utf-8"),
            }
        })

    payload = json.dumps({"contents": [{"parts": parts}]}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=20.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as e:
        return f"AI request failed: {e}"


def analyze_screen(user_question="Explain what is on my screen and help if there is an error."):
    if not PIL_AVAILABLE:
        respond("Install pillow (`pip install pillow`) to enable Screen Awareness.")
        return

    set_status("Capturing screen...")
    if _ui_app:
        _ui_app.hide_temporarily(True)
        time.sleep(0.35)

    try:
        img = ImageGrab.grab()
    finally:
        if _ui_app:
            _ui_app.hide_temporarily(False)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    img_bytes = buf.getvalue()

    if CONFIG.get("gemini_api_key", "").strip():
        set_status("Analyzing screen with AI...")
        prompt = (
            f"You are a concise desktop AI assistant. Answer the user's request based on this screenshot "
            f"in 3-5 clear bullet points or short sentences. User request: {user_question}"
        )
        reply = call_gemini_api(prompt, image_bytes=img_bytes)
        respond(reply or "Could not analyze the screen.")
    else:
        save_path = os.path.join(
            os.path.expanduser("~"),
            "Desktop",
            f"novadesk_screen_{datetime.datetime.now().strftime('%H%M%S')}.png",
        )
        img.save(save_path)
        respond(
            f"Screenshot saved to {save_path}.\n"
            "Tip: Add a free Gemini API key in assistant_config.json to unlock live screen explanations.",
            speak_text="Screenshot captured. Add a Gemini API key to unlock live screen explanations.",
        )


# ==============================================================================
# LOCAL FILE FINDER + CSV ANALYZER + PDF SUMMARIZER
# ==============================================================================
def get_search_directories():
    home = os.path.expanduser("~")
    candidates = [
        os.getcwd(),
        os.path.join(home, "Desktop"),
        os.path.join(home, "Documents"),
        os.path.join(home, "Downloads"),
        r"D:\Desktop",
        r"D:\Documents",
        r"D:\Downloads",
    ]
    for extra in CONFIG.get("extra_folders", []):
        if extra and os.path.exists(extra):
            candidates.append(extra)

    seen = set()
    valid = []
    for d in candidates:
        norm = os.path.normcase(os.path.abspath(d))
        if os.path.exists(d) and norm not in seen:
            seen.add(norm)
            valid.append(d)
    return valid


def _normalize_name(text):
    return re.sub(r"[\s_\-\.]+", "", text.lower())


def search_local_matches(name, item_type="all", max_depth=3):
    name = name.strip().lower()
    norm_name = _normalize_name(name)
    matches = []
    seen_paths = set()

    for directory in get_search_directories():
        base_depth = directory.rstrip(os.sep).count(os.sep)
        for root, dirs, files in os.walk(directory):
            current_depth = root.rstrip(os.sep).count(os.sep) - base_depth
            if current_depth >= max_depth:
                dirs[:] = []
            else:
                dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]

            if item_type in ("all", "folder"):
                for d in dirs:
                    if norm_name and norm_name in _normalize_name(d):
                        full_path = os.path.join(root, d)
                        key = os.path.normcase(os.path.abspath(full_path))
                        if key not in seen_paths:
                            seen_paths.add(key)
                            matches.append(("FOLDER", full_path))

            if item_type in ("all", "file", "pdf", "csv"):
                for f in files:
                    f_lower = f.lower()
                    f_norm = _normalize_name(f)
                    tag = None

                    if item_type == "pdf":
                        if f_lower.endswith(".pdf") and (not norm_name or norm_name in f_norm):
                            tag = "PDF"
                    elif item_type == "csv":
                        if f_lower.endswith(".csv") and (not norm_name or norm_name in f_norm):
                            tag = "CSV"
                    else:
                        if norm_name and norm_name in f_norm:
                            if f_lower.endswith(".pdf"):
                                tag = "PDF"
                            elif f_lower.endswith(".csv"):
                                tag = "CSV"
                            else:
                                tag = "FILE"

                    if tag:
                        full_path = os.path.join(root, f)
                        key = os.path.normcase(os.path.abspath(full_path))
                        if key not in seen_paths:
                            seen_paths.add(key)
                            matches.append((tag, full_path))

    return matches


def pick_match(matches, label):
    if not matches:
        return None
    if len(matches) == 1:
        return matches[0]
    top = matches[:8]
    if _ui_app:
        return _ui_app.ask_choice(top, label)
    return top[0]


def open_path(path):
    system = platform.system()
    if system == "Windows":
        os.startfile(path)
    elif system == "Darwin":
        subprocess.run(["open", path])
    else:
        subprocess.run(["xdg-open", path])


def find_and_open(name, item_type="all", silent_if_missing=False):
    name = name.strip().lower()
    if not _normalize_name(name) and item_type not in ("pdf", "csv"):
        respond(f"Please tell me the name of the {item_type if item_type != 'all' else 'file or folder'} to open.")
        return False

    matches = search_local_matches(name, item_type=item_type)
    if not matches:
        if not silent_if_missing:
            respond(f"Sorry, I couldn't find any matching {item_type if item_type != 'all' else 'item'} for '{name}'.")
        return False

    picked = pick_match(matches, name or item_type.upper())
    if picked:
        tag, selected_path = picked
        respond(f"Opening {tag.lower()}: {os.path.basename(selected_path)}")
        open_path(selected_path)
        return True
    else:
        respond("Cancelled.")
        return True


def analyze_csv_file(name):
    clean_name = re.sub(r"\b(csv|file|the|my|dataset|data)\b", "", name.lower()).strip()
    matches = search_local_matches(clean_name, item_type="csv")
    if not matches:
        respond(f"Couldn't find a CSV file matching '{clean_name or 'any'}'.")
        return

    picked = pick_match(matches, clean_name or "CSV")
    if not picked:
        return
    _, path = picked

    rows = []
    headers = []
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            with open(path, "r", encoding=enc, newline="") as f:
                reader = csv.DictReader(f)
                headers = reader.fieldnames or []
                rows = list(reader)
            break
        except Exception:
            continue

    if not headers:
        respond(f"Could not read columns from {os.path.basename(path)}.")
        return

    total_rows = len(rows)
    total_cols = len(headers)
    missing_summary = []
    numeric_summary = []

    for col in headers:
        values = [r.get(col, "") for r in rows]
        missing = sum(
            1 for v in values
            if v is None or str(v).strip() == "" or str(v).strip().lower() in ("nan", "null", "none")
        )
        if missing > 0:
            missing_summary.append(f"  - {col}: {missing} missing")

        nums = []
        for v in values:
            if v is None:
                continue
            try:
                nums.append(float(str(v).replace(",", "").strip()))
            except ValueError:
                pass
        if nums and len(nums) >= max(1, int(total_rows * 0.5)):
            numeric_summary.append(
                f"  - {col}: avg={statistics.mean(nums):.2f}, min={min(nums):.2f}, max={max(nums):.2f}"
            )

    report_lines = [
        f"CSV Insights: {os.path.basename(path)}",
        f"Location: {path}",
        f"Shape: {total_rows:,} rows x {total_cols} columns",
        f"Columns: {', '.join(headers[:12])}" + (" ..." if len(headers) > 12 else ""),
    ]

    if missing_summary:
        report_lines.append("Missing Values:\n" + "\n".join(missing_summary[:6]))
    else:
        report_lines.append("Missing Values: None (clean dataset!)")

    if numeric_summary:
        report_lines.append("Numeric Highlights:\n" + "\n".join(numeric_summary[:5]))

    full_report = "\n".join(report_lines)
    spoken = (
        f"{os.path.basename(path)} has {total_rows} rows and {total_cols} columns. "
        + (f"There are missing values in {len(missing_summary)} columns." if missing_summary else "There are no missing values.")
    )
    respond(full_report, speak_text=spoken)


def summarize_pdf_file(name):
    if not PYPDF_AVAILABLE:
        respond("Install pypdf (`pip install pypdf`) to summarize PDF files.")
        return

    clean_name = re.sub(r"\b(pdf|file|the|my|document|doc)\b", "", name.lower()).strip()
    matches = search_local_matches(clean_name, item_type="pdf")
    if not matches:
        respond(f"Couldn't find a PDF file matching '{clean_name or 'any'}'.")
        return

    picked = pick_match(matches, clean_name or "PDF")
    if not picked:
        return
    _, path = picked

    set_status("Reading PDF...")
    try:
        reader = PdfReader(path)
        num_pages = len(reader.pages)
        text_chunks = []
        for page in reader.pages[:15]:
            txt = page.extract_text() or ""
            if txt.strip():
                text_chunks.append(txt.strip())
        full_text = "\n".join(text_chunks)
    except Exception as e:
        respond(f"Could not read {os.path.basename(path)}: {e}")
        return

    if not full_text.strip():
        respond(f"{os.path.basename(path)} ({num_pages} pages) appears to be scanned images without selectable text.")
        return

    word_count = len(full_text.split())

    if CONFIG.get("gemini_api_key", "").strip():
        set_status("Summarizing PDF with AI...")
        ai_summary = call_gemini_api(
            f"Summarize this PDF ({os.path.basename(path)}, {num_pages} pages) into 4 concise bullet points:\n\n"
            + full_text[:12000]
        )
        respond(
            f"PDF Summary: {os.path.basename(path)} ({num_pages} pages, ~{word_count:,} words)\n\n{ai_summary}",
            speak_text=f"Here is the summary of {os.path.basename(path)}. {ai_summary}",
        )
    else:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", full_text)) if len(s.strip()) > 35]
        preview = "\n".join(f"- {s}" for s in sentences[:4])
        respond(
            f"PDF Overview: {os.path.basename(path)} ({num_pages} pages, ~{word_count:,} words)\n\n{preview}\n\n"
            "(Add a Gemini API key in assistant_config.json for deeper AI summaries.)",
            speak_text=f"{os.path.basename(path)} has {num_pages} pages and about {word_count} words. " + (sentences[0] if sentences else ""),
        )


# ==============================================================================
# POMODORO & TIMERS
# ==============================================================================
def start_timer(minutes, label="Timer"):
    seconds = max(1, int(round(minutes * 60)))
    respond(f"{label} started for {minutes:g} minute{'s' if minutes != 1 else ''}.")

    def _countdown():
        time.sleep(seconds)
        respond(f"Time is up! Your {label} ({minutes:g} min) has finished.")
        if winsound:
            for freq in (880, 1046):
                try:
                    winsound.Beep(freq, 250)
                except Exception:
                    break

    threading.Thread(target=_countdown, daemon=True).start()


# ==============================================================================
# WEBSITE & SELENIUM AUTOMATION
# ==============================================================================
def copy_to_clipboard(text):
    system = platform.system()
    try:
        if system == "Windows":
            subprocess.run(["clip"], input=text, text=True, check=True)
            return True
        elif system == "Darwin":
            subprocess.run(["pbcopy"], input=text, text=True, check=True)
            return True
    except Exception:
        pass
    return False


def read_clipboard():
    try:
        if platform.system() == "Windows":
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
            return out.strip()
    except Exception:
        pass
    return ""


def clean_site_name(name):
    cleaned = re.sub(r"\b(the|my|official|website|web site|webpage|web page|site|page)\b", "", name.lower())
    return re.sub(r"\s+", " ", cleaned).strip(" ,;?.!")


def is_known_desktop_app(name):
    name = name.strip().lower()
    return name in WINDOWS_APPS or name in MAC_APPS


def _check_url_live(url):
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=2.0):
            return url
    except urllib.error.HTTPError as e:
        if e.code in (403, 405, 429):
            return url
    except Exception:
        pass
    return None


def resolve_website_url(raw_name, probe_domains=True):
    cleaned = clean_site_name(raw_name)
    if not cleaned:
        return None
    slug = re.sub(r"[^a-z0-9]", "", cleaned)

    if slug in WEBSITES:
        return WEBSITES[slug]

    if "." in cleaned and " " not in cleaned and not cleaned.endswith(FILE_EXTENSIONS):
        return cleaned if cleaned.startswith(("http://", "https://")) else f"https://{cleaned}"

    if probe_domains and slug:
        tlds = [".com", ".org", ".io", ".net", ".ai", ".pk"]
        candidates = [f"https://www.{slug}{tld}" for tld in tlds]
        with ThreadPoolExecutor(max_workers=len(candidates)) as pool:
            results = list(pool.map(_check_url_live, candidates))
        for valid_url in results:
            if valid_url:
                return valid_url
    return None


def _find_visible_search_box(driver):
    try:
        active = driver.switch_to.active_element
        if active and active.tag_name.lower() in ("input", "textarea"):
            if active.is_displayed() and active.is_enabled():
                return active
    except Exception:
        pass

    for selector in SEARCH_INPUT_SELECTORS:
        try:
            for el in driver.find_elements(By.CSS_SELECTOR, selector):
                if el.is_displayed() and el.is_enabled():
                    size = el.size
                    if size.get("width", 0) > 40 and size.get("height", 0) > 15:
                        return el
        except Exception:
            continue
    return None


def _wait_for_search_box(driver, timeout=2.5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        box = _find_visible_search_box(driver)
        if box:
            return box
        time.sleep(0.25)
    return None


def _open_search_bar_if_collapsed(driver):
    for selector in SEARCH_TOGGLE_SELECTORS:
        try:
            for el in driver.find_elements(By.CSS_SELECTOR, selector):
                if not el.is_displayed():
                    continue
                size = el.size
                if size.get("width", 0) == 0 or size.get("height", 0) == 0:
                    continue
                try:
                    el.click()
                except Exception:
                    driver.execute_script(
                        "const t = arguments[0].closest('button, a, [role=\"button\"]') || arguments[0]; t.click();",
                        el,
                    )
                box = _wait_for_search_box(driver, timeout=1.5)
                if box:
                    return box
        except Exception:
            continue

    try:
        body = driver.find_element(By.TAG_NAME, "body")
        body.send_keys("/")
        box = _wait_for_search_box(driver, timeout=1.0)
        if box:
            return box
        body.send_keys(Keys.CONTROL, "k")
        box = _wait_for_search_box(driver, timeout=1.0)
        if box:
            return box
    except Exception:
        pass

    return None


def search_inside_website(site_url, topics):
    """Search a website using the same persistent Chrome tab and driver."""
    driver = get_browser_driver()
    if driver is None:
        respond("Persistent browser automation needs Selenium. Opening the website instead.")
        open_url(site_url)
        return

    with _browser_lock:
        try:
            for topic in topics:
                # Keep the same tab and same driver for every search topic.
                driver.get(site_url)
                time.sleep(2.0)

                search_box = _wait_for_search_box(driver, timeout=3.0)
                if not search_box:
                    search_box = _open_search_bar_if_collapsed(driver)

                if search_box:
                    try:
                        search_box.click()
                    except Exception:
                        driver.execute_script("arguments[0].click();", search_box)

                    time.sleep(0.2)
                    try:
                        search_box.clear()
                    except Exception:
                        pass
                    search_box.send_keys(topic)
                    search_box.send_keys(Keys.RETURN)
                    time.sleep(1.0)
                else:
                    respond(
                        f"Opened {site_url}, but could not locate its search box for '{topic}'."
                    )
        except Exception as e:
            respond(f"Browser automation error: {e}")


# ==============================================================================
# COMMAND PARSING & EXECUTION
# ==============================================================================
def split_commands(query):
    if re.match(r"^(?:download|install)\s+https?://", query.strip(), flags=re.I):
        return [query.strip()]

    if parse_whatsapp_chat_command(query)[0]:
        return [query.strip()]

    query = re.sub(r"\b(please|kindly)\b", "", query, flags=re.I).strip()
    query = re.sub(r"^(?:i want to|i wanted to|can you|could you)\s+", "", query, flags=re.I).strip()
    raw_parts = re.split(
        r"\s*(?:,|;|\band then\b|\bthen\b|\band also\b|\balso\b|\band\b)\s*",
        query,
        flags=re.I,
    )
    raw_parts = [p.strip() for p in raw_parts if p.strip()]
    if len(raw_parts) <= 1:
        return raw_parts

    merged = [raw_parts[0]]
    for part in raw_parts[1:]:
        prev = merged[-1]
        part_low = part.lower()
        prev_low = prev.lower()
        starts_new_task = any(part_low.startswith(s) for s in NEW_TASK_STARTERS)

        prev_open_match = re.match(r"^(?:open|go to|visit|launch|start)\s+(.+)$", prev_low)
        is_followup_ask = bool(re.match(r"^(?:(?:inside\s+it|in\s+it|there)\s+)?(?:ask|search|find|look up|play)\b", part_low))

        if prev_open_match and is_followup_ask:
            target_part = prev_open_match.group(1).strip()
            is_browser = target_part in ("chrome", "google chrome", "edge", "microsoft edge", "firefox", "brave", "browser")
            is_local_only = (
                target_part.startswith(("folder ", "pdf ", "csv ", "file "))
                or (is_known_desktop_app(target_part) and not is_browser)
            )
            if not is_local_only and not re.search(r"\b(ask|search|find|play)\b", prev_low):
                merged[-1] = f"{prev} and {part}"
                continue

        prev_has_search = bool(re.search(r"\b(ask|search|find|look up)\b", prev_low))
        if prev_has_search and not starts_new_task:
            merged[-1] = f"{prev}, {part}"
            continue

        if not starts_new_task:
            merged[-1] = f"{prev}, {part}"
        else:
            merged.append(part)
    return merged


def split_search_topics(question_text):
    chunks = re.split(r"\s*(?:,|;|\band also\b|\bthen\b|\band\b)\s*", question_text.strip(), flags=re.I)
    topics = []
    for chunk in chunks:
        chunk = chunk.strip(" ,;?.")
        if not chunk:
            continue
        sub_parts = re.split(
            r"\s+(?=(?:what\s+is|what\s+are|how\s+to|how\s+does|who\s+is|why\s+is|explain|define)\b)",
            chunk,
            flags=re.I,
        )
        for sub in sub_parts:
            sub = re.sub(r"^(?:search|ask|find|look up)(?:\s+(?:for|about|that))?\s+", "", sub, flags=re.I).strip(" ,;?.")
            if len(sub) >= 2:
                topics.append(sub)
    return topics if topics else [question_text.strip()]


def parse_ask_command(query):
    patterns = [
        # "open chrome and search for microsoft azure"
        (
            r"^(?:open|go to|visit)\s+(.+?)\s+(?:and\s+)?(?:inside\s+it\s+|in\s+it\s+|there\s+)?(?:ask|search|find|look up|play)(?:\s+(?:inside\s+it|in\s+it|for|about|that|me|him|her|it|on\s+it))*\s+(.+)$",
            1, 2,
        ),
        # "in chrome search microsoft azure" / "on youtube search python"
        (
            r"^(?:in|on|using|from)\s+(?:my\s+)?(.+?)\s+(?:ask|search|find|look up|play)(?:\s+(?:for|about|that|me|up))*\s+(.+)$",
            1, 2,
        ),
        # "search chrome for microsoft azure" / "ask chatgpt what is ai"
        (
            r"^(?:ask|search)\s+(google chrome|chrome|microsoft edge|edge|firefox|brave|browser|google gemini|gemini|chat\s?gpt|google|youtube|wikipedia|github|geeks\s?for\s?geeks|geeksforgeeks|gfg|stack\s?overflow|w3schools)(?:\s+(?:for|about|to|that))?\s+(.+)$",
            1, 2,
        ),
        # "chrome search microsoft azure" / "youtube play lofi"
        (
            r"^(google chrome|chrome|microsoft edge|edge|firefox|brave|browser|google gemini|gemini|chat\s?gpt|google|youtube|wikipedia|github|geeks\s?for\s?geeks|geeksforgeeks|gfg|stack\s?overflow|w3schools)\s+(?:ask|search|find|look up|play)(?:\s+(?:for|about|to|that))?\s+(.+)$",
            1, 2,
        ),
        # "search microsoft azure in chrome"
        (
            r"^(?:ask|search|find|look up)(?:\s+for)?\s+(.+)\s+(?:in|on)\s+(?:my\s+)?(.+)$",
            2, 1,
        ),
    ]
    for pattern, site_grp, topic_grp in patterns:
        match = re.match(pattern, query.strip())
        if match:
            return match.group(site_grp).strip(), match.group(topic_grp).strip()
    return None, None

def _paste_in_gemini(question, copied):
    time.sleep(5)
    if copied:
        paste_key = "command" if platform.system() == "Darwin" else "ctrl"
        pyautogui.hotkey(paste_key, "v")
    else:
        pyautogui.write(question, interval=0.02)
    time.sleep(0.5)
    pyautogui.press("enter")


def handle_ask_command(platform_raw, question):
    cleaned_platform = clean_site_name(platform_raw)
    slug = re.sub(r"[^a-z0-9]", "", cleaned_platform)

    if slug in ("chrome", "googlechrome", "edge", "microsoftedge", "firefox", "brave", "browser"):
        slug = "google"
        cleaned_platform = "Google"

    if slug == "whatsapp":
        handle_whatsapp_chat_command(question)
        return

    if slug == "chatgpt":
        respond(f"Opening ChatGPT and asking: {question}")
        open_url(f"https://chatgpt.com/?q={quote_plus(question)}")
        return

    if slug in ("gemini", "googlegemini"):
        respond(f"Opening Google Gemini and asking: {question}")
        copied = copy_to_clipboard(question)
        open_url("https://gemini.google.com/app")
        if pyautogui:
            threading.Thread(target=_paste_in_gemini, args=(question, copied), daemon=True).start()
        return

    topics = split_search_topics(question)
    if len(topics) == 1:
        respond(f"Opening {cleaned_platform} and searching: {topics[0]}")
    else:
        respond(f"Opening {cleaned_platform} and searching {len(topics)} topics: {', '.join(topics)}")

    if slug in NATIVE_SEARCH_URLS:
        template = NATIVE_SEARCH_URLS[slug]
        for topic in topics:
            open_url(template.format(q=quote_plus(topic)))
            time.sleep(0.4)
        return

    site_url = resolve_website_url(cleaned_platform, probe_domains=True)
    if site_url:
        threading.Thread(target=search_inside_website, args=(site_url, topics), daemon=True).start()
    else:
        respond(f"Couldn't locate website '{cleaned_platform}'. Searching Google instead.")
        for topic in topics:
            open_url(f"https://www.google.com/search?q={quote_plus(cleaned_platform + ' ' + topic)}")
            time.sleep(0.4)


def find_windows_start_menu_app(app_name):
    start_menu_dirs = [
        os.path.join(os.environ.get("PROGRAMDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
        os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
    ]
    for directory in start_menu_dirs:
        if not os.path.exists(directory):
            continue
        for root, _, files in os.walk(directory):
            for file in files:
                if file.lower().endswith(".lnk") and app_name in file.lower():
                    return os.path.join(root, file)
    return None


def open_application(app_name):
    app_name = app_name.strip().lower()
    system = platform.system()

    # Route Chrome through our persistent Selenium session. Do not launch a
    # separate Chrome process for every voice command.
    if app_name in ("chrome", "google chrome", "browser"):
        driver = get_browser_driver()
        if driver is not None:
            respond("Chrome is ready. I will reuse this same tab for web commands.")
            return True
        # If Selenium is unavailable, fall through to the normal app launcher.

    if system == "Windows":
        if app_name == "whatsapp" and is_whatsapp_desktop_installed():
            respond("Opening WhatsApp.")
            try:
                os.startfile("whatsapp://")
            except Exception:
                subprocess.Popen('start "" "whatsapp:"', shell=True)
            return True

        if app_name in WINDOWS_APPS:
            cmd = WINDOWS_APPS[app_name]
            try:
                respond(f"Opening {app_name}.")
                subprocess.Popen(f'start "" "{cmd}"', shell=True)
                return True
            except Exception:
                pass

        shortcut = find_windows_start_menu_app(app_name)
        if shortcut:
            shortcut_name = os.path.splitext(os.path.basename(shortcut))[0]
            respond(f"Opening {shortcut_name}.")
            os.startfile(shortcut)
            return True

        if shutil.which(app_name):
            respond(f"Opening {app_name}.")
            subprocess.Popen([app_name])
            return True

    elif system == "Darwin":
        target = MAC_APPS.get(app_name, app_name.title())
        result = subprocess.run(["open", "-a", target], capture_output=True)
        if result.returncode == 0:
            respond(f"Opening {target}.")
            return True
    else:
        if shutil.which(app_name):
            respond(f"Opening {app_name}.")
            subprocess.Popen([app_name])
            return True
    return False


def handle_open_command(target):
    target = target.strip().lower()
    if not target:
        respond("What would you like me to open?")
        return

    force_website = bool(re.search(r"\b(website|web site|webpage|web page|site)\b", target))
    cleaned_site = clean_site_name(target)

    if force_website:
        url = resolve_website_url(cleaned_site, probe_domains=True)
        if url:
            respond(f"Opening {cleaned_site} website.")
            open_url(url)
        else:
            respond(f"Searching for {cleaned_site} website.")
            open_url(f"https://www.google.com/search?q={quote_plus(cleaned_site + ' official website')}")
        return

    if target.endswith(" pdf"):
        find_and_open(target[:-4].strip(), item_type="pdf")
        return
    if target.endswith(" csv"):
        find_and_open(target[:-4].strip(), item_type="csv")
        return
    if target.endswith(" folder"):
        find_and_open(target[:-7].strip(), item_type="folder")
        return

    if open_application(target):
        return

    known_url = resolve_website_url(cleaned_site, probe_domains=False)
    if known_url:
        respond(f"Opening {cleaned_site}.")
        open_url(known_url)
        return

    if find_and_open(target, item_type="all", silent_if_missing=True):
        return

    probed_url = resolve_website_url(cleaned_site, probe_domains=True)
    if probed_url:
        respond(f"Opening {cleaned_site}.")
        open_url(probed_url)
    else:
        respond(f"Searching Google for {target}.")
        open_url(f"https://www.google.com/search?q={quote_plus(target)}")


def execute_single_command(raw_cmd):
    raw_cmd = raw_cmd.strip()
    cmd = raw_cmd.lower().strip(" ?!.,")
    if not cmd:
        return None

    url_dl = re.match(r"^(?:please\s+)?(?:download|install)\s+(https?://\S+)$", raw_cmd, flags=re.I)
    if url_dl:
        handle_download_command(url_dl.group(1))
        return None

    cleaned_raw = re.sub(r"^(?:i want to|i wanted to|can you|could you|please|kindly)\s+", "", raw_cmd.strip(" ?!.,"), flags=re.I).strip()
    cmd = cleaned_raw.lower()

    if handle_whatsapp_contact_command(cmd):
        return None

    wa_contact, wa_message = parse_whatsapp_chat_command(cleaned_raw)
    if wa_contact:
        handle_whatsapp_chat_command(wa_contact, wa_message)
        return None

    if handle_alarm_command(cmd):
        return None

    if handle_power_command(cmd):
        return None

    dl_match = re.match(r"^(?:download|install)(?:\s+and\s+install)?\s+(.+)$", cmd)
    if dl_match:
        handle_download_command(dl_match.group(1).strip())
        return None

    rm_match = re.match(r"^(?:delete|uninstall|remove)\s+(.+)$", cmd)
    if rm_match:
        handle_uninstall_command(rm_match.group(1).strip())
        return None

    if not cmd.startswith(("open ", "launch ", "go to ", "visit ")):
        is_time_query = (
            cmd in ("time", "the time", "current time", "time now", "time right now")
            or bool(re.search(
                r"\b(?:what(?:'s| is)?\s+(?:the\s+)?time|what\s+time\s+is\s+it|current\s+time|time\s+(?:right\s+now|now)|tell\s+(?:me\s+)?(?:the\s+)?time)\b",
                cmd,
            ))
        )
        if is_time_query:
            str_time = datetime.datetime.now().strftime("%I:%M %p")
            respond(f"The current time is {str_time}.")
            return None

        is_date_query = (
            cmd in ("date", "today date", "todays date", "today's date", "what day is today")
            or bool(re.search(
                r"\b(?:what(?:'s| is)?\s+(?:the\s+)?(?:date|day)|today'?s?\s+date|current\s+date|tell\s+(?:me\s+)?(?:the\s+)?date)\b",
                cmd,
            ))
        )
        if is_date_query:
            str_date = datetime.datetime.now().strftime("%A, %B %d, %Y")
            respond(f"Today is {str_date}.")
            return None

    routine_key = re.sub(r"^(?:start|run|activate|launch)\s+", "", cmd).strip()
    routines = CONFIG.get("routines", {})
    if routine_key in routines:
        respond(f"Launching routine: {routine_key.title()}")
        run_query(routines[routine_key])
        return None

    if re.search(r"\b(my screen|on screen|this screen|screenshot|see screen)\b", cmd):
        analyze_screen(cmd)
        return None

    if "clipboard" in cmd:
        clip_text = read_clipboard()
        if not clip_text:
            respond("Your clipboard is empty.")
            return None
        if CONFIG.get("gemini_api_key", "").strip():
            reply = call_gemini_api(f"User request: {cmd}\n\nText:\n{clip_text[:6000]}")
            copy_to_clipboard(reply or "")
            respond(f"{reply}\n\n(Copied result to clipboard!)")
        else:
            words = len(clip_text.split())
            respond(f"Clipboard has {words} words and {len(clip_text)} characters.\nPreview: {clip_text[:240]}")
        return None

    if re.match(r"^(?:analyze|analyse|inspect|describe|check|summarize)\s+.*csv\b", cmd) or re.match(
        r"^(?:analyze|analyse|inspect|describe)\s+(?:file\s+)?(.+)$", cmd
    ):
        target = re.sub(r"^(?:analyze|analyse|inspect|describe|check|summarize)\s+", "", cmd).strip()
        if "pdf" in target:
            summarize_pdf_file(target)
        else:
            analyze_csv_file(target)
        return None

    if re.match(r"^(?:summarize|summary of|read)\s+.*pdf\b", cmd) or cmd.startswith("summarize pdf"):
        target = re.sub(r"^(?:summarize|summary of|read)\s+", "", cmd).strip()
        summarize_pdf_file(target)
        return None

    if "pomodoro" in cmd:
        start_timer(25, label="Pomodoro Focus Session")
        return None

    timer_match = re.search(r"(?:timer|remind me)\s+(?:for\s+)?(\d+(?:\.\d+)?)\s*(min|minute|minutes|sec|second|seconds)", cmd)
    if timer_match:
        val = float(timer_match.group(1))
        unit = timer_match.group(2)
        mins = val / 60.0 if unit.startswith("sec") else val
        start_timer(mins, label="Timer")
        return None

    cmd = re.sub(r"^(?:launch|start|go to|visit)\s+", "open ", cmd)

    if cmd in ("exit", "bye", "stop", "quit", "goodbye"):
        respond("Goodbye! Have a productive day.")
        return "EXIT"

    platform_raw, question = parse_ask_command(cmd)
    if platform_raw and question:
        handle_ask_command(platform_raw, question)
        return None

    if cmd.startswith("play "):
        media = cmd.replace("play ", "", 1).strip()
        respond(f"Playing {media} on YouTube.")
        open_url(f"https://www.youtube.com/results?search_query={quote_plus(media)}")
        return None

    if "wikipedia" in cmd and not cmd.startswith("open "):
        topic = cmd.replace("wikipedia", "").strip()
        try:
            result = wikipedia.summary(topic, sentences=2)
            respond(f"Wikipedia ({topic}):\n{result}", speak_text=result)
        except Exception:
            respond("Sorry, I couldn't find anything on Wikipedia for that.")
        return None

    if cmd.startswith("open folder"):
        find_and_open(cmd.replace("open folder", "", 1).strip(), item_type="folder")
        return None
    if cmd.startswith("open pdf"):
        find_and_open(cmd.replace("open pdf", "", 1).strip(), item_type="pdf")
        return None
    if cmd.startswith("open csv"):
        find_and_open(cmd.replace("open csv", "", 1).strip(), item_type="csv")
        return None
    if cmd.startswith("open file"):
        find_and_open(cmd.replace("open file", "", 1).strip(), item_type="file")
        return None
    if cmd.startswith("open "):
        handle_open_command(cmd.replace("open ", "", 1).strip())
        return None

    if "joke" in cmd:
        respond(pyjokes.get_joke())
        return None

    explicit_search = re.match(r"^(?:search|find|look up|google)(?:\s+for)?\s+(.+)$", cmd)
    if not explicit_search and CONFIG.get("gemini_api_key", "").strip():
        set_status("Thinking...")
        reply = call_gemini_api(
            f"You are {CONFIG.get('assistant_name', 'NovaDesk AI')}, a smart, concise desktop AI assistant. "
            f"Reply helpfully in 2-4 sentences (match the user's language, English or Urdu/Roman Urdu). User: {cmd}"
        )
        if reply:
            respond(reply)
            return None

    clean_query = explicit_search.group(1).strip() if explicit_search else cmd
    if len(clean_query) >= 2:
        respond(f"Searching Google for: {clean_query}")
        open_url(f"https://www.google.com/search?q={quote_plus(clean_query)}")
    else:
        respond("Sorry, I didn't understand that. Try again.")
    return None


def run_query(query):
    commands = split_commands(query)
    if not commands:
        return None

    set_status("Working...")
    try:
        # Execute combined voice commands in order. This matters for sequences
        # such as "open Chrome and search ChatGPT" because the browser must be
        # ready before the search navigates it.
        for sub_cmd in commands:
            result = execute_single_command(sub_cmd)
            if result == "EXIT":
                return "EXIT"
    finally:
        set_status("Ready")
    return None
