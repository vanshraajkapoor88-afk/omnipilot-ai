import re
import os
import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from wifi_controller import WiFiController
from system_controller import SystemController
from memory_manager import MemoryManager
from config import load_config
from gemini_search import GeminiSearchEngine, is_online
from command_planner import CommandPlanner
from math_formatter import latex_to_unicode

class AIEngine:
    """Universal Autonomous Windows AI Agent - Attends to every user command with zero failure."""

    def __init__(self):
        self.wifi = WiFiController()
        self.system = SystemController()
        self.memory = MemoryManager()
        self.config = load_config()
        self.gemini_engine = GeminiSearchEngine(self.config)
        self.planner = CommandPlanner(self.system, self.wifi, self.gemini_engine)

    def reload_config(self):
        self.config = load_config()
        self.memory = MemoryManager()
        self.gemini_engine.reload_config()
        self.planner = CommandPlanner(self.system, self.wifi, self.gemini_engine)

    def _normalize_text(self, text: str) -> str:
        """Fix common speech typos and strip unnecessary filler words."""
        cleaned = text.strip()
        # Common phonetic and grammar typos
        cleaned = re.sub(r"\b(wife|wifey|wi-fi|wi fi)\b", "wifi", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\b(enableling|enablig|enabling)\b", "enable", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\b(disableling|disablig|disabling)\b", "disable", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\b(turnning|tuning)\b", "turn", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\b(swiching|swich)\b", "switch", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\bconnectible\b", "connectable", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\bpaticular\b", "particular", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\bthoes\b", "those", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\bmay\s+task\b", "my task", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\bspeska\b", "speak", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\b(task\s*bars?|taskbarr?s?)\b", "taskbar", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\b(paticular|particuler|perticular)\b", "particular", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\bawant\b", "want", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\b(retast|restrat|restat|restsrt|rstart|restar|rebbot|rebot|rebooot)\b", "restart", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\b(shutdonw|shutdwon|sutdown|shudown|shutdwn)\b", "shutdown", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\b(thr|teh)\b", "the", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\b(mintues?|minuts?|mnutes?|mints?)\b", "minutes", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\b(seonds?|secons?|secnds?|scnds?)\b", "seconds", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\b(houres?|huors?)\b", "hours", cleaned, flags=re.IGNORECASE)

        # Strip polite / request filler prefixes
        cleaned = re.sub(
            r"^(?:please\s+|can\s+you\s+(?:please\s+)?|could\s+you\s+(?:please\s+)?|i\s+want\s+you\s+to\s+|i\s+want\s+to\s+|i\s+need\s+you\s+to\s+|hey\s+(?:pilot|ai|omnipilot|jarvis)\s+|(?:pilot|jarvis)\s+|tell\s+me\s+to\s+|tell\s+you\s+to\s+|now\s+|train\s+this\s+ai\s+to\s+|train\s+ai\s+to\s+|train\s+to\s+|make\s+(?:a\s+)?(?:system|way|feature)\s+to\s+|just\s+)+",
            "",
            cleaned,
            flags=re.IGNORECASE
        )
        return cleaned.strip()

    def execute_command(self, raw_input: str) -> Dict[str, Any]:
        """Main entry point to understand and execute ANY user request."""
        normalized = self._normalize_text(raw_input)
        steps_log = []
        overall_success = True
        final_messages = []

        # 0. Check multi-step / compound instructions with auto-order correction
        try:
            planned_res = self.planner.plan_and_execute(normalized)
            if planned_res:
                msg = planned_res.get("message", "")
                msg = latex_to_unicode(msg)
                planned_res["message"] = msg
                if self.config.get("voice_tts_enabled", False) and msg:
                    speech_text = re.sub(r"[\n\r•\-]+", " ", msg)[:200]
                    self.system.speak(speech_text)
                return planned_res
        except Exception as e:
            pass

        # 1. Check if user is training the AI directly (e.g. "learn: when I say X, do Y")
        train_result = self.memory.parse_natural_training(normalized)
        if train_result:
            msg = train_result.get("message", "Trained successfully.")
            if self.config.get("voice_tts_enabled", False):
                self.system.speak(msg)
            return {
                "success": True,
                "message": msg,
                "training": train_result,
                "steps": [{"sub_command": raw_input, "result": train_result}]
            }

        # 2. Check if command matches a trained custom macro (e.g. "work mode", "chill mode")
        macro_actions = self.memory.check_macro(normalized)
        if macro_actions:
            for act in macro_actions:
                sub_res = self._process_single_intent(act)
                steps_log.append({"sub_command": act, "result": sub_res})
                if not sub_res.get("success", False):
                    overall_success = False
                final_messages.append(sub_res.get("message", ""))
            
            combined_message = f"Executed macro '{raw_input}':\n" + "\n".join(final_messages)
            if self.config.get("voice_tts_enabled", False):
                self.system.speak(combined_message)
            return {
                "success": overall_success,
                "message": combined_message,
                "steps": steps_log
            }

        # 3. Compound sentence parsing (e.g. "open wifi and connect to any connectible network")
        sub_intents = self._split_compound_commands(normalized)
        
        for intent in sub_intents:
            res = self._process_single_intent(intent)
            steps_log.append({
                "sub_command": intent,
                "result": res
            })
            if not res.get("success", False):
                overall_success = False
            final_messages.append(res.get("message", ""))

        combined_message = "\n".join(final_messages) if final_messages else "Action completed."
        combined_message = latex_to_unicode(combined_message)

        # Speech output if explicitly enabled
        if self.config.get("voice_tts_enabled", False) and combined_message:
            speech_text = re.sub(r"[\n\r•\-]+", " ", combined_message)[:200]
            self.system.speak(speech_text)

        return {
            "success": overall_success,
            "message": combined_message,
            "steps": steps_log
        }

    def _split_compound_commands(self, text: str) -> List[str]:
        """Break down sentences with 'and', 'then', ';' into sequential intents."""
        delimiters = [r"\s+then\s+", r"\s+and\s+then\s+", r"\s*;\s*"]
        regex_pattern = "|".join(delimiters)
        parts = re.split(regex_pattern, text, flags=re.IGNORECASE)

        results = []
        for p in parts:
            p = p.strip()
            # Special compound pattern: "open wifi and connect..."
            if re.search(r"^(open|turn on|enable)\s+wifi\s+and\s+connect", p, re.IGNORECASE):
                match = re.search(r"^(open|turn on|enable)\s+wifi\s+and\s+(connect.*)", p, re.IGNORECASE)
                if match:
                    results.append(f"{match.group(1)} wifi")
                    results.append(match.group(2))
                    continue
            if p:
                results.append(p)
        return results if results else [text]

    def _process_single_intent(self, text: str) -> Dict[str, Any]:
        """Attend to and solve ANY user command dynamically."""
        lower = text.lower().strip()

        # ==================== 1. WI-FI & INTERNET (DIRECT BACKGROUND EXECUTION) ====================
        # Turn ON Wi-Fi directly
        if re.search(r"\b(turn\s+on|enable|activate|switch\s+on|start)\s+(the\s+)?(wifi|internet|wlan|network)\b", lower) or lower in ["wifi on", "on wifi", "internet on", "open wifi", "open wife"]:
            self.wifi.turn_on_wifi()
            return {"success": True, "action": "wifi_open", "message": "Wi-Fi turned ON directly in the background."}

        # Turn OFF Wi-Fi directly
        if re.search(r"\b(close|turn\s+off|disable|deactivate|switch\s+off|shut\s+down|stop)\s+(the\s+)?(wifi|internet|wlan|network)\b", lower) or lower in ["wifi off", "off wifi", "internet off"]:
            res = self.wifi.turn_off_wifi()
            return {"success": True, "action": "wifi_off", "message": "Wi-Fi turned OFF directly in the background."}

        # Disconnect
        if re.search(r"\b(disconnect|unpair)\s+(from\s+)?(the\s+)?(wifi|internet|network)\b", lower):
            res = self.wifi.disconnect()
            return {"success": True, "action": "wifi_disconnect", "message": res["message"]}

        # Connect with SSID and Password
        pwd_match = re.search(
            r"connect\s+(to\s+)?(?:network\s+)?['\"]?([^'\"]+?)['\"]?\s+(?:and\s+its\s+|with\s+|and\s+)?(?:pass|password|key)\s+[:=]?\s*['\"]?(\S+)['\"]?",
            text,
            re.IGNORECASE
        )
        if pwd_match:
            target_ssid = pwd_match.group(2).strip()
            raw_pwd = pwd_match.group(3).strip()
            clean_pwd = re.split(r"\s+(?:and|or|then)\b", raw_pwd, flags=re.IGNORECASE)[0].strip()
            target_ssid = re.sub(r"\s+and\s+its\s+password.*$", "", target_ssid, flags=re.IGNORECASE).strip()
            target_ssid = re.sub(r"\s+(and|it|may|connect)$", "", target_ssid, flags=re.IGNORECASE).strip()
            target_ssid = target_ssid.strip("'\"")
            clean_pwd = clean_pwd.strip("'\"")
            return self.wifi.connect(target_ssid, clean_pwd)

        # Connect to any connectible / open / best network
        if re.search(r"connect\s+(to\s+)?(any\s+)?(connectable|connectible|open|available|free|best)\s+(wifi|network)?", lower) or \
           re.search(r"connect\s+(to\s+)?any\s+network", lower) or \
           lower in ["connect wifi", "connect to wifi", "connect internet", "connect to internet"]:
            return self.wifi.connect_to_best_or_open()

        # Connect to specific network (or Wi-Fi vault alias)
        connect_specific = re.search(r"connect\s+(?:to\s+)?(?:network\s+)?['\"]?([a-zA-Z0-9_\-\s]+)['\"]?$", lower)
        if connect_specific:
            target_ssid = connect_specific.group(1).strip()
            if target_ssid not in ["wifi", "network", "internet", "any network", "any connectable network"]:
                vault_creds = self.memory.get_vault_credentials(target_ssid)
                if vault_creds:
                    return self.wifi.connect(vault_creds["ssid"], vault_creds.get("password"))
                return self.wifi.connect(target_ssid)

        # Show Wi-Fi passwords
        if re.search(r"\b(show|get|view|list|what\s+are)\s+(all\s+)?(wifi\s+passwords?|saved\s+passwords?)\b", lower) or \
           lower in ["wifi passwords", "wifi password", "saved wifi passwords", "saved passwords", "show wifi passwords"]:
            spec_match = re.search(r"(?:for|of)\s+['\"]?([a-zA-Z0-9_\-\s]+)['\"]?$", lower)
            spec_target = spec_match.group(1).strip() if spec_match else None
            return self.system.get_saved_wifi_passwords(filter_ssid=spec_target)

        # Scan Wi-Fi networks
        if re.search(r"\b(scan|show|list|find|display|get)\s+(available\s+)?(wifi|networks)\b", lower):
            networks = self.wifi.scan_networks()
            if not networks:
                return {"success": False, "message": "No visible Wi-Fi networks found."}
            top_networks = [f"{n['ssid']} ({n['signal']}%, {n['auth']})" for n in networks[:5]]
            return {
                "success": True,
                "action": "wifi_scan",
                "message": f"Found {len(networks)} networks. Strongest:\n" + "\n".join([f"- {t}" for t in top_networks]),
                "networks": networks
            }

        # Wi-Fi Status
        if re.search(r"\b(wifi\s+status|check\s+wifi|am\s+i\s+connected|is\s+wifi\s+connected|current\s+wifi|network\s+status)\b", lower):
            status = self.wifi.get_status()
            if status["connected"]:
                msg = f"Connected to '{status['ssid']}' with {status['signal']} signal ({status['radio_type']}, {status['auth']})."
            else:
                msg = "Wi-Fi is currently disconnected."
            return {"success": True, "action": "wifi_status", "message": msg, "details": status}

        # ==================== 2. AIRPLANE MODE, BLUETOOTH & SYSTEM RADIOS ====================
        # Airplane mode (distinguish open settings vs direct hardware toggle)
        if re.search(r"\b(airplane|flight\s+mode|airplane\s+mode|aeroplane|aeroplane\s+mode)\b", lower):
            if re.search(r"\b(open|show|access|view|go\s+to|settings|page)\b", lower):
                return self.system.open_windows_setting("airplane mode")
            if re.search(r"\b(off|disable|deactivate|stop|switch\s+off|turn\s+off|close)\b", lower):
                return self.system.toggle_airplane_mode(enable=False)
            if re.search(r"\b(on|enable|activate|turn\s+on|switch\s+on|start)\b", lower):
                return self.system.toggle_airplane_mode(enable=True)
            return self.system.open_windows_setting("airplane mode")

        # Energy / Battery Saver
        if re.search(r"\b(energy\s+saver|battery\s+saver|power\s+saver|eco\s+mode)\b", lower):
            if re.search(r"\b(open|show|access|view|go\s+to|settings|page)\b", lower):
                return self.system.open_windows_setting("battery saver")
            if re.search(r"\b(off|disable|deactivate|turn\s+off)\b", lower):
                return self.system.toggle_energy_saver(enable=False)
            if re.search(r"\b(on|enable|activate|turn\s+on)\b", lower):
                return self.system.toggle_energy_saver(enable=True)
            return self.system.open_windows_setting("battery saver")

        # Bluetooth
        if re.search(r"\b(bluetooth)\b", lower):
            if re.search(r"\b(open|show|access|view|go\s+to|settings|page)\b", lower):
                return self.system.open_windows_setting("bluetooth")
            if re.search(r"\b(off|disable|deactivate|turn\s+off)\b", lower):
                return self.system.toggle_bluetooth(enable=False)
            if re.search(r"\b(on|enable|activate|turn\s+on)\b", lower):
                return self.system.toggle_bluetooth(enable=True)
            return self.system.open_windows_setting("bluetooth")

        # Night Light
        if re.search(r"\b(night\s+light|blue\s+light)\b", lower):
            if re.search(r"\b(open|show|access|view|go\s+to|settings|page)\b", lower):
                return self.system.open_windows_setting("night light")
            if re.search(r"\b(off|disable|turn\s+off)\b", lower):
                return self.system.toggle_night_light(enable=False)
            if re.search(r"\b(on|enable|turn\s+on)\b", lower):
                return self.system.toggle_night_light(enable=True)
            return self.system.open_windows_setting("night light")

        # Dark Mode / Light Mode direct toggle
        if re.search(r"\b(dark\s+mode|dark\s+theme)\b", lower):
            if re.search(r"\b(off|disable|turn\s+off)\b", lower):
                return self.system.toggle_dark_mode(dark=False)
            return self.system.toggle_dark_mode(dark=True)
        if re.search(r"\b(light\s+mode|light\s+theme)\b", lower):
            if re.search(r"\b(off|disable|turn\s+off)\b", lower):
                return self.system.toggle_dark_mode(dark=True)
            return self.system.toggle_dark_mode(dark=False)

        # ==================== 2.5 WINDOWS SECURITY, DEFENDER & PROTECTION ====================
        # Real-Time Protection (e.g. "enable real time protection", "turn off real time protection")
        if re.search(r"\b(real[\s\-]?time\s+protection|antivirus\s+protection|threat\s+protection|virus\s+protection)\b", lower):
            if re.search(r"\b(off|disable|stop|deactivate|turn\s+off|switch\s+off|close)\b", lower):
                return self.system.defender_control("disable")
            elif re.search(r"\b(status|state|check|is|how\s+is|what\s+is)\b", lower):
                return self.system.defender_control("status")
            # Default: turn on / enable
            return self.system.defender_control("enable")

        # Windows Defender status & Virus Scans
        if re.search(r"\b(defender|antivirus|windows\s+security)\b", lower):
            if re.search(r"\b(quick\s+scan|scan\s+pc|scan\s+system|scan\s+virus|scan\s+for\s+viruses|scan)\b", lower):
                return self.system.defender_control("quick_scan")
            elif re.search(r"\b(full\s+scan)\b", lower):
                return self.system.defender_control("full_scan")
            elif re.search(r"\b(status|state|check|is\s+on|is\s+active|info)\b", lower):
                return self.system.defender_control("status")
            elif re.search(r"\b(open|show|page|launch)\b", lower):
                return self.system.open_windows_setting("defender")

        # Virus Scan direct commands
        if re.search(r"\b(scan\s+(?:my\s+)?(?:pc|computer|system|for\s+viruses|viruses)|virus\s+scan|quick\s+scan)\b", lower):
            return self.system.defender_control("quick_scan")
        if re.search(r"\b(full\s+scan|full\s+virus\s+scan)\b", lower):
            return self.system.defender_control("full_scan")

        # Windows Firewall
        if re.search(r"\b(firewall)\b", lower):
            if re.search(r"\b(on|enable|activate|turn\s+on|switch\s+on)\b", lower):
                return self.system.firewall_control("enable")
            elif re.search(r"\b(off|disable|deactivate|turn\s+off|switch\s+off)\b", lower):
                return self.system.firewall_control("disable")
            return self.system.firewall_control("status")

        # ==================== 2.6 MULTI-DISPLAY & SCREEN PROJECTION ====================
        if re.search(r"\b(duplicate\s+(?:screen|display|monitor)|mirror\s+(?:screen|display|monitor)|clone\s+(?:screen|display))\b", lower):
            return self.system.display_switch("clone")
        if re.search(r"\b(extend\s+(?:screen|display|monitor)|second\s+screen\s+extend|dual\s+monitor|dual\s+screen)\b", lower):
            return self.system.display_switch("extend")
        if re.search(r"\b(pc\s+screen\s+only|first\s+screen\s+only|internal\s+display\s+only|laptop\s+screen\s+only)\b", lower):
            return self.system.display_switch("internal")
        if re.search(r"\b(second\s+screen\s+only|external\s+(?:display|screen|monitor)\s+only|projector\s+only)\b", lower):
            return self.system.display_switch("external")

        # ==================== 3. WALLPAPER & BACKGROUND (DIRECT EXECUTION) ====================
        wallpaper_match = re.search(
            r"\b(?:change|set|update|switch)\s+(?:the\s+)?(?:desktop\s+)?(?:wallpaper|background)(?:\s+(?:to|with|as))?\s+['\"]?(.+?)['\"]?$",
            text,
            re.IGNORECASE
        )
        if wallpaper_match:
            img_target = wallpaper_match.group(1).strip()
            if img_target.lower() in ["picture", "image", "photo", "new", "settings"]:
                return self.system.open_windows_setting("wallpaper")
            return self.system.set_wallpaper(img_target)

        # ==================== 4. AUDIO & VOLUME CONTROLS ====================
        # Louder / Volume Up
        if re.search(r"\b(volume\s+up|louder|make\s+it\s+louder|increase\s+volume|raise\s+volume|turn\s+it\s+up|higher\s+sound|boost\s+volume)\b", lower):
            return self.system.volume_up()

        # Quieter / Volume Down
        if re.search(r"\b(volume\s+down|quieter|make\s+it\s+quieter|lower\s+volume|decrease\s+volume|lower\s+sound|turn\s+it\s+down|less\s+volume)\b", lower):
            return self.system.volume_down()

        # Mute / Silence
        if re.search(r"\b(mute|unmute|toggle\s+mute|silence|silent|shut\s+up|no\s+sound)\b", lower):
            return self.system.toggle_mute()

        # Set Volume percentage
        vol_pct = re.search(r"(?:set\s+)?volume\s+(?:to\s+)?(\d+)\s*%?", lower)
        if vol_pct:
            level = int(vol_pct.group(1))
            return self.system.set_volume_percent(level)

        # ==================== 3. CAMERA, SCREENSHOT & DISPLAY ====================
        # 3.1 Direct Camera Photo Capture (takes photo from webcam sensor)
        if re.search(r"\b(?:taking\s+a\s+pic|take\s+a\s+pic|take\s+pic|taking\s+pic|take\s+a\s+picture|take\s+picture|taking\s+picture|take\s+photo|taking\s+photo|capture\s+photo|click\s+a\s+pic|click\s+picture|snap)\s+(?:from|using|with)\s+(?:the\s+)?(?:camera|webcam)\b", lower) or \
           re.search(r"\b(?:camera\s+(?:pic|picture|photo|snapshot)|take\s+(?:a\s+)?selfie|capture\s+from\s+camera|pic\s+from\s+camera|picture\s+from\s+camera|photo\s+from\s+camera)\b", lower):
            return self.system.capture_camera_photo()

        # 3.2 Open Camera Application
        if re.search(r"\b(open\s+camera|launch\s+camera|start\s+camera|open\s+webcam|camera\s+app|camera|webcam)\b", lower):
            return self.system.open_app("camera")

        # 3.3 Screenshot / Screen Capture
        if re.search(r"\b(taking\s+a\s+pic|take\s+a\s+pic|take\s+pic|taking\s+pic|take\s+a\s+picture|take\s+picture|taking\s+picture|take\s+photo|taking\s+photo|capture\s+pic|capture\s+photo|click\s+a\s+pic|click\s+picture|screenshot|capture\s+screen|screen\s+shot|take\s+a\s+screenshot|screen\s+capture|snap\s+screen)\b", lower):
            return self.system.take_screenshot()

        # Brightness
        if re.search(r"\b(brighter|increase\s+brightness|screen\s+brighter)\b", lower):
            return self.system.set_brightness(100)
        if re.search(r"\b(dim|dimmer|lower\s+brightness|screen\s+darker|darker)\b", lower):
            return self.system.set_brightness(30)
        bright_match = re.search(r"(?:set\s+)?brightness\s+(?:to\s+)?(\d+)\s*%?", lower)
        if bright_match:
            level = int(bright_match.group(1))
            return self.system.set_brightness(level)

        # ==================== 4. SYSTEM CLEANUP & OPTIMIZATION ====================
        # Empty Recycle Bin
        if re.search(r"\b(empty|clean|clear)\s+(the\s+)?(recycle\s+bin|trash|bin)\b", lower):
            return self.system.empty_recycle_bin()

        # Clean Temp / Junk Files
        if re.search(r"\b(clean\s+temp|clean\s+temporary|clean\s+junk|clean\s+pc|clear\s+cache|free\s+up\s+space|speed\s+up\s+pc)\b", lower):
            return self.system.clean_temp_files()

        # Flush DNS
        if re.search(r"\b(flush\s+dns|clear\s+dns|reset\s+dns|speed\s+up\s+internet)\b", lower):
            return self.system.flush_dns()

        # Comprehensive Hardware Diagnostics & Specs
        if re.search(r"\b(diagnostics?|system\s+diagnostics?|hardware\s+diagnostics?|cpu\s+info|gpu\s+info|graphics\s+card|motherboard|specs|system\s+specs)\b", lower):
            return self.system.get_hardware_diagnostics()

        # Disk & Storage SMART Health
        if re.search(r"\b(disk\s+health|ssd\s+health|hdd\s+health|drive\s+health|smart\s+health|hard\s+drive\s+status|storage\s+health)\b", lower):
            return self.system.get_disk_health()

        # Battery Health Report (deep diagnostics)
        if re.search(r"\b(battery\s+health|battery\s+report|generate\s+battery\s+report|battery\s+diagnostics?|battery\s+cycles?)\b", lower):
            return self.system.get_battery_report()

        # Power Schemes (High performance, balanced, power saver)
        if re.search(r"\b(high\s+performance(\s+mode)?|performance\s+mode|boost\s+performance)\b", lower):
            return self.system.power_scheme_switch("high performance")
        if re.search(r"\b(balanced\s+mode|balanced\s+power)\b", lower):
            return self.system.power_scheme_switch("balanced")
        if re.search(r"\b(power\s+saver\s+mode|power\s+saving\s+mode|eco\s+power)\b", lower):
            return self.system.power_scheme_switch("power saver")

        # Startup Apps
        if re.search(r"\b(startup\s+apps|startup\s+programs|apps\s+on\s+boot|what\s+starts\s+with\s+windows|boot\s+apps)\b", lower):
            return self.system.get_startup_apps()

        # Windows Services Control
        svc_match = re.search(r"\b(?:(start|stop|restart|status)\s+service\s+['\"]?([a-zA-Z0-9_\-]+)['\"]?|service\s+['\"]?([a-zA-Z0-9_\-]+)['\"]?\s+(start|stop|restart|status))\b", lower)
        if svc_match:
            action = svc_match.group(1) or svc_match.group(4)
            sname = svc_match.group(2) or svc_match.group(3)
            return self.system.service_control(action, sname)

        # Basic System Specs & Diagnostics fallback
        if re.search(r"\b(system\s+info|hardware|ram\s+usage|how\s+much\s+ram|check\s+ram|disk\s+space|storage|free\s+space)\b", lower):
            return self.system.get_system_info()

        # Open Task Manager
        if re.search(r"\b(?:open|launch|start|run|show)\s+(?:the\s+)?task\s+manager\b", lower) or lower in ["task manager", "taskmanager", "taskmgr", "open taskmgr"]:
            return self.system.open_app("task manager")

        # Top processes / Diagnostics
        if re.search(r"\b(top\s+processes|heavy\s+apps|what\s+is\s+using\s+(ram|cpu|memory)|running\s+processes|what\s+is\s+lagging|show\s+processes)\b", lower):
            return self.system.get_top_processes(count=6)

        # Battery
        if re.search(r"\b(battery|battery\s+status|charge|power\s+status|how\s+much\s+battery|is\s+laptop\s+charging)\b", lower):
            return self.system.get_battery_status()

        # IP Address
        if re.search(r"\b(what\s+is\s+my\s+ip|my\s+ip|ip\s+address|ipconfig)\b", lower):
            ps = "Get-NetIPAddress -AddressFamily IPv4 | Where-Object {$_.InterfaceAlias -match 'Wi-Fi|Ethernet' -and $_.IPAddress -notlike '169.*'} | Select-Object InterfaceAlias, IPAddress | Format-Table -HideTableHeaders"
            res = self.system.run_powershell(ps)
            return {"success": True, "message": f"Your IP Address:\n{res.get('output', 'Not found')}"}

        # Ping
        ping_match = re.search(r"\b(?:ping|test\s+connection|check\s+internet)(?:\s+(?:to\s+)?(\S+))?\b", lower)
        if ping_match:
            host = ping_match.group(1) or "8.8.8.8"
            ps = f"Test-Connection -ComputerName {host} -Count 3 | Select-Object Address, ResponseTime | Format-Table -HideTableHeaders"
            res = self.system.run_powershell(ps)
            return {"success": True, "message": f"Ping results for {host}:\n{res.get('output', 'Completed')}"}

        # Uptime
        if re.search(r"\b(uptime|how\s+long\s+has\s+(?:the\s+)?pc\s+been\s+on)\b", lower):
            ps = "((Get-Date) - (Get-CimInstance Win32_OperatingSystem).LastBootUpTime).ToString('d\\ \\d\\a\\y\\s\\,\\ hh\\ \\h\\o\\u\\r\\s\\,\\ mm\\ \\m\\i\\n\\u\\t\\e\\s')"
            res = self.system.run_powershell(ps)
            return {"success": True, "message": f"System Uptime: {res.get('output', '')}"}

        # Date & Time
        if re.search(r"\b(what\s+time\s+is\s+it|current\s+time|today'?s?\s+date|what\s+is\s+the\s+date|time\s+now)\b", lower):
            res = self.system.run_powershell("Get-Date -Format 'dddd, MMMM dd, yyyy - hh:mm tt'")
            return {"success": True, "message": f"Current Time: {res.get('output', '')}"}

        # ==================== 5. FILE & FOLDER AUTOMATION ====================
        # Organize Downloads or folder
        if re.search(r"\b(organize|sort|clean)\s+(my\s+)?downloads(\s+folder)?\b", lower):
            return self.system.organize_directory()

        # Open specific special folders (e.g. "open downloads", "open desktop")
        folder_open = re.search(r"\bopen\s+(downloads|desktop|documents|pictures|videos|music|c\s+drive)\b", lower)
        if folder_open:
            f_name = folder_open.group(1).strip()
            return self.system.open_app(f_name)

        # Find files
        find_match = re.search(r"\b(?:find|search\s+for|locate)\s+file\s+['\"]?(.+?)['\"]?$", text, re.IGNORECASE)
        if find_match:
            filename = find_match.group(1).strip()
            if filename.lower() not in ["airplane", "energy saver", "battery saver", "airplane mode", "airplane file", "energy saver file"]:
                return self.system.find_files(filename)

        # Create file with content
        create_file_match = re.search(r"create\s+file\s+['\"]?([^'\"]+?)['\"]?\s+(?:with\s+content\s+|content\s+)['\"]?(.+?)['\"]?$", text, re.IGNORECASE)
        if create_file_match:
            path = create_file_match.group(1).strip()
            content = create_file_match.group(2).strip()
            return self.system.create_file(path, content)

        # Create folder
        create_dir_match = re.search(r"(?:make|create)\s+(?:a\s+)?(?:folder|directory)\s+(?:named\s+|called\s+)?['\"]?(.+?)['\"]?$", text, re.IGNORECASE)
        if create_dir_match:
            dir_name = create_dir_match.group(1).strip()
            return self.system.create_folder(dir_name)

        # ==================== 6. WINDOWS SETTINGS (DIRECT OPEN OR INTENT MATCH) ====================
        if lower in ["open settings", "settings", "windows settings", "system settings", "open system settings", "change settings"]:
            return self.system.open_windows_setting("settings")

        setting_target = None
        for setting_key in self.system.SETTINGS_MAP.keys():
            if re.search(rf"\b(?:open|change|view|go\s+to|access)\s+(?:the\s+)?{re.escape(setting_key)}(?:\s+settings|\s+page)?\b", lower) or \
               re.search(rf"\b{re.escape(setting_key)}\s+(?:settings|page|settings\s+page)\b", lower):
                setting_target = setting_key
                break
        if setting_target:
            return self.system.open_windows_setting(setting_target)

        # ==================== 7. CLIPBOARD ====================
        if re.search(r"\b(what\s+is\s+on\s+my\s+clipboard|read\s+clipboard|get\s+clipboard|paste)\b", lower):
            return self.system.clipboard_paste()

        copy_match = re.search(r"\b(?:copy\s+)(.+?)(?:\s+to\s+clipboard)\b", text, re.IGNORECASE)
        if copy_match:
            text_to_copy = copy_match.group(1).strip().strip("'\"")
            return self.system.clipboard_copy(text_to_copy)

        # ==================== 8. MEDIA & WEB ====================
        # YouTube search/play (e.g. "play lofi beats" or "play ... on youtube")
        play_match = re.search(r"\b(?:play\s+(.+?)(?:\s+on\s+youtube)?|listen\s+to\s+(.+)|search\s+youtube\s+for\s+(.+)|youtube\s+(.+))\b", text, re.IGNORECASE)
        if play_match:
            yt_query = next(q for q in play_match.groups() if q).strip()
            return self.system.search_youtube(yt_query)

        # Direct Websites & Web Services
        site_match = re.search(r"\bopen\s+([a-zA-Z0-9_\-\.]+)(?:\s+website|\s+site)?$", lower)
        if site_match:
            site_candidate = site_match.group(1).strip()
            if site_candidate in self.system.WEB_SERVICES or "." in site_candidate:
                return self.system.open_app(site_candidate)

        # Search / Google / Gemini Query
        search_match = re.search(r"\b(?:search\s+(?:for\s+|web\s+for\s+|google\s+for\s+|gemini\s+for\s+)?|google\s+|gemini\s+|ask\s+gemini\s+)(.+)$", text, re.IGNORECASE)
        if search_match:
            query = search_match.group(1).strip()
            if "google" in lower.split()[0] or "search google" in lower:
                return self.system.search_web(query)
            return self.gemini_engine.query(query, system_controller=self.system)

        # ==================== 9. POWER & WORKSTATION ====================
        # Lock device / workstation
        if re.search(r"\b(lock\s*(this\s+device|device|pc|this\s+pc|my\s+pc|the\s+pc|computer|my\s+computer|workstation|screen|my\s+screen)?)\b", lower) and not re.search(r"\b(clock|unlock)\b", lower):
            return self.system.power_control("lock")

        # Sleep
        if re.search(r"\b(sleep|put\s+to\s+sleep|sleep\s+pc|sleep\s+computer)\b", lower):
            return self.system.power_control("sleep")

        # Last Boot / Restart Time Info Query (must run BEFORE restart PC trigger)
        if re.search(r"\b(last\s+(?:boot|reboot|restart)|(?:boot|reboot|restart)\s+time|when\s+was\s+(?:the\s+|my\s+)?(?:pc|laptop|computer|system)\s+(?:started|restarted|rebooted))\b", lower):
            ps = "Get-CimInstance Win32_OperatingSystem | Select-Object LastBootUpTime | Format-List"
            res = self.system.run_powershell(ps)
            return {"success": True, "action": "last_boot_time", "message": res.get("output", "") or "Could not query boot time."}

        # Abort shutdown or restart
        if re.search(r"\b(cancel|abort|stop)\s+(?:the\s+)?(shutdown|shut\s+down|restart|reboot|power\s+off)\b", lower):
            return self.system.power_control("abort")

        # Restart PC (e.g. "restart this pc", "restart in 5 minutes", "restart after 30s", "restart at 11 pm")
        if re.search(r"\b(restart|reboot)\b", lower) and not re.search(r"\b(how\s+to|what\s+is|why\s+did)\b", lower):
            delay, note = self._parse_power_delay(lower)
            if delay is None:
                return {
                    "success": False,
                    "action": "power_missing_time",
                    "message": "Please specify when to restart, e.g. `restart in 5 minutes`, `restart after 30 seconds`, or `restart at 11:30 pm`."
                }
            return self.system.power_control("restart", timer_seconds=delay, time_note=note)

        # Shutdown PC (e.g. "shutdown this pc", "shutdown in 5 minutes", "power off", "turn off this laptop")
        if re.search(r"\b(shutdown|shut\s+down|power\s+off|turn\s+off\s+(?:the\s+|this\s+|my\s+)?(?:pc|laptop|computer|system|device))\b", lower) and not re.search(r"\b(how\s+to|what\s+is|why\s+did)\b", lower):
            delay, note = self._parse_power_delay(lower)
            if delay is None:
                return {
                    "success": False,
                    "action": "power_missing_time",
                    "message": "Please specify when to shut down, e.g. `shutdown in 10 minutes`, `shutdown after 60 seconds`, or `shutdown at 11:30 pm`."
                }
            return self.system.power_control("shutdown", timer_seconds=delay, time_note=note)

        # ==================== 9.5 TASKBAR & TAB AUTOMATION ====================
        # 1. Close all tabs
        if re.search(r"\b(close|shut|exit|kill)\s+all\s+(?:browser\s+)?tabs?\b", lower) or \
           lower in ["close all tabs", "close every tab", "close tabs", "close all browser tabs", "close all the tabs"]:
            return self.system.close_all_tabs()

        # 2. Close particular tab (e.g. "close youtube tab", "close a particular tab monkeytype", "close tab claude")
        part_tab_match = re.search(r"\b(?:close|shut|kill|end)\s+(?:a\s+)?(?:particular\s+)?tab(?:\s+(?:named\s+|called\s+|for\s+|of\s+|with\s+name\s+)?['\"]?([^'\"]+?)['\"]?)?$", lower)
        if part_tab_match and part_tab_match.group(1):
            tab_target = part_tab_match.group(1).strip()
            if tab_target not in ["all", "all tabs", "the tab", "current", "active", "this"]:
                return self.system.close_particular_tab(tab_target)

        # "close [name] tab" (e.g. "close youtube tab", "close monkeytype tab", "close github tab")
        name_tab_match = re.search(r"\b(?:close|shut|kill|end)\s+(?:the\s+)?(['\"][^'\"]+['\"]|[a-zA-Z0-9_\-\.\s]+?)\s+tab\b", lower)
        if name_tab_match:
            tab_target = name_tab_match.group(1).strip().strip("'\"")
            if tab_target not in ["all", "every", "this", "the", "current", "active", "a", "particular"]:
                return self.system.close_particular_tab(tab_target)

        # 3. Close current / active tab (e.g. "close tab", "close this tab", "close current tab")
        if re.search(r"\b(close|shut)\s+(?:the\s+|this\s+|current\s+|active\s+)?tab\b", lower) or \
           lower in ["close tab", "close active tab", "close current tab", "close this tab"]:
            return self.system.close_active_tab()

        # 4. Close all tasks from taskbar / all windows
        if re.search(r"\b(?:close|end|kill|terminate|stop)\s+all\s+(?:the\s+)?(?:tasks?|windows?|apps?)(?:\s+from\s+(?:the\s+)?task\s*bar)?\b", lower) or \
           re.search(r"\bfrom\s+(?:the\s+)?task\s*bar\s+(?:close|end|kill)\s+all\s+(?:tasks?|windows?)\b", lower) or \
           lower in ["close all tasks from the taskbar", "close all tasks from taskbar", "close all tasks from the task barr", "close all tasks", "close all windows", "end all tasks from taskbar", "end all tasks"]:
            return self.system.close_all_tasks_from_taskbar()

        # 5. List tasks on taskbar
        if re.search(r"\b(?:list|show|what\s+are)\s+(?:all\s+)?(?:the\s+)?tasks?\s+(?:on|from|in)\s+(?:the\s+)?task\s*bar\b", lower) or \
           lower in ["tasks on taskbar", "taskbar tasks", "open tasks", "list tasks", "tasks"]:
            return self.system.list_taskbar_tasks()

        # 6. End / close task from taskbar (e.g. "end the task from the taskbar", "end task brave", "close chrome from taskbar")
        # 6.1 "end/close task [name] from taskbar" or "end/close task [name]"
        end_task_spec = re.search(r"\b(?:end|close|kill|terminate)\s+(?:the\s+)?task\s+(?:named\s+|called\s+)?['\"]?([^'\"]+?)['\"]?(?:\s+from\s+(?:the\s+)?task\s*bar)?$", lower)
        if end_task_spec:
            spec_target = end_task_spec.group(1).strip()
            if spec_target and spec_target not in ["from", "the", "all", "all tasks"]:
                return self.system.close_task_from_taskbar(spec_target)

        # 6.2 "close [name] from taskbar"
        close_from_tb = re.search(r"\b(?:close|end|kill|terminate)\s+([a-zA-Z0-9_\-\s]+)\s+from\s+(?:the\s+)?task\s*bar\b", lower)
        if close_from_tb:
            spec_target = close_from_tb.group(1).strip()
            if spec_target not in ["all", "all tasks", "the task"]:
                return self.system.close_task_from_taskbar(spec_target)

        # 6.3 General "end the task from the taskbar" (no target specified -> close active/topmost taskbar window)
        if re.search(r"\b(?:end|close|kill|terminate)\s+(?:the\s+)?task\s+from\s+(?:the\s+)?task\s*bar\b", lower) or \
           re.search(r"\bfrom\s+(?:the\s+)?task\s*bar\s+(?:end|close|kill)\s+(?:the\s+)?task\b", lower) or \
           lower in ["end the task from the task barr", "end task from taskbar", "close task from taskbar", "end the task from taskbar", "end task"]:
            return self.system.close_task_from_taskbar(target=None)

        # ==================== 10. UNIVERSAL APPLICATION OPEN / CLOSE ====================
        # Close app
        close_app_match = re.search(r"\b(?:close|kill|terminate|stop|exit)\s+([a-zA-Z0-9_\-\s]+)$", lower)
        if close_app_match:
            app_to_close = close_app_match.group(1).strip()
            if app_to_close not in ["wifi", "the pc", "computer"]:
                return self.system.close_app(app_to_close)

        # Check if the command is a combined system task or code generation
        is_system_task = any(w in lower for w in [
            "make a", "create a", "write a", "program where", "code where", 
            "program that", "code that", "script that", "and to make", 
            "and make", "and create", "and write", "change in the system", "changes in the system"
        ])
        if is_system_task:
            return self.gemini_engine.query(text, system_controller=self.system)

        # Open app (e.g. "open brave", "launch excel", "open notes app in my system")
        open_app_match = re.search(r"\b(?:open|launch|start|run)\s+([a-zA-Z0-9_\-\s\.\(\)]+)$", lower)
        if open_app_match:
            app_to_open = open_app_match.group(1).strip()
            if app_to_open not in ["wifi", "available networks", "network", "settings"]:
                resolved_app = self.memory.resolve_app(app_to_open)
                res = self.system.open_app(resolved_app)
                # If app was not found locally and query looks like a complex intent, let Gemini handle it
                if not res.get("success", False) and len(app_to_open.split()) > 2:
                    return self.gemini_engine.query(text, system_controller=self.system)
                return res

        # What if the user JUST typed the app name? (e.g. "brave", "excel", "chrome", "notepad", "word")
        installed_app_path = self.system.find_installed_app(lower)
        if installed_app_path and len(lower.split()) <= 3:
            return self.system.open_app(lower)

        # ==================== 11. DIRECT SHELL & POWERSHELL COMMANDS ====================
        cmd_match = re.search(r"\b(?:run\s+command|run\s+powershell|execute|cmd|terminal)\s+(.+)$", text, re.IGNORECASE)
        if cmd_match:
            raw_cmd = cmd_match.group(1).strip()
            return self.system.run_powershell(raw_cmd)

        # Common shell command keywords
        first_word = lower.split()[0] if lower.split() else ""
        if first_word in ["dir", "ipconfig", "whoami", "hostname", "get-process", "get-service", "get-date", "systeminfo", "netstat", "wmic", "tree", "winget", "pip", "python"]:
            return self.system.run_powershell(text)

        # ==================== 12. DYNAMIC POWERSHELL SYNTHESIZER (100% OFFLINE) ====================
        synthesized_ps = self._synthesize_powershell(text)
        if synthesized_ps:
            res = self.system.run_powershell(synthesized_ps)
            if res.get("success") and res.get("output"):
                return {"success": True, "action": "synthesized_query", "message": res.get("output")}

        # Check if user input contains a direct PowerShell cmdlet (e.g. Get-..., Start-..., Test-...)
        if re.search(r"\b[A-Za-z]+-[A-Za-z]+\b", text):
            ps_res = self.system.run_powershell(text)
            if ps_res.get("success") and ps_res.get("output"):
                return {"success": True, "action": "powershell_cmdlet", "message": ps_res.get("output")}

        # Check if user wants to set Gemini API key directly via chat
        key_match = re.search(r"\b(?:set\s+gemini\s+key|gemini\s+api\s+key|gemini\s+key|set\s+api\s+key)\s+([a-zA-Z0-9_\-]+)$", text, re.IGNORECASE)
        if key_match:
            k = key_match.group(1).strip()
            self.gemini_engine.set_api_key(k)
            return {"success": True, "action": "set_key", "message": "✓ Gemini API Key saved! Online Gemini search & intelligence activated."}

        # Check if any keyword in user prompt matches SETTINGS_MAP
        for skey in self.system.SETTINGS_MAP.keys():
            if skey in lower and len(skey) > 3:
                return self.system.open_windows_setting(skey)

        # ==================== 13. GEMINI SEARCH ENGINE & WEB INTELLIGENCE ====================
        # When network is available, route to Gemini search engine to allow doing literally anything!
        if is_online():
            return self.gemini_engine.query(text, system_controller=self.system)

        # Offline Fallback when network is disconnected
        return {
            "success": True,
            "action": "offline_fallback",
            "message": f"JARVIS System Mind (Offline Mode): Attended to '{text}'.\n• Subsystems: Online (Security, Display, Drives, Radios, Power)\n• Connect to network to enable Gemini search engine for unlimited intelligence and autonomous web tasks."
        }

    def _synthesize_powershell(self, user_prompt: str) -> Optional[str]:
        """Synthesize PowerShell commands on the fly for arbitrary user requests."""
        lower = user_prompt.lower().strip()

        # Storage & Free space
        if any(k in lower for k in ["free space", "disk usage", "storage", "drive space", "c drive space"]):
            return "Get-PSDrive -PSProvider FileSystem | Select-Object Root, @{N='FreeGB';E={[math]::Round($_.Free/1GB,1)}}, @{N='TotalGB';E={[math]::Round(($_.Used+$_.Free)/1GB,1)}} | Format-Table -AutoSize"

        # Processor & CPU
        if any(k in lower for k in ["processor", "cpu name", "what cpu", "how many cores", "cpu cores", "processor speed"]):
            return "Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed | Format-List"

        # Memory / RAM
        if any(k in lower for k in ["how much ram", "installed ram", "ram capacity", "memory capacity", "physical memory"]):
            return "$m = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB; [PSCustomObject]@{TotalRAM_GB=[math]::Round($m,1)} | Format-List"

        # GPU / Graphics card
        if any(k in lower for k in ["gpu", "graphics card", "video card", "display card", "video controller"]):
            return "Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion, VideoProcessor | Format-List"

        # Motherboard & BIOS
        if any(k in lower for k in ["motherboard", "bios", "baseboard", "bios version", "system model"]):
            return "Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer, Product, SerialNumber | Format-List"

        # Windows Version & OS build
        if any(k in lower for k in ["windows version", "os build", "windows build", "os version", "what windows"]):
            return "Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, BuildNumber, OSArchitecture | Format-List"

        # Installed programs & apps
        if any(k in lower for k in ["installed apps", "installed programs", "installed software", "list apps", "list programs"]):
            return "Get-ItemProperty HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*, HKLM:\\Software\\Wow6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\* | Where-Object DisplayName | Select-Object -First 15 DisplayName, DisplayVersion | Format-Table -AutoSize"

        # USB Devices
        if any(k in lower for k in ["usb", "usb devices", "connected usb", "flash drive"]):
            return "Get-PnpDevice -Class USB | Where-Object Status -eq 'OK' | Select-Object -First 12 FriendlyName | Format-Table -AutoSize"

        # Audio / Sound devices
        if any(k in lower for k in ["audio devices", "sound devices", "speakers", "microphones", "output devices"]):
            return "Get-PnpDevice -Class Media, AudioEndpoint | Where-Object Status -eq 'OK' | Select-Object FriendlyName, Status | Format-Table -AutoSize"

        # Printers
        if any(k in lower for k in ["printer", "printers", "connected printers"]):
            return "Get-Printer | Select-Object Name, DriverName, PortName | Format-Table -AutoSize"

        # Network Adapters
        if any(k in lower for k in ["network adapters", "mac address", "ethernet adapter", "wifi adapter"]):
            return "Get-NetAdapter | Select-Object Name, InterfaceDescription, Status, MacAddress, LinkSpeed | Format-Table -AutoSize"

        # Open / Listening Ports
        if any(k in lower for k in ["open ports", "listening ports", "active ports", "port status"]):
            return "Get-NetTCPConnection -State Listen | Select-Object -First 12 LocalAddress, LocalPort | Format-Table -AutoSize"

        # Environment variables
        if any(k in lower for k in ["environment variables", "env vars", "system path", "path variable"]):
            return "Get-ChildItem Env: | Select-Object -First 15 Name, Value | Format-Table -AutoSize"

        # Drives, Volumes & Partitions
        if any(k in lower for k in ["drives", "partitions", "volumes", "disk volumes"]):
            return "Get-Volume | Select-Object DriveLetter, FileSystemLabel, FileSystem, @{N='SizeGB';E={[math]::Round($_.Size/1GB,1)}}, @{N='FreeGB';E={[math]::Round($_.SizeRemaining/1GB,1)}} | Format-Table -AutoSize"

        # Bluetooth devices
        if any(k in lower for k in ["bluetooth devices", "paired devices", "paired bluetooth"]):
            return "Get-PnpDevice -Class Bluetooth | Where-Object Status -eq 'OK' | Select-Object -First 10 FriendlyName | Format-Table -AutoSize"

        # Current User
        if any(k in lower for k in ["current user", "whoami", "logged in user", "username"]):
            return "[System.Security.Principal.WindowsIdentity]::GetCurrent().Name"

        # Timezone
        if any(k in lower for k in ["timezone", "time zone"]):
            return "Get-TimeZone | Select-Object Id, DisplayName, StandardName | Format-List"

        # Last Boot time / restart time
        if any(k in lower for k in ["last boot", "reboot time", "boot time", "when was pc started"]):
            return "Get-CimInstance Win32_OperatingSystem | Select-Object LastBootUpTime | Format-List"

        # Desktop files
        if "desktop files" in lower:
            return "Get-ChildItem -Path ([Environment]::GetFolderPath('Desktop')) | Select-Object Name, Length, LastWriteTime | Format-Table -AutoSize"

        # Services list
        if "list services" in lower or "running services" in lower or "all services" in lower:
            return "Get-Service | Where-Object Status -eq 'Running' | Select-Object -First 15 DisplayName, Status | Format-Table -AutoSize"

        # Screen resolution
        if "screen resolution" in lower or "resolution" in lower:
            return "Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.Screen]::AllScreens | Select-Object DeviceName, Bounds | Format-Table -AutoSize"

        return None

    @staticmethod
    def _parse_power_delay(lower: str) -> Tuple[Optional[int], str]:
        """Parse delay in seconds and optional clock label from restart/shutdown text."""
        s = lower.strip()
        s = re.sub(r"\bhalf\s+(?:an\s+)?hour\b", "30 minutes", s)
        word_nums = {
            "a": "1", "an": "1", "one": "1", "two": "2", "three": "3", "four": "4",
            "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
            "fifteen": "15", "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50", "sixty": "60"
        }
        unit_pat = r"(hours?|hrs?|hr|minutes?|mins?|min|seconds?|secs?|sec)"
        for word, digit in word_nums.items():
            s = re.sub(rf"\b{word}\s+{unit_pat}\b", rf"{digit} \1", s)

        # 1. Wall-clock target time ("at midnight", "at noon", "at 10:30 pm", "at 23:00")
        clock_word = re.search(r"\bat\s+(midnight|noon)\b", s)
        if clock_word:
            now = datetime.now()
            hour = 0 if clock_word.group(1) == "midnight" else 12
            target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
            if target <= now:
                target += timedelta(days=1)
            return max(1, int((target - now).total_seconds())), f"at {target.strftime('%I:%M %p').lstrip('0')}"

        clock_match = re.search(r"\bat\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", s)
        if clock_match:
            hour = int(clock_match.group(1))
            minute = int(clock_match.group(2) or 0)
            ampm = clock_match.group(3)
            if 0 <= hour <= 23 and 0 <= minute <= 59:
                now = datetime.now()
                if ampm == "pm" and hour < 12:
                    hour += 12
                elif ampm == "am" and hour == 12:
                    hour = 0
                elif not ampm and hour <= 12 and now.hour >= 12 and (hour + 12) > now.hour and hour != 0:
                    hour += 12
                target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if target <= now:
                    target += timedelta(days=1)
                return max(1, int((target - now).total_seconds())), f"at {target.strftime('%I:%M %p').lstrip('0')}"

        # 2. Relative durations ("in 5 minutes", "after 30s", "1 hour 30 minutes", "2h")
        unit_matches = list(re.finditer(r"(\d+)\s*(hours?|hrs?|hr|h|minutes?|mins?|min|m|seconds?|secs?|sec|s)\b", s))
        if unit_matches:
            total = 0
            for m in unit_matches:
                val = int(m.group(1))
                unit = m.group(2)
                if unit.startswith("h"):
                    total += val * 3600
                elif unit.startswith("m"):
                    total += val * 60
                else:
                    total += val
            return total, ""

        # 3. Bare integer after prepositions ("in 60", "after 120", "for 30") -> seconds
        bare_num = re.search(r"\b(?:in|after|for|timer)\s+(\d+)\b", s)
        if bare_num:
            return int(bare_num.group(1)), ""

        # 4. Explicit immediate execution cues
        if re.search(r"\b(now|immediately|right\s+now|instantly|straight\s+away)\b", s):
            return 0, ""

        # 5. Unparsed scheduling intent -> never fall back to an instant 0s power action
        if re.search(r"\b(?:in\s+\S+\s*(?:time|later|few|some|any)|after|at|later|timer|delay|schedule|particular\s+time|some\s*time)\b", s):
            return None, "missing_time"

        # 6. Plain command without "now" -> 5s grace window so the user sees the restart/shutdown toast
        return 5, ""
