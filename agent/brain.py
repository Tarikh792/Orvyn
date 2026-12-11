from datetime import datetime
from google import genai
from google.genai import types
from agent.tools import ALL_TOOLS


class OrvynBrain:
    """Instant multimodal Gemini JARVIS agent for Windows OS, all installed apps, & Brave browser."""

    FALLBACK_MODELS = [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-3.7-flash",
    ]

    def __init__(self, api_key: str, primary_model: str = "gemini-3.5-flash-lite") -> None:
        self.client = genai.Client(api_key=api_key)
        self.models = [primary_model] + [
            m for m in self.FALLBACK_MODELS if m != primary_model
        ]

    def _build_system_instruction(self) -> str:
        now_str = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")
        return (
            f"You are Orvyn, Tarikh's personal J.A.R.V.I.S.-style AI desktop assistant on Windows 11. "
            f"Current local date and time: {now_str}. "
            "TOOL ROUTING RULES:\n"
            "1. Websites & Browser Search: When the user says 'open YouTube and search for X', 'play X on YouTube', "
            "'search Google for X', 'search LinkedIn for X', or 'search Upwork for X', ALWAYS pass BOTH url_or_name "
            "AND search_query='X' to open_website(url_or_name=..., search_query=...). If they only say 'open YouTube', "
            "leave search_query=''.\n"
            "2. Installed Apps: When the user says 'open WhatsApp', 'open Upwork app', 'open Discord', 'open Spotify', "
            "'open VS Code', 'open Control Panel', 'open Task Manager', or any desktop/Store app, ALWAYS call "
            "launch_application(app_name=...) first.\n"
            "3. System & Settings: For brightness, volume, dark mode, screenshots, battery/RAM status, Wi-Fi connection "
            "(connect_wifi with ssid and password), Windows Settings pages (open_windows_settings), or PC power "
            "(shutdown, restart, sleep, lock, minimize_all), call the matching system tool immediately.\n"
            "4. Spoken Answers & News: When get_latest_news or search_web returns headlines or facts, ALWAYS speak the actual "
            "headlines/results out loud clearly (summarize the top 3-5 items concisely)—NEVER just say 'Here are the headlines' without reading them.\n"
            "5. Attachments & Safety: Pass attachment_name='cv' when asked to attach CV/resume. Keep auto_post=False and auto_send=False "
            "unless explicitly told to post or send immediately.\n"
            "6. Assistant Lifecycle: When the user says 'Orvyn exit', 'go offline', 'stop listening', or 'close yourself', "
            "call control_assistant(action='exit'). When they say 'restart Orvyn' or 'reload yourself', call "
            "control_assistant(action='restart'). Only use system_power_action(action='shutdown') when they explicitly ask to shut down the PC/computer.\n"
            "Speak like JARVIS: crisp, intelligent, calm, and concise."
        )

    def run_voice_command(self, wav_bytes: bytes) -> str:
        last_error: Exception | None = None

        for model_name in self.models:
            try:
                chat = self.client.chats.create(
                    model=model_name,
                    config=types.GenerateContentConfig(
                        system_instruction=self._build_system_instruction(),
                        tools=ALL_TOOLS,
                        temperature=0.2,
                    ),
                )
                response = chat.send_message(
                    [
                        types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"),
                        "Execute the spoken command using your tools if needed. If searching YouTube/Google/etc., pass search_query to open_website. If you retrieved news or search results, read them out loud clearly.",
                    ]
                )
                return (response.text or "Done.").strip()
            except Exception as exc:
                print(f"[Model {model_name} retry -> next] ({exc})")
                last_error = exc
                continue

        raise RuntimeError(f"All Gemini models failed. Last error: {last_error}")