# ◆ ORVYN

**A biometric, push-to-talk Windows 11 desktop AI assistant for OS hardware control, installed app launching, and browser automation.**

ORVYN is a Python-based desktop voice agent triggered via a global `Ctrl + O` hotkey. It combines offline ECAPA-TDNN speaker biometric authentication, direct multimodal Gemini audio tool calling, neural British speech synthesis with local ONNX fallback, Playwright Brave automation, and native Windows 11 system control.

Built with Python, Google GenAI SDK (`gemini-3.5-flash-lite`), SpeechBrain, Edge-TTS, Kokoro-ONNX, Playwright, and Pydantic.

---

## Features

- **Offline Voice Biometrics:** Verifies speaker identity locally using SpeechBrain's `spkrec-ecapa-voxceleb` (ECAPA-TDNN) with sliding-window voiced-energy filtering and adaptive anchor updates across English and Urdu speech.
- **Direct Multimodal Audio Routing:** Sends 16kHz mono PCM audio directly to Gemini (`gemini-3.5-flash-lite` with automatic model fallback), avoiding an extra speech-to-text round-trip.
- **Resilient Neural Speech Synthesis:** Synthesizes responses using `en-GB-RyanNeural` (`edge-tts`) over an IPv4-enforced event loop, with automatic fallback to local offline **Kokoro-ONNX** (`bm_george`) when offline or DNS-restricted.
- **Windows 11 System & Hardware Control:** Adjusts screen brightness via WMI, controls master volume, toggles Dark/Light mode, captures Desktop screenshots, checks battery/RAM telemetry, opens `ms-settings:` deep links, connects to WPA2 Wi-Fi networks via `netsh`, and executes power actions (`lock`, `sleep`, `restart`, `shutdown`).
- **Dynamic Windows App Launcher:** Resolves and launches `.exe` utilities, Start Menu `.lnk` shortcuts, and Microsoft Store UWP apps (`shell:AppsFolder` via `Get-StartApps`) such as WhatsApp, Upwork, VS Code, and File Explorer.
- **Persistent Brave Browser Automation:** Uses Playwright with a persistent user profile to open websites, search directly inside YouTube, Google, GitHub, LinkedIn, and Upwork, and draft Gmail messages (with automatic CV/file attachment lookup) or X posts.
- **Silent Background Daemon:** Runs windowless (`pythonw.exe`) on Windows startup, stays silent until the first `Ctrl + O` wake press, and supports voice-controlled `restart` and `exit` lifecycle commands.

---

## Technology Stack

| Technology | Purpose |
| :--- | :--- |
| **Python 3.11+** | Core application, audio pipeline, and tool orchestration |
| **Google GenAI SDK** | Multimodal audio understanding and function calling (`gemini-3.5-flash-lite`) |
| **SpeechBrain & PyTorch** | Offline ECAPA-TDNN speaker embedding extraction and cosine verification |
| **Edge-TTS & Kokoro-ONNX** | Online British neural TTS with local ONNX CPU fallback |
| **Playwright** | Persistent Brave browser automation |
| **SoundDevice & NumPy** | 16kHz PCM audio capture with pre-buffer and Windows driver/sample-rate fallback |
| **PowerShell, WMI & ctypes** | Native Windows 11 hardware, settings, Wi-Fi, and app control |
| **Pydantic Settings** | Type-safe `.env` configuration management |

---

## How It Works

```text
Push-to-Talk Hotkey (Ctrl + O)
        |
        v
16kHz Audio Capture (Pre-buffer + Release Debounce)
        |
        v
Offline ECAPA-TDNN Speaker Verification
        |
        +--> [Rejected] --> Spoken Access Denied
        |
        v [Verified]
Gemini Multimodal Agent (Audio + Tool Declarations)
        |
        +--> Windows OS / Hardware / UWP Apps (PowerShell, WMI, netsh)
        +--> Brave Browser Automation (Playwright)
        +--> Live Web Search & News RSS (DDGS, feedparser)
        |
        v
Neural TTS Response (Edge-TTS Ryan -> Kokoro-ONNX Fallback)
```

---

## Supported Voice Commands (`Ctrl + O`)

| Category | Example Spoken Command | Action Executed |
| :--- | :--- | :--- |
| **Installed Apps** | *"Open WhatsApp"* / *"Open Upwork app"* / *"Open File Explorer"* | Launches desktop `.exe`, Start Menu `.lnk`, or UWP `shell:AppsFolder` apps |
| **Web & Search** | *"Open YouTube and search for AI engineering"* | Navigates Brave directly to YouTube, Google, LinkedIn, or Upwork search results |
| **Email & Social** | *"Draft an email in Gmail to [email] and attach my CV"* | Opens Gmail compose in Brave, fills fields, and attaches `Resume.pdf` |
| **Hardware Control** | *"Set screen brightness to 50%"* / *"Turn volume up"* | Updates laptop WMI brightness, master audio volume, or Windows theme |
| **Settings & Wi-Fi** | *"Open Bluetooth settings"* / *"Connect to Wi-Fi [SSID]"* | Opens `ms-settings:` pages or registers and connects WPA2 Wi-Fi profiles |
| **System & Power** | *"System status"* / *"Take a screenshot"* / *"Lock my PC"* | Reports battery & RAM, saves Desktop screenshot, or runs power commands |
| **Live Information** | *"What are the latest technology headlines?"* | Fetches Google News RSS or DuckDuckGo results and reads them aloud |
| **Assistant Lifecycle** | *"Restart Orvyn"* / *"Orvyn go offline"* | Reloads or terminates the background assistant after spoken confirmation |

---

## Getting Started

### 1. Clone the Repository
```powershell
git clone [https://github.com/Tarikh792/Orvyn.git](https://github.com/Tarikh792/Orvyn.git)
cd Orvyn
```

### 2. Create a Virtual Environment
```powershell
python -m venv .venv
```
On Windows PowerShell:
```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. Install Dependencies
```powershell
python -m pip install -r requirements.txt
```

### 4. Configure Your Environment
Copy `.env.example` to `.env` and provide your own Gemini API key:
```env
GEMINI_API_KEY=your_actual_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
PUSH_TO_TALK_KEY=ctrl+o
BIOMETRIC_ENABLED=true
BIOMETRIC_THRESHOLD=0.38
VOICEPRINT_PATH=data/owner_voiceprint.npy
DEFAULT_CV_PATH=data/Resume.pdf
MEDIA_SEARCH_DIRS=Pictures,Desktop,Downloads
TTS_VOICE=en-GB-RyanNeural
```
Never commit your `.env` file, voiceprint (`data/owner_voiceprint.npy`), or `browser_data/` directory.

### 5. Enroll Your Voiceprint
```powershell
python enroll_voice.py
```

### 6. Launch ORVYN
```powershell
python main.py
```

---

## Design Notes & Limitations

- **Windows 11 Target:** System controls (`WmiMonitorBrightnessMethods`, `ms-settings:`, `netsh wlan`, `shell:AppsFolder`, and `keyboard` global hooks) are built specifically for Windows 11.
- **External Monitors:** WMI brightness control adjusts internal laptop panels; external monitors fall back to opening Windows Display Settings.
- **Biometric Threshold:** Cosine similarity threshold (`0.38` default) balances fast push-to-talk acceptance with rejection of imposter voices; changing microphones may require re-running `enroll_voice.py`.
- **Browser Sessions:** Gmail and X automation reuse a persistent Brave profile (`browser_data/brave_profile`) and require a one-time manual sign-in.

---

## Project Structure

```text
Orvyn/
├── main.py              # Push-to-talk loop, silent daemon boot, and lifecycle controller
├── config.py            # Pydantic BaseSettings environment configuration
├── enroll_voice.py      # Multi-anchor ECAPA-TDNN voiceprint enrollment script
├── assets/
│   └── ORVYN.mp4        # 60-second project demo video
├── audio/
│   ├── __init__.py
│   ├── recorder.py      # 16kHz PCM capture with pre-buffer & Windows driver fallback
│   ├── biometrics.py    # Offline ECAPA-TDNN speaker verification & adaptive updates
│   └── tts.py           # Edge-TTS (en-GB-RyanNeural) + offline Kokoro-ONNX fallback
├── agent/
│   ├── __init__.py
│   ├── brain.py         # Multimodal Gemini agent with live clock & tool routing
│   └── tools.py         # Windows OS controls, UWP launcher, & Playwright Brave tools
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

---

## Future Improvements

- Wake-word detection option alongside `Ctrl + O` push-to-talk
- Multi-step task chaining with confirmation prompts for destructive system commands
- Structured command execution telemetry and latency logging
- Optional system tray status indicator for background daemon state

---

## 🎬 Project Demo

Watch ORVYN in action — offline voice biometric verification, Windows 11 hardware & app control, Brave browser automation, and neural British speech synthesis.

https://github.com/Tarikh792/Orvyn/raw/main/assets/ORVYN%20DEMO.mp4

---

## Author

**Syed Ali Tarikh**  
GitHub: [@Tarikh792](https://github.com/Tarikh792)  
Built as part of a practical AI Engineering portfolio.