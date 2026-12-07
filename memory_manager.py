import json
import re
from pathlib import Path
from typing import Dict, Any, List, Optional

BASE_DIR = Path(__file__).resolve().parent
MEMORY_FILE = BASE_DIR / "memory.json"

DEFAULT_MEMORY = {
    "user_profile": {
        "name": "User",
        "preferred_wifi": ""
    },
    "custom_macros": {
        "work mode": ["open wifi and connect to any connectible network", "open chrome"],
        "chill mode": ["volume 50", "open spotify"],
        "good night": ["mute", "lock pc"]
    },
    "wifi_vault": {},
    "app_aliases": {
        "browser": "chrome",
        "editor": "code",
        "music": "spotify",
        "calc": "calculator",
        "files": "explorer"
    },
    "custom_phrases": {}
}

class MemoryManager:
    """Persistent Long-Term Memory and Interactive Training Manager for OmniPilot AI."""

    def __init__(self):
        self.memory = self.load_memory()

    def load_memory(self) -> Dict[str, Any]:
        """Load memory from disk or initialize defaults."""
        if MEMORY_FILE.exists():
            try:
                with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    # Merge with default structure to prevent missing keys
                    merged = DEFAULT_MEMORY.copy()
                    merged.update(data)
                    return merged
            except Exception as e:
                print(f"Error reading memory.json: {e}")
        self.save_memory(DEFAULT_MEMORY)
        return DEFAULT_MEMORY.copy()

    def save_memory(self, data: Optional[Dict[str, Any]] = None) -> bool:
        """Persist memory to disk."""
        if data is not None:
            self.memory = data
        try:
            with open(MEMORY_FILE, "w", encoding="utf-8") as f:
                json.dump(self.memory, f, indent=4)
            return True
        except Exception as e:
            print(f"Error saving memory.json: {e}")
            return False

    def train_macro(self, trigger_phrase: str, actions: List[str]) -> bool:
        """Train a custom command macro (e.g. 'work mode' -> ['open chrome', 'volume 30'])."""
        clean_trigger = trigger_phrase.lower().strip()
        if not clean_trigger or not actions:
            return False
        if "custom_macros" not in self.memory:
            self.memory["custom_macros"] = {}
        self.memory["custom_macros"][clean_trigger] = actions
        return self.save_memory()

    def remove_macro(self, trigger_phrase: str) -> bool:
        """Remove a trained macro."""
        clean_trigger = trigger_phrase.lower().strip()
        if clean_trigger in self.memory.get("custom_macros", {}):
            del self.memory["custom_macros"][clean_trigger]
            return self.save_memory()
        return False

    def train_wifi_vault(self, ssid: str, password: str, alias: Optional[str] = None) -> bool:
        """Store Wi-Fi network and password with optional alias (e.g. 'my hotspot')."""
        clean_ssid = ssid.strip()
        if "wifi_vault" not in self.memory:
            self.memory["wifi_vault"] = {}

        self.memory["wifi_vault"][clean_ssid] = {
            "password": password.strip(),
            "alias": (alias.lower().strip() if alias else "")
        }
        return self.save_memory()

    def get_vault_credentials(self, query: str) -> Optional[Dict[str, str]]:
        """Find stored Wi-Fi credentials by SSID or alias."""
        clean_q = query.lower().strip()
        vault = self.memory.get("wifi_vault", {})

        # Direct SSID match
        for ssid, data in vault.items():
            if ssid.lower() == clean_q:
                return {"ssid": ssid, "password": data.get("password", "")}

        # Alias match (e.g. 'my hotspot', 'home wifi')
        for ssid, data in vault.items():
            alias = data.get("alias", "").lower()
            if alias and (alias in clean_q or clean_q in alias):
                return {"ssid": ssid, "password": data.get("password", "")}

        return None

    def train_app_alias(self, alias_name: str, target_app: str) -> bool:
        """Teach a custom app alias (e.g. 'notes' -> 'notepad')."""
        clean_alias = alias_name.lower().strip()
        clean_target = target_app.lower().strip()
        if not clean_alias or not clean_target:
            return False
        if "app_aliases" not in self.memory:
            self.memory["app_aliases"] = {}
        self.memory["app_aliases"][clean_alias] = clean_target
        return self.save_memory()

    def resolve_app(self, app_query: str) -> str:
        """Resolve app query through learned aliases."""
        clean = app_query.lower().strip()
        return self.memory.get("app_aliases", {}).get(clean, app_query)

    def check_macro(self, text: str) -> Optional[List[str]]:
        """Check if user command matches a trained macro."""
        clean = text.lower().strip()
        macros = self.memory.get("custom_macros", {})
        # Exact match
        if clean in macros:
            return macros[clean]
        # Partial trigger match (e.g. "turn on work mode" or "activate chill mode")
        for trigger, actions in macros.items():
            if re.search(rf"\b{re.escape(trigger)}\b", clean):
                return actions
        return None

    def parse_natural_training(self, text: str) -> Optional[Dict[str, Any]]:
        """Parse natural language training instructions from chat."""
        clean = text.strip()

        # 1. Teach Macro: "learn: when I say [phrase], [actions]" or "train: [phrase] -> [actions]"
        macro_match = re.search(
            r"(?:learn|train|teach)\s*(?:me|ai)?\s*[:=]?\s*(?:when\s+i\s+say\s+)?['\"]?([^'\",]+?)['\"]?\s*(?:,|->|do|then|execute)\s+(.+)$",
            clean,
            re.IGNORECASE
        )
        if macro_match:
            trigger = macro_match.group(1).strip()
            action_raw = macro_match.group(2).strip()
            # Split actions if multiple (e.g. "open chrome and mute volume")
            actions = [a.strip() for a in re.split(r",|\s+and\s+then\s+|\s*;\s*", action_raw) if a.strip()]
            if not actions:
                actions = [action_raw]
            self.train_macro(trigger, actions)
            return {
                "type": "macro",
                "trigger": trigger,
                "actions": actions,
                "message": f"Learned successfully! Whenever you say '{trigger}', I will execute: {', '.join(actions)}."
            }

        # 2. Teach Wi-Fi: "remember wifi [SSID] password is [PASSWORD]" or "remember my hotspot is [SSID] with password [PASSWORD]"
        wifi_match = re.search(
            r"remember\s+(?:wifi\s+|network\s+)?(?:['\"]?(.+?)['\"]?\s+(?:is\s+|as\s+))?['\"]?(.+?)['\"]?\s+(?:and\s+its\s+|with\s+)?password\s+(?:is\s+)?['\"]?(\S+)['\"]?",
            clean,
            re.IGNORECASE
        )
        if wifi_match:
            alias = wifi_match.group(1) or ""
            ssid = wifi_match.group(2).strip()
            pwd = wifi_match.group(3).strip()
            if not alias and "my " in ssid.lower():
                alias = ssid
            self.train_wifi_vault(ssid, pwd, alias=alias)
            alias_note = f" (aliased as '{alias}')" if alias else ""
            return {
                "type": "wifi",
                "ssid": ssid,
                "password": pwd,
                "alias": alias,
                "message": f"Saved network '{ssid}'{alias_note} to Wi-Fi Vault! You can now connect anytime just by saying 'connect to {alias or ssid}'."
            }

        # 3. Teach App Alias: "remember [alias] is [app]" or "alias [name] = [target]"
        alias_match = re.search(
            r"(?:remember|alias|set\s+alias)\s+['\"]?(.+?)['\"]?\s+(?:is|=|as)\s+['\"]?(.+?)['\"]?$",
            clean,
            re.IGNORECASE
        )
        if alias_match and "wifi" not in clean.lower() and "password" not in clean.lower():
            alias_name = alias_match.group(1).strip()
            target = alias_match.group(2).strip()
            self.train_app_alias(alias_name, target)
            return {
                "type": "alias",
                "alias": alias_name,
                "target": target,
                "message": f"Saved alias! '{alias_name}' will now resolve to '{target}'."
            }

        return None
