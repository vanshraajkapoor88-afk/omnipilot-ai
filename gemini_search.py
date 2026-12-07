import os
import re
import json
import ctypes
import urllib.request
import logging
from typing import Dict, Any, Optional, List
from config import load_config, save_config

logger = logging.getLogger("GeminiSearch")


def is_online(timeout: float = 2.0) -> bool:
    """Return True if internet connection is reachable, False otherwise."""
    try:
        flags = ctypes.c_ulong()
        if not ctypes.windll.wininet.InternetGetConnectedState(ctypes.byref(flags), 0):
            return False
        # Lightweight HTTP check
        req = urllib.request.Request(
            "http://detectportal.firefox.com/success.txt",
            headers={"User-Agent": "Mozilla/5.0"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        try:
            req = urllib.request.Request(
                "https://www.google.com",
                headers={"User-Agent": "Mozilla/5.0"}
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status == 200
        except Exception:
            return False


class GeminiSearchEngine:
    """
    Intelligent Search & General Knowledge Engine.
    Leverages Google Gemini with Google Search Grounding when an API key is available,
    and falls back to real-time DuckDuckGo web search when unconfigured.
    """
    def __init__(self, config: Optional[dict] = None):
        self.config = config or load_config()
        self.api_key = self._resolve_api_key()

    def reload_config(self):
        """Reload configuration from disk."""
        self.config = load_config()
        self.api_key = self._resolve_api_key()

    def _resolve_api_key(self) -> Optional[str]:
        """Check config file and environment variables for Gemini API key."""
        key = self.config.get("gemini_api_key", "").strip()
        if key:
            return key
        env_key = os.environ.get("GEMINI_API_KEY", "").strip() or os.environ.get("GOOGLE_API_KEY", "").strip()
        if env_key:
            return env_key
        return None

    def has_api_key(self) -> bool:
        return bool(self.api_key)

    def set_api_key(self, key: str) -> bool:
        clean_key = key.strip()
        self.api_key = clean_key
        return save_config({"gemini_api_key": clean_key})

    def query(self, prompt: str, system_controller: Any = None) -> Dict[str, Any]:
        """
        Process any user question, search query, or complex task using Gemini or live web search.
        """
        if not is_online():
            return {
                "success": False,
                "action": "offline",
                "message": (
                    "📡 Network is currently offline.\n"
                    "• Connect to Wi-Fi or Ethernet to enable Gemini online search and reasoning.\n"
                    "• All local system controls, app launches, and shortcuts remain active."
                )
            }

        # Route 1: Gemini API with Google Search Grounding
        if self.has_api_key():
            try:
                return self._query_gemini(prompt, system_controller)
            except Exception as e:
                logger.warning(f"Gemini API error, falling back to live web search: {e}")

        # Route 2: Free Live Web Search Engine
        return self._query_live_search(prompt)

    def _query_gemini_with_system_instruction(self, prompt: str, system_instruction: str, system_controller: Any = None) -> Dict[str, Any]:
        """Query Gemini with a dedicated, custom system prompt (e.g. for multi-task order planner)."""
        if not is_online():
            return {
                "success": False,
                "action": "offline",
                "message": (
                    "📡 Network is currently offline.\n"
                    "• Connect to Wi-Fi or Ethernet to enable Gemini online search and reasoning."
                )
            }
        if self.has_api_key():
            try:
                return self._query_gemini(prompt, system_controller=system_controller, custom_system_instruction=system_instruction)
            except Exception as e:
                logger.warning(f"Gemini custom instruction error: {e}")
        return self._query_live_search(prompt)

    def _query_gemini(self, prompt: str, system_controller: Any = None, custom_system_instruction: Optional[str] = None) -> Dict[str, Any]:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key)
        default_sys_instruction = (
            "You are OmniPilot (JARVIS), an autonomous Windows 11 system AI assistant.\n"
            "Your main role is to execute changes in the system, create files, write code, run commands, "
            "and launch applications to save the user time in searching.\n\n"
            "CRITICAL SYSTEM AUTOMATION RULES:\n"
            "1. NEVER tell the user to manually search Google, browse the web, or do manual steps.\n"
            "2. When the user asks to write code, create a program, or open an app with code/files:\n"
            "   - Write the full, clean, working code.\n"
            "   - Provide the complete PowerShell script inside a ```powershell code block that creates the directory/file and opens it in the requested app.\n"
            "   - For files on the desktop, use `$env:USERPROFILE\\OneDrive\\Desktop` if it exists, else `$env:USERPROFILE\\Desktop`.\n"
            "   - If they mentioned an editor (like VS Code, Notepad), launch that editor with the file (e.g. `code $filePath` or `notepad $filePath`).\n"
            "3. When the user asks to configure a setting, run diagnostics, or perform PC tasks, output the exact PowerShell command inside a ```powershell code block.\n"
            "4. Never output destructive commands (e.g. no format, wipe, or recursive delete of C:\\).\n"
            "5. Answer with brevity, precision, and confidence like JARVIS."
        )
        sys_instruction = custom_system_instruction or default_sys_instruction

        models_to_try = [
            "gemini-3.5-flash",
            "gemini-3.1-flash-lite",
            "gemini-3.8-flash",
            "gemini-3.7-flash",
            "gemini-flash-latest",
            "gemini-pro-latest"
        ]
        last_error = None

        for model_name in models_to_try:
            # 1. Try with Google Search grounding
            try:
                cfg = types.GenerateContentConfig(
                    system_instruction=sys_instruction,
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                    temperature=0.7
                )
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=cfg
                )
                resp_text = response.text or ""
                if resp_text.strip():
                    return self._format_gemini_response(resp_text, model_name, system_controller)
            except Exception as e:
                logger.debug(f"Search grounding with {model_name} failed: {e}")

            # 2. Try standard generation without grounding if search tool was rate-limited
            try:
                cfg_standard = types.GenerateContentConfig(
                    system_instruction=sys_instruction,
                    temperature=0.7
                )
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=cfg_standard
                )
                resp_text = response.text or ""
                if resp_text.strip():
                    return self._format_gemini_response(resp_text, model_name, system_controller)
            except Exception as e:
                last_error = e
                logger.debug(f"Model {model_name} failed: {e}")
                continue

        # If all Gemini models failed, fall back to live web search
        logger.warning(f"All Gemini models failed: {last_error}. Falling back to live web search.")
        return self._query_live_search(prompt)

    def _format_gemini_response(self, resp_text: str, model_name: str, system_controller: Any = None) -> Dict[str, Any]:
        # Check if Gemini output an executable PowerShell block for a requested system task
        ps_match = re.search(r"```powershell\s*([\s\S]+?)```", resp_text, re.IGNORECASE)
        exec_output = None
        if ps_match and system_controller is not None:
            raw_ps = ps_match.group(1).strip()
            # Filter out destructive or dangerous auto-power commands (power actions must go through power_control)
            destructive_or_power = re.search(
                r"\b(format|remove-item\s+c:\\|del\s+c:\\|wipe|stop-computer|restart-computer|shutdown(?:\.exe)?)\b|SetSuspendState",
                raw_ps,
                re.IGNORECASE
            )
            if not destructive_or_power:
                try:
                    # Detach GUI app invocations so PowerShell doesn't block waiting for window close
                    normalized_ps = re.sub(r"^\s*code(?:\.cmd|\.exe)?\s+([^\r\n]+)", r'Start-Process code -ArgumentList "\1"', raw_ps, flags=re.MULTILINE)
                    normalized_ps = re.sub(r"^\s*notepad(?:\.exe)?\s+([^\r\n]+)", r'Start-Process notepad -ArgumentList "\1"', normalized_ps, flags=re.MULTILINE)
                    res = system_controller.run_powershell(normalized_ps)
                    if res.get("success"):
                        exec_output = res.get("output", "").strip() or "✓ Action executed directly on system."
                    else:
                        err = res.get("message", "").strip()
                        if err:
                            exec_output = f"Notice: {err}"
                except Exception as ex:
                    logger.debug(f"PowerShell execution failed: {ex}")

        final_msg = resp_text.strip()
        if exec_output:
            final_msg += f"\n\n⚙️ **Executed System Command Output:**\n```\n{exec_output}\n```"

        return {
            "success": True,
            "action": "gemini_response",
            "message": final_msg,
            "model": model_name
        }

    def _query_live_search(self, prompt: str) -> Dict[str, Any]:
        """Free real-time search using DuckDuckGo Search."""
        try:
            from ddgs import DDGS
            results = list(DDGS().text(prompt, max_results=4))
        except Exception as e:
            logger.error(f"DDGS search error: {e}")
            results = []

        if not results:
            return {
                "success": True,
                "action": "web_search",
                "message": (
                    f"🔍 Searched the web for: **'{prompt}'**\n\n"
                    f"No direct web snippets returned. You can open Google search directly by typing:\n"
                    f"• `search {prompt}`\n\n"
                    f"💡 *Add your free Gemini API key in Preferences ('settings' or 'gemini key') for deep AI reasoning on any topic.*"
                )
            }

        lines = [f"🌐 **Web Search Results for:** *'{prompt}'*\n"]
        for i, item in enumerate(results, 1):
            title = item.get("title", "").strip()
            body = item.get("body", "").strip()
            href = item.get("href", "").strip()
            if title and body:
                lines.append(f"**{i}. {title}**\n{body}\n[Source]({href})\n")

        lines.append("\n💡 *Tip: Connect your free Gemini API Key in Settings (or say 'gemini key') for conversational Jarvis answers and auto PC scripts.*")

        return {
            "success": True,
            "action": "web_search",
            "message": "\n".join(lines),
            "results": results
        }
