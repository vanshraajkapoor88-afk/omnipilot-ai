"""
Multi-Step Command Planner & Order-Correction Engine for OmniPilot AI.
Detects compound, multi-intent requests, corrects chronological & dependency order,
and executes all tasks sequentially on the user's Windows system.
"""

import re
import time
import urllib.parse
import urllib.request
import logging
from typing import Dict, Any, Optional, List, Tuple

logger = logging.getLogger("CommandPlanner")


class CommandPlanner:
    """
    Intelligent Multi-Step Planner.
    Breaks down compound instructions, sorts dependencies (e.g. Wi-Fi on before connect,
    file created before editor launch, browser launched with target video),
    and executes them in the correct logical order.
    """

    def __init__(self, system_controller: Any, wifi_controller: Any, gemini_engine: Any):
        self.system = system_controller
        self.wifi = wifi_controller
        self.gemini = gemini_engine

    def is_multi_step_command(self, text: str) -> bool:
        """Detect whether user input contains multiple actions or ordering conjunctions."""
        lower = text.lower().strip()

        # Ignore time scheduling phrases ("after 5 minutes", "after 30s", "before 10 pm")
        # so single timed commands go to their dedicated handlers instead of the LLM planner.
        conjunctions = [
            r"\s+and\s+",
            r"\s+then\s+",
            r"\s+and\s+then\s+",
            r"\s*;\s*",
            r"\s+after\s+(?!(?:\d|a\b|an\b|one\b|two\b|three\b|four\b|five\b|six\b|seven\b|eight\b|nine\b|ten\b|fifteen\b|twenty\b|thirty\b|half\b|some\b|few\b|any\b|particular\b|midnight\b|noon\b))",
            r"\s+before\s+(?!(?:\d|midnight\b|noon\b))",
            r"\s+and\s+to\s+"
        ]
        has_conjunction = any(re.search(pat, lower) for pat in conjunctions)

        # Multiple Action Verbs
        verbs = ["open", "launch", "search", "click", "play", "make", "create", "write", "close", "kill", "turn on", "turn off", "connect"]
        verb_count = sum(1 for v in verbs if re.search(rf"\b{v}\b", lower))

        return has_conjunction or verb_count >= 2

    def plan_and_execute(self, raw_input: str) -> Optional[Dict[str, Any]]:
        """
        Analyze, correct order, and execute compound commands.
        Returns result dict if handled, or None if single intent.
        """
        if not self.is_multi_step_command(raw_input):
            return None

        lower = raw_input.lower().strip()

        # =========================================================================
        # FAST-PATH 1: YouTube Search + Browser + Click First Video (Any order)
        # e.g. "open youtube in chrome and search lofi beats and click the first video"
        # e.g. "click the first video on youtube in chrome and search lofi beats"
        # =========================================================================
        yt_match = re.search(r"\b(you\s*tube|yt)\b", lower)
        first_vid_match = re.search(r"\b(click|play|watch|select)\s+(?:the\s+)?(?:first|1st|top)\s+(?:video|result|song)\b|\b(?:first|1st|top)\s+video\b", lower)
        
        if yt_match and first_vid_match:
            # 1. Detect target browser
            target_browser = "chrome" if "chrome" in lower else ("brave" if "brave" in lower else ("edge" if "edge" in lower else None))
            
            # 2. Extract search query
            # Patterns: "search <query> and", "search for <query> and", "search <query>$"
            query = ""
            q_match = re.search(r"\bsearch\s+(?:for\s+)?['\"]?(.+?)['\"]?(?:\s+(?:and\s+)?(?:click|play|in\s+chrome|in\s+brave|in\s+edge)|$)", lower)
            if q_match:
                query = q_match.group(1).strip()
            else:
                # Fallback: extract between "youtube" and "and click"
                q_fallback = re.search(r"\b(?:you\s*tube|yt)\s+(?:in\s+\w+\s+)?(?:and\s+)?(?:search\s+)?['\"]?(.+?)['\"]?(?:\s+and\s+click|\s+and\s+play|$)", lower)
                if q_fallback:
                    query = q_fallback.group(1).strip()

            # Clean query
            query = re.sub(r"\b(in\s+chrome|in\s+brave|in\s+edge|on\s+youtube|and\s+click.*|and\s+play.*)\b", "", query, flags=re.IGNORECASE).strip()
            if not query:
                query = "trending"

            # 3. Resolve top video URL
            top_video_url = self._resolve_top_youtube_video(query)
            
            # 4. Corrected Order: Launch browser -> Navigate to top video
            b_name = target_browser or "default browser"
            self.system.open_url_in_browser(top_video_url, browser=target_browser)

            return {
                "success": True,
                "action": "youtube_first_video_ordered",
                "message": (
                    f"✓ **Corrected Execution Order:**\n"
                    f"1. Selected browser: **{b_name.title()}**\n"
                    f"2. Searched YouTube for: *'{query}'*\n"
                    f"3. Auto-clicked top video result: {top_video_url}"
                ),
                "url": top_video_url
            }

        # =========================================================================
        # FAST-PATH 2: Out-of-Order Wi-Fi Connect & Turn On
        # e.g. "connect to home-wifi and turn on wifi" -> Turn on first, then connect!
        # =========================================================================
        if ("connect" in lower or "join" in lower) and ("turn on wifi" in lower or "enable wifi" in lower or "wifi on" in lower):
            # 1. Turn on Wi-Fi first
            self.wifi.turn_on_wifi()
            time.sleep(1.0)
            
            # 2. Extract network name
            net_match = re.search(r"\b(?:connect|join)\s+(?:to\s+)?['\"]?([a-zA-Z0-9_\-\s]+?)['\"]?(?:\s+and|\s+then|\s+password|$)", lower)
            net_name = net_match.group(1).strip() if net_match else ""
            pwd_match = re.search(r"\bpassword\s+['\"]?(\S+)['\"]?", lower)
            pwd = pwd_match.group(1).strip() if pwd_match else None

            if net_name:
                if any(w in net_name for w in ["any ", "connectable", "connectible", "open", "best"]) or net_name in ["wifi", "network", "internet"]:
                    conn_res = self.wifi.connect_to_best_or_open()
                else:
                    conn_res = self.wifi.connect(net_name, password=pwd)
                return {
                    "success": conn_res.get("success", True),
                    "action": "wifi_ordered_connect",
                    "message": (
                        f"✓ **Corrected Execution Order:**\n"
                        f"1. Enabled Wi-Fi radio subsystem in background.\n"
                        f"2. Connected to network: '{net_name}'.\n"
                        f"Status: {conn_res.get('message', 'Connected.')}"
                    )
                }

        # =========================================================================
        # FAST-PATH 3: Code / Program Creation + Editor Launch (Any Order)
        # e.g. "open vs code and make a c program where two numbers get added"
        # e.g. "make a c program where two numbers get added and open in vs code"
        # =========================================================================
        has_code_intent = any(w in lower for w in [
            "make a", "create a", "write a", "program where", "code where",
            "script that", "program that", "code that"
        ])
        has_editor = any(w in lower for w in ["vs code", "vscode", "visual studio code", "notepad"])

        if has_code_intent and has_editor:
            # Let Gemini orchestrate the exact file creation and editor launch in corrected order
            return self.gemini.query(raw_input, system_controller=self.system)

        # =========================================================================
        # FAST-PATH 4: Sequential Independent Actions (e.g. "close tab X and open Y")
        # =========================================================================
        sequential_parts = self._split_actions(raw_input)
        if len(sequential_parts) > 1 and not has_code_intent:
            results = []
            overall_success = True
            for part in sequential_parts:
                res = self.system.open_app(part) if part.startswith("open") else None
                if not res:
                    # Let engine execute part
                    continue
                results.append(res.get("message", ""))
            if results:
                return {
                    "success": overall_success,
                    "action": "sequential_execution",
                    "message": "\n".join(results)
                }

        # =========================================================================
        # STAGE 2: Gemini LLM General Auto-Ordering for Complex Multi-Step Tasks
        # =========================================================================
        return self._gemini_plan_and_order(raw_input)

    def _split_actions(self, text: str) -> List[str]:
        delimiters = [r"\s+then\s+", r"\s+and\s+then\s+", r"\s*;\s*", r"\s+and\s+(?=(?:open|launch|close|kill|create|make)\b)"]
        parts = re.split("|".join(delimiters), text, flags=re.IGNORECASE)
        return [p.strip() for p in parts if p.strip()]

    def _resolve_top_youtube_video(self, query: str) -> str:
        """Fetch the exact direct URL of the #1 search result on YouTube."""
        clean_q = query.strip()
        search_url = f"https://www.youtube.com/results?search_query={urllib.parse.quote(clean_q)}"
        try:
            req = urllib.request.Request(search_url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
            with urllib.request.urlopen(req, timeout=4) as resp:
                content = resp.read().decode("utf-8", errors="ignore")
                matches = re.findall(r"watch\?v=([a-zA-Z0-9_\-]{11})", content)
                seen = set()
                for vid in matches:
                    if vid not in seen:
                        return f"https://www.youtube.com/watch?v={vid}"
        except Exception as e:
            logger.debug(f"YouTube top video scrape failed: {e}")
        return search_url

    def _gemini_plan_and_order(self, user_prompt: str) -> Dict[str, Any]:
        """Use Gemini to decompose arbitrary multi-step user prompts into logically ordered execution."""
        sys_instruction = (
            "You are OmniPilot (JARVIS) Multi-Task Planner for Windows 11.\n"
            "The user gave multiple instructions in one statement. They may be casually phrased or OUT OF ORDER.\n\n"
            "YOUR JOB:\n"
            "1. Analyze all required tasks.\n"
            "2. CORRECT THE ORDER so prerequisites run before dependent actions:\n"
            "   - Enable networks/radios BEFORE connecting.\n"
            "   - Create directories/files BEFORE launching editors.\n"
            "   - Prepare URLs/files BEFORE opening apps.\n"
            "3. Provide the complete PowerShell script inside a ```powershell code block to execute all actions in the corrected order.\n"
            "   - For GUI apps like VS Code or Notepad, detach with: Start-Process <app> -ArgumentList \"<args>\".\n"
            "4. Briefly state the corrected order and what was done like JARVIS."
        )
        return self.gemini._query_gemini_with_system_instruction(user_prompt, sys_instruction, self.system)
