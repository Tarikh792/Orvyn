import ctypes
import html
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus
import feedparser
from ddgs import DDGS
from playwright.sync_api import sync_playwright, BrowserContext, Page
from config import settings

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def _find_brave_exe() -> str | None:
    """Locate Brave browser executable on Windows."""
    candidates = [
        Path(r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"),
        Path(r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe"),
        Path.home() / r"AppData\Local\BraveSoftware\Brave-Browser\Application\brave.exe",
    ]
    for path in candidates:
        if path.exists():
            return str(path)
    return None


class BrowserSession:
    """Persistent Brave session that auto-recovers if the user closes the window."""

    def __init__(self) -> None:
        self._pw = None
        self._context: BrowserContext | None = None

    def _launch(self) -> BrowserContext:
        if self._pw is None:
            self._pw = sync_playwright().start()
        brave_path = _find_brave_exe()
        profile_dir = settings.browser_profile_dir.resolve()
        profile_dir.mkdir(parents=True, exist_ok=True)

        launch_kwargs: dict = {
            "user_data_dir": str(profile_dir),
            "headless": False,
            "args": ["--start-maximized", "--disable-blink-features=AutomationControlled"],
            "no_viewport": True,
        }
        if brave_path:
            launch_kwargs["executable_path"] = brave_path

        self._context = self._pw.chromium.launch_persistent_context(**launch_kwargs)
        return self._context

    def get_page(self) -> Page:
        try:
            if self._context is None:
                self._launch()
            pages = self._context.pages
            return pages[0] if pages else self._context.new_page()
        except Exception:
            self._context = None
            ctx = self._launch()
            pages = ctx.pages
            return pages[0] if pages else ctx.new_page()


_browser = BrowserSession()


def _run_powershell(script: str) -> str:
    """Execute a silent PowerShell command without flashing a console window."""
    res = subprocess.run(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
        creationflags=CREATE_NO_WINDOW,
    )
    return (res.stdout or res.stderr or "").strip()


def _find_local_file(query_name: str) -> Path | None:
    """Search data/, Pictures, Desktop, and Downloads for a matching filename."""
    target = query_name.lower().strip()
    if target in ("cv", "resume", "my cv", "my resume") and settings.default_cv_path.exists():
        return settings.default_cv_path.resolve()

    direct = Path(query_name)
    if direct.exists() and direct.is_file():
        return direct.resolve()

    search_dirs = [Path("data")] + settings.get_search_paths()
    for folder in search_dirs:
        if not folder.exists():
            continue
        for file_path in folder.iterdir():
            if file_path.is_file() and target in file_path.name.lower():
                return file_path.resolve()
    return None


# ==================== WEB & BROWSER TOOLS ====================

def open_website(url_or_name: str, search_query: str = "") -> str:
    """Open any website in Brave (YouTube, Google, Gemini, GitHub, LinkedIn, Upwork, Gmail, X/Twitter, ChatGPT, etc.) and optionally search directly inside YouTube, Google, GitHub, LinkedIn, or Upwork."""
    key = url_or_name.lower().strip()
    q = search_query.strip()

    if q:
        encoded = quote_plus(q)
        search_routes = {
            "youtube": f"https://www.youtube.com/results?search_query={encoded}",
            "google": f"https://www.google.com/search?q={encoded}",
            "github": f"https://github.com/search?q={encoded}",
            "linkedin": f"https://www.linkedin.com/jobs/search/?keywords={encoded}",
            "upwork": f"https://www.upwork.com/nx/search/jobs/?q={encoded}",
            "play store": f"https://play.google.com/store/search?q={encoded}&c=apps",
            "google play store": f"https://play.google.com/store/search?q={encoded}&c=apps",
        }
        target = search_routes.get(key, f"https://www.google.com/search?q={encoded}")
        page = _browser.get_page()
        page.goto(target, wait_until="domcontentloaded")
        return f"Searched {url_or_name} for '{q}' in Brave."

    shortcuts = {
        "google": "https://www.google.com",
        "gemini": "https://gemini.google.com",
        "chatgpt": "https://chatgpt.com",
        "youtube": "https://www.youtube.com",
        "github": "https://github.com",
        "linkedin": "https://www.linkedin.com",
        "upwork": "https://www.upwork.com",
        "fiverr": "https://www.fiverr.com",
        "gmail": "https://mail.google.com",
        "twitter": "https://x.com",
        "x": "https://x.com",
        "whatsapp web": "https://web.whatsapp.com",
        "play store": "https://play.google.com/store",
        "google play store": "https://play.google.com/store",
    }
    target = shortcuts.get(
        key, url_or_name if url_or_name.startswith("http") else f"https://www.{key}.com"
    )
    page = _browser.get_page()
    page.goto(target, wait_until="domcontentloaded")
    return f"Opened {target} in Brave."


def compose_tweet(text: str, image_name: str = "", auto_post: bool = False) -> str:
    """Open X (Twitter) in Brave, write a tweet, optionally attach an image by name, and optionally post."""
    page = _browser.get_page()
    page.goto("https://x.com/compose/post", wait_until="domcontentloaded")
    page.wait_for_timeout(2000)

    textbox = page.locator('[data-testid="tweetTextarea_0"]').first
    if not textbox.is_visible():
        return "X login required. Please log into X in Brave once, then retry."

    textbox.click()
    textbox.fill(text)

    attached_msg = ""
    if image_name:
        img_path = _find_local_file(image_name)
        if not img_path:
            return f"Tweet drafted, but could not find image matching '{image_name}'."
        file_input = page.locator('input[type="file"][accept*="image"]').first
        file_input.set_input_files(str(img_path))
        page.wait_for_timeout(1200)
        attached_msg = f" with image '{img_path.name}'"

    if auto_post:
        page.locator('[data-testid="tweetButton"]').first.click()
        return f"Posted tweet{attached_msg}."

    return f"Drafted tweet{attached_msg} in Brave."


def compose_gmail(
    recipient: str,
    subject: str,
    body: str,
    attachment_name: str = "",
    auto_send: bool = False,
) -> str:
    """Open Gmail in Brave, fill To, Subject, Body, attach CV or named file, and optionally send."""
    page = _browser.get_page()
    page.goto("https://mail.google.com/mail/?view=cm&fs=1", wait_until="domcontentloaded")
    page.wait_for_timeout(2500)

    to_box = page.locator('input[aria-label="To recipients"], textarea[name="to"]').first
    if not to_box.is_visible():
        return "Gmail login required. Please sign into Gmail in Brave once, then retry."

    to_box.fill(recipient)
    page.keyboard.press("Enter")
    page.locator('input[name="subjectbox"]').first.fill(subject)

    body_box = page.locator('div[aria-label="Message Body"]').first
    body_box.click()
    body_box.fill(body)

    attached_msg = ""
    if attachment_name:
        file_path = _find_local_file(attachment_name)
        if not file_path:
            return f"Email drafted, but could not find file matching '{attachment_name}'."
        file_input = page.locator('input[type="file"][name="Filedata"]').first
        file_input.set_input_files(str(file_path))
        page.wait_for_timeout(1500)
        attached_msg = f" with '{file_path.name}' attached"

    if auto_send:
        page.locator('div[role="button"][aria-label*="Send"]').first.click()
        return f"Sent Gmail to {recipient}{attached_msg}."

    return f"Drafted Gmail to {recipient}{attached_msg} in Brave."


def search_web(query: str) -> str:
    """Search live information on the web via DuckDuckGo to read facts/answers aloud."""
    with DDGS() as ddgs:
        results = list(ddgs.text(query, max_results=4))
    if not results:
        return "No web results found."
    return "\n".join(f"- {r['title']}: {r['body']}" for r in results)


def get_latest_news(topic: str = "technology") -> str:
    """Fetch top 5 news headlines on any topic via Google News RSS."""
    rss_url = f"https://news.google.com/rss/search?q={topic.replace(' ', '+')}&hl=en-PK&gl=PK&ceid=PK:en"
    feed = feedparser.parse(rss_url)
    entries = feed.entries[:5]
    if not entries:
        return "No headlines found."
    return "\n".join(f"{i}. {e.title}" for i, e in enumerate(entries, start=1))


# ==================== JARVIS WINDOWS SYSTEM CONTROL & ALL-APPS LAUNCHER ====================

def open_windows_settings(section: str = "main") -> str:
    """Open Windows Settings or any specific page: main, wifi, bluetooth, display, sound, battery, power, apps, startup, privacy, microphone, camera, update, personalization, theme, storage, accounts, gaming, about."""
    uris = {
        "main": "ms-settings:",
        "settings": "ms-settings:",
        "wifi": "ms-settings:network-wifi",
        "wi-fi": "ms-settings:network-wifi",
        "network": "ms-settings:network-status",
        "ethernet": "ms-settings:network-ethernet",
        "vpn": "ms-settings:network-vpn",
        "hotspot": "ms-settings:network-mobilehotspot",
        "bluetooth": "ms-settings:bluetooth",
        "devices": "ms-settings:connecteddevices",
        "display": "ms-settings:display",
        "brightness": "ms-settings:display",
        "sound": "ms-settings:sound",
        "audio": "ms-settings:sound",
        "notifications": "ms-settings:notifications",
        "battery": "ms-settings:batterysaver",
        "power": "ms-settings:powersleep",
        "apps": "ms-settings:appsfeatures",
        "installed apps": "ms-settings:appsfeatures",
        "default apps": "ms-settings:defaultapps",
        "startup": "ms-settings:startupapps",
        "privacy": "ms-settings:privacy",
        "microphone": "ms-settings:privacy-microphone",
        "camera": "ms-settings:privacy-webcam",
        "update": "ms-settings:windowsupdate",
        "windows update": "ms-settings:windowsupdate",
        "personalization": "ms-settings:personalization",
        "wallpaper": "ms-settings:personalization-background",
        "theme": "ms-settings:personalization-colors",
        "taskbar": "ms-settings:taskbar",
        "storage": "ms-settings:storagesense",
        "accounts": "ms-settings:yourinfo",
        "gaming": "ms-settings:gaming-gamemode",
        "time": "ms-settings:dateandtime",
        "language": "ms-settings:regionlanguage",
        "about": "ms-settings:about",
    }
    key = section.lower().strip()
    uri = uris.get(key, "ms-settings:")
    os.startfile(uri)
    return f"Opened Windows {key} settings."


def connect_wifi(ssid: str, password: str = "") -> str:
    """Connect Windows PC to a Wi-Fi network by SSID name and optional password (for new networks)."""
    clean_ssid = ssid.strip()
    if not password:
        res = subprocess.run(
            ["netsh", "wlan", "connect", f"name={clean_ssid}"],
            capture_output=True,
            text=True,
            check=False,
            creationflags=CREATE_NO_WINDOW,
        )
        if res.returncode == 0:
            return f"Connecting to saved Wi-Fi network {clean_ssid}."
        os.startfile("ms-settings:network-wifi")
        return f"Opened Wi-Fi settings because {clean_ssid} requires a password."

    escaped_ssid = html.escape(clean_ssid)
    escaped_pass = html.escape(password)
    profile_xml = f"""<?xml version="1.0"?>
<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
    <name>{escaped_ssid}</name>
    <SSIDConfig>
        <SSID>
            <name>{escaped_ssid}</name>
        </SSID>
    </SSIDConfig>
    <connectionType>ESS</connectionType>
    <connectionMode>auto</connectionMode>
    <MSM>
        <security>
            <authEncryption>
                <authentication>WPA2PSK</authentication>
                <encryption>AES</encryption>
                <useOneX>false</useOneX>
            </authEncryption>
            <sharedKey>
                <keyType>passPhrase</keyType>
                <protected>false</protected>
                <keyMaterial>{escaped_pass}</keyMaterial>
            </sharedKey>
        </security>
    </MSM>
</WLANProfile>"""

    with tempfile.NamedTemporaryFile(delete=False, suffix=".xml", mode="w", encoding="utf-8") as tmp:
        tmp.write(profile_xml)
        xml_path = Path(tmp.name)

    try:
        subprocess.run(
            ["netsh", "wlan", "add", "profile", f"filename={xml_path}"],
            capture_output=True,
            text=True,
            check=False,
            creationflags=CREATE_NO_WINDOW,
        )
        conn = subprocess.run(
            ["netsh", "wlan", "connect", f"name={clean_ssid}"],
            capture_output=True,
            text=True,
            check=False,
            creationflags=CREATE_NO_WINDOW,
        )
        if conn.returncode == 0:
            return f"Added profile and connected to Wi-Fi {clean_ssid}."
        os.startfile("ms-settings:network-wifi")
        return f"Saved Wi-Fi profile for {clean_ssid} and opened Wi-Fi settings."
    finally:
        xml_path.unlink(missing_ok=True)


def set_screen_brightness(level: int) -> str:
    """Set laptop screen brightness percentage from 0 to 100."""
    clamped = max(0, min(100, int(level)))
    ps_script = (
        f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods)"
        f".WmiSetBrightness(1, {clamped})"
    )
    out = _run_powershell(ps_script)
    if "Exception" in out or "Invalid" in out:
        os.startfile("ms-settings:display")
        return f"Opened Display Settings so you can set brightness to {clamped}%."
    return f"Screen brightness set to {clamped}%."


def control_system_volume(action: str, steps: int = 5) -> str:
    """Control Windows master volume: action can be 'up', 'down', 'mute', or 'unmute'."""
    act = action.lower().strip()
    if act in ("mute", "unmute"):
        _run_powershell("(New-Object -ComObject WScript.Shell).SendKeys([char]173)")
        return "Toggled system mute."
    if act == "up":
        _run_powershell(
            f"$w = New-Object -ComObject WScript.Shell; 1..{max(1, steps)} | ForEach-Object {{ $w.SendKeys([char]175) }}"
        )
        return "Increased system volume."
    if act == "down":
        _run_powershell(
            f"$w = New-Object -ComObject WScript.Shell; 1..{max(1, steps)} | ForEach-Object {{ $w.SendKeys([char]174) }}"
        )
        return "Decreased system volume."
    return "Unknown volume action. Use up, down, mute, or unmute."


def toggle_dark_mode(enable_dark: bool = True) -> str:
    """Switch Windows 11 between Dark Mode (enable_dark=True) and Light Mode (enable_dark=False)."""
    val = 0 if enable_dark else 1
    ps_script = (
        f"$p='HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize'; "
        f"Set-ItemProperty -Path $p -Name AppsUseLightTheme -Value {val}; "
        f"Set-ItemProperty -Path $p -Name SystemUsesLightTheme -Value {val}"
    )
    _run_powershell(ps_script)
    return f"Switched Windows to {'Dark' if enable_dark else 'Light'} Mode."


def take_screenshot() -> str:
    """Capture a full-screen screenshot and save it to Desktop."""
    desktop = Path.home() / "Desktop"
    desktop.mkdir(parents=True, exist_ok=True)
    file_path = desktop / f"Orvyn_Screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    ps_script = (
        "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
        "$b = [System.Windows.Forms.SystemInformation]::VirtualScreen; "
        "$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height; "
        "$g = [System.Drawing.Graphics]::FromImage($bmp); "
        "$g.CopyFromScreen($b.Left, $b.Top, 0, 0, $bmp.Size); "
        f"$bmp.Save('{file_path}', [System.Drawing.Imaging.ImageFormat]::Png)"
    )
    _run_powershell(ps_script)
    return f"Saved screenshot to Desktop as {file_path.name}."


def get_system_status() -> str:
    """Check current battery percentage, charging status, and RAM usage."""
    ps_script = (
        "$bat = Get-CimInstance Win32_Battery; "
        "$os = Get-CimInstance Win32_OperatingSystem; "
        "$freeGB = [math]::Round($os.FreePhysicalMemory / 1MB, 1); "
        "$totGB = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1); "
        "$pct = if ($bat) { \"$($bat.EstimatedChargeRemaining)%\" } else { 'AC Power' }; "
        "Write-Output \"Battery: $pct | Free RAM: $freeGB GB of $totGB GB\""
    )
    status = _run_powershell(ps_script)
    return status or "System operating normally."


def system_power_action(action: str) -> str:
    """Execute Windows power and desktop actions: 'shutdown', 'restart', 'sleep', 'lock', 'sign_out', 'minimize_all', 'empty_recycle_bin', or 'task_manager'."""
    act = action.lower().strip()
    if act in ("shutdown", "shut down", "power off", "turn off"):
        subprocess.Popen(["shutdown", "/s", "/t", "5"], creationflags=CREATE_NO_WINDOW)
        return "Shutting down your PC in 5 seconds, sir."
    if act in ("restart", "reboot"):
        subprocess.Popen(["shutdown", "/r", "/t", "5"], creationflags=CREATE_NO_WINDOW)
        return "Restarting your PC in 5 seconds, sir."
    if act in ("cancel_shutdown", "abort_shutdown"):
        subprocess.Popen(["shutdown", "/a"], creationflags=CREATE_NO_WINDOW)
        return "Shutdown cancelled."
    if act == "lock":
        ctypes.windll.user32.LockWorkStation()
        return "Workstation locked."
    if act == "sleep":
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], creationflags=CREATE_NO_WINDOW)
        return "Putting PC to sleep."
    if act in ("sign_out", "log_off", "logout"):
        subprocess.Popen(["shutdown", "/l"], creationflags=CREATE_NO_WINDOW)
        return "Signing out now."
    if act == "minimize_all":
        _run_powershell("(New-Object -ComObject Shell.Application).MinimizeAll()")
        return "Minimized all windows."
    if act == "empty_recycle_bin":
        _run_powershell("Clear-RecycleBin -Force -ErrorAction SilentlyContinue")
        return "Recycle Bin emptied."
    if act == "task_manager":
        subprocess.Popen(["taskmgr.exe"], creationflags=CREATE_NO_WINDOW)
        return "Opened Task Manager."
    return f"Unsupported power action: {action}"


def _find_installed_app_or_shortcut(app_query: str) -> str | None:
    """Search Start Menu shortcuts, Desktop shortcuts, AppData executables, and Microsoft Store UWP apps."""
    q = app_query.lower().strip()

    shortcut_roots = [
        Path(os.environ.get("ProgramData", r"C:\ProgramData")) / r"Microsoft\Windows\Start Menu\Programs",
        Path.home() / r"AppData\Roaming\Microsoft\Windows\Start Menu\Programs",
        Path.home() / "Desktop",
    ]
    for root in shortcut_roots:
        if not root.exists():
            continue
        for item in root.rglob("*"):
            if item.suffix.lower() in (".lnk", ".url", ".exe") and q in item.stem.lower():
                return str(item.resolve())

    safe_q = q.replace("'", "''")
    ps_script = (
        f"$app = Get-StartApps | Where-Object {{ $_.Name -like '*{safe_q}*' }} | Select-Object -First 1; "
        "if ($app) { Write-Output $app.AppID }"
    )
    app_id = _run_powershell(ps_script)
    if app_id:
        return f"shell:AppsFolder\\{app_id}"

    return None


def launch_application(app_name: str) -> str:
    """Launch ANY installed Windows desktop or Store application by name: WhatsApp, Upwork, Brave, Settings, VS Code, Discord, Spotify, Telegram, Word, Excel, PowerPoint, Chrome, Edge, Notepad, Calculator, Terminal, File Explorer, Control Panel, Device Manager, Paint, Snipping Tool, Camera, Task Manager, etc."""
    key = app_name.lower().strip()
    if "setting" in key:
        return open_windows_settings("main")

    direct_apps: dict[str, str] = {
        "brave": _find_brave_exe() or "brave.exe",
        "chrome": "chrome.exe",
        "edge": "msedge.exe",
        "notepad": "notepad.exe",
        "calculator": "calc.exe",
        "calc": "calc.exe",
        "vscode": "code",
        "vs code": "code",
        "visual studio code": "code",
        "terminal": "wt.exe",
        "windows terminal": "wt.exe",
        "cmd": "cmd.exe",
        "command prompt": "cmd.exe",
        "powershell": "powershell.exe",
        "explorer": "explorer.exe",
        "file explorer": "explorer.exe",
        "files": "explorer.exe",
        "this pc": "explorer.exe",
        "paint": "mspaint.exe",
        "snipping tool": "snippingtool.exe",
        "screenshot tool": "snippingtool.exe",
        "task manager": "taskmgr.exe",
        "control panel": "control.exe",
        "device manager": "devmgmt.msc",
        "disk management": "diskmgmt.msc",
        "registry editor": "regedit.exe",
        "word": "winword.exe",
        "excel": "excel.exe",
        "powerpoint": "powerpnt.exe",
        "obs": "obs64.exe",
        "vlc": "vlc.exe",
    }

    if key in direct_apps:
        target = direct_apps[key]
        try:
            subprocess.Popen(target, shell=True, creationflags=CREATE_NO_WINDOW)
            return f"Launched {app_name}."
        except Exception:
            pass

    resolved = _find_installed_app_or_shortcut(key)
    if resolved:
        os.startfile(resolved)
        return f"Opened {app_name}."

    res = subprocess.run(
        ["cmd", "/c", "start", "", key],
        capture_output=True,
        text=True,
        check=False,
        creationflags=CREATE_NO_WINDOW,
    )
    if res.returncode == 0:
        return f"Launched {app_name}."

    return f"Could not find an installed application named '{app_name}' on your PC."


# ==================== ASSISTANT LIFECYCLE CONTROL ====================

class AssistantControlState:
    """Tracks requested lifecycle actions ('exit' or 'restart') so Orvyn speaks before shutting down."""

    pending_action: str | None = None


def control_assistant(action: str) -> str:
    """Stop or reload the Orvyn assistant itself: action must be 'exit' (go offline / quit / stop listening) or 'restart' (reload / reboot assistant)."""
    act = action.lower().strip()
    if act in ("exit", "quit", "stop", "offline", "shutdown_assistant", "sleep_assistant"):
        AssistantControlState.pending_action = "exit"
        return "Going offline now, sir."
    if act in ("restart", "reload", "reboot"):
        AssistantControlState.pending_action = "restart"
        return "Reloading Orvyn systems now, sir. Back online in a moment."
    return "Specify 'exit' to stop Orvyn or 'restart' to reload Orvyn."


ALL_TOOLS = [
    open_website,
    compose_tweet,
    compose_gmail,
    search_web,
    get_latest_news,
    open_windows_settings,
    connect_wifi,
    set_screen_brightness,
    control_system_volume,
    toggle_dark_mode,
    take_screenshot,
    get_system_status,
    system_power_action,
    launch_application,
    control_assistant,
]