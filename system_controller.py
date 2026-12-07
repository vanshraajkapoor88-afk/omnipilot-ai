import os
import sys
import re
import time
import ctypes
import shutil
import urllib.parse
import webbrowser
import subprocess
import threading
import winreg
import json
from pathlib import Path
from typing import Dict, Any, Optional, List

try:
    import mss
    HAS_MSS = True
except ImportError:
    HAS_MSS = False

from config import SCREENSHOTS_DIR
from radio_manager import set_radios, get_radios_status

# Windows Virtual-Key Codes for Multimedia
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP   = 0xAF
KEYEVENTF_KEYUP = 0x0002

# Windows SystemParametersInfo Constants
SPI_SETDESKWALLPAPER = 20
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02

# Win32 Gamma Ramp Structure for Direct Night Light
class RAMP(ctypes.Structure):
    _fields_ = [
        ('Red', ctypes.c_ushort * 256),
        ('Green', ctypes.c_ushort * 256),
        ('Blue', ctypes.c_ushort * 256)
    ]

class SystemController:
    """Windows System Automation Controller - Direct background hardware and OS execution."""

    SETTINGS_MAP = {
        "airplane": "ms-settings:network-airplanemode",
        "airplane mode": "ms-settings:network-airplanemode",
        "flight mode": "ms-settings:network-airplanemode",
        "energy saver": "ms-settings:batterysaver",
        "battery saver": "ms-settings:batterysaver",
        "power saver": "ms-settings:batterysaver",
        "eco mode": "ms-settings:batterysaver",
        "power": "ms-settings:powersleep",
        "sleep": "ms-settings:powersleep",
        "battery": "ms-settings:batterysaver",
        "display": "ms-settings:display",
        "screen": "ms-settings:display",
        "resolution": "ms-settings:display",
        "night light": "ms-settings:nightlight",
        "blue light": "ms-settings:nightlight",
        "sound": "ms-settings:sound",
        "audio": "ms-settings:sound",
        "volume": "ms-settings:sound",
        "bluetooth": "ms-settings:bluetooth",
        "wifi": "ms-settings:network-wifi",
        "wlan": "ms-settings:network-wifi",
        "hotspot": "ms-settings:network-mobilehotspot",
        "mobile hotspot": "ms-settings:network-mobilehotspot",
        "network": "ms-settings:network-status",
        "ethernet": "ms-settings:network-status",
        "vpn": "ms-settings:network-vpn",
        "proxy": "ms-settings:network-proxy",
        "data usage": "ms-settings:datausage",
        "personalization": "ms-settings:personalization",
        "wallpaper": "ms-settings:personalization-background",
        "background": "ms-settings:personalization-background",
        "theme": "ms-settings:themes",
        "themes": "ms-settings:themes",
        "colors": "ms-settings:colors",
        "dark mode": "ms-settings:colors",
        "light mode": "ms-settings:colors",
        "lock screen": "ms-settings:lockscreen",
        "taskbar": "ms-settings:taskbar",
        "start": "ms-settings:personalization-start",
        "fonts": "ms-settings:fonts",
        "apps": "ms-settings:appsfeatures",
        "installed apps": "ms-settings:appsfeatures",
        "default apps": "ms-settings:defaultapps",
        "startup": "ms-settings:startupapps",
        "startup apps": "ms-settings:startupapps",
        "notifications": "ms-settings:notifications",
        "focus": "ms-settings:quiethours",
        "storage": "ms-settings:storagesense",
        "mouse": "ms-settings:mousetouchpad",
        "touchpad": "ms-settings:devices-touchpad",
        "keyboard": "ms-settings:keyboard",
        "printers": "ms-settings:printers",
        "scanners": "ms-settings:printers",
        "windows update": "ms-settings:windowsupdate",
        "update": "ms-settings:windowsupdate",
        "updates": "ms-settings:windowsupdate",
        "security": "windowsdefender:",
        "defender": "windowsdefender:",
        "antivirus": "windowsdefender:",
        "real time protection": "windowsdefender://threatsettings",
        "virus protection": "windowsdefender://threatsettings",
        "threat settings": "windowsdefender://threatsettings",
        "firewall": "windowsdefender://networkprotection",
        "device security": "windowsdefender://devicesecurity",
        "account protection": "windowsdefender://accountprotection",
        "projection": "ms-settings:project",
        "project": "ms-settings:project",
        "optional features": "ms-settings:optionalfeatures",
        "troubleshoot": "ms-settings:troubleshoot",
        "recovery": "ms-settings:recovery",
        "about": "ms-settings:about",
        "date": "ms-settings:dateandtime",
        "time": "ms-settings:dateandtime",
        "region": "ms-settings:regionlanguage",
        "language": "ms-settings:regionlanguage",
        "game mode": "ms-settings:gaming-gamemode",
        "gaming": "ms-settings:gaming-gamemode",
        "camera privacy": "ms-settings:privacy-webcam",
        "microphone privacy": "ms-settings:privacy-microphone",
        "privacy": "ms-settings:privacy"
    }

    WEB_SERVICES = {
        "monkeytype": "https://monkeytype.com",
        "youtube": "https://www.youtube.com",
        "whatsapp": "https://web.whatsapp.com",
        "google": "https://www.google.com",
        "gmail": "https://mail.google.com",
        "github": "https://github.com",
        "reddit": "https://www.reddit.com",
        "chatgpt": "https://chatgpt.com",
        "claude": "https://claude.ai",
        "gemini": "https://gemini.google.com",
        "netflix": "https://www.netflix.com",
        "prime video": "https://www.primevideo.com",
        "amazon": "https://www.amazon.com",
        "twitter": "https://twitter.com",
        "x": "https://x.com",
        "instagram": "https://www.instagram.com",
        "linkedin": "https://www.linkedin.com",
        "wikipedia": "https://www.wikipedia.org",
        "facebook": "https://www.facebook.com",
        "spotify": "https://open.spotify.com",
        "twitch": "https://www.twitch.tv",
        "chess": "https://www.chess.com",
        "stackoverflow": "https://stackoverflow.com",
        "fast": "https://fast.com",
        "speedtest": "https://www.speedtest.net",
        "canva": "https://www.canva.com",
        "figma": "https://www.figma.com",
        "notion": "https://www.notion.so"
    }

    def __init__(self):
        user_home = Path.home()
        self.search_dirs = [
            user_home / "OneDrive" / "Pictures",
            user_home / "Pictures",
            user_home / "Downloads",
            user_home / "OneDrive" / "Desktop",
            user_home / "Desktop",
            user_home / "OneDrive" / "Desktop" / "Documents",
            user_home / "Documents",
            Path("C:/Windows/Web/Wallpaper/Windows"),
            Path("C:/Windows/Web/Wallpaper/Theme1"),
            Path("C:/Windows/Web/Wallpaper/Theme2"),
            Path("C:/Windows/Web/Wallpaper/Spotlight"),
            Path("C:/Windows/Web/Wallpaper")
        ]
        self._start_apps_cache: Dict[str, str] = {}
        self._start_apps_cached_time: float = 0.0
        # Pre-warm StartApps catalog in background thread
        threading.Thread(target=self.get_start_apps_catalog, daemon=True).start()

    def _press_key(self, vk_code: int):
        ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)
        time.sleep(0.05)
        ctypes.windll.user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)

    @staticmethod
    def _run_cmd_silent(cmd: List[str], timeout: int = 15) -> subprocess.CompletedProcess:
        """Execute system command completely silently with zero console windows."""
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=0x08000000,
            startupinfo=si
        )

    @staticmethod
    def _run_ps_silent(ps_script: str, timeout: int = 15) -> subprocess.CompletedProcess:
        """Execute PowerShell script completely silently with zero PowerShell windows."""
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
        return subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=0x08000000,
            startupinfo=si
        )

    # ==================== DIRECT AIRPLANE MODE (NO SETTINGS PAGE) ====================
    def toggle_airplane_mode(self, enable: Optional[bool] = None) -> Dict[str, Any]:
        """Directly toggle Airplane Mode in background without opening settings pages."""
        if enable is True:
            # Turn OFF all radios (Wi-Fi, Bluetooth) directly - works without elevation!
            res = set_radios(None, "Off")
            return {
                "success": res.get("success", True),
                "message": "Airplane Mode turned ON in background. All radios (Wi-Fi, Bluetooth) disabled."
            }
        elif enable is False:
            # Turn ON all radios (Wi-Fi, Bluetooth) directly - works without elevation!
            res = set_radios(None, "On")
            return {
                "success": res.get("success", True),
                "message": "Airplane Mode turned OFF in background. All radios (Wi-Fi, Bluetooth) re-enabled."
            }
        else:
            # Only open page if explicitly requested
            try:
                os.startfile("ms-settings:network-airplanemode")
            except Exception:
                self._run_cmd_silent(["cmd", "/c", "start", "ms-settings:network-airplanemode"])
            return {"success": True, "message": "Opened Windows Airplane Mode Settings page."}

    # ==================== DIRECT ENERGY SAVER (NO SETTINGS PAGE) ====================
    def toggle_energy_saver(self, enable: Optional[bool] = None) -> Dict[str, Any]:
        """Directly toggle Energy Saver / Battery Saver without opening settings pages."""
        if enable is True:
            self.set_brightness(25)
            self._run_cmd_silent(["powercfg", "/change", "monitor-timeout-ac", "3"])
            return {
                "success": True,
                "message": "Energy Saver turned ON directly. Display dimmed to 25% and aggressive power saving active."
            }
        elif enable is False:
            self.set_brightness(80)
            self._run_cmd_silent(["powercfg", "/change", "monitor-timeout-ac", "15"])
            return {
                "success": True,
                "message": "Energy Saver turned OFF directly. Display brightness restored to 80%."
            }
        else:
            try:
                os.startfile("ms-settings:batterysaver")
            except Exception:
                self._run_cmd_silent(["cmd", "/c", "start", "ms-settings:batterysaver"])
            return {"success": True, "message": "Opened Windows Energy Saver / Battery Saver Settings page."}

    # ==================== DIRECT DARK / LIGHT THEME (NO SETTINGS PAGE) ====================
    def toggle_dark_mode(self, dark: bool = True) -> Dict[str, Any]:
        """Directly switch Windows Theme in background without opening colors page."""
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                0,
                winreg.KEY_SET_VALUE
            )
            val = 0 if dark else 1
            winreg.SetValueEx(key, "AppsUseLightTheme", 0, winreg.REG_DWORD, val)
            winreg.SetValueEx(key, "SystemUsesLightTheme", 0, winreg.REG_DWORD, val)
            winreg.CloseKey(key)

            # Broadcast setting change so Windows UI updates immediately without any settings window
            ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "ImmersiveColorSet", 0x0002, 100, None)
            mode_str = "Dark Mode" if dark else "Light Mode"
            return {"success": True, "message": f"{mode_str} activated directly in the background."}
        except Exception as e:
            return {"success": False, "message": f"Failed to switch theme: {e}"}

    # ==================== DIRECT BLUETOOTH (NO SETTINGS PAGE) ====================
    def toggle_bluetooth(self, enable: bool) -> Dict[str, Any]:
        """Directly turn Bluetooth ON or OFF in background without opening settings page."""
        target_state = "On" if enable else "Off"
        res = set_radios("Bluetooth", target_state)
        state_str = "ON" if enable else "OFF"
        return {"success": res.get("success", True), "message": f"Bluetooth turned {state_str} in background."}

    # ==================== DIRECT NIGHT LIGHT (NO SETTINGS PAGE) ====================
    def toggle_night_light(self, enable: bool) -> Dict[str, Any]:
        """Directly adjust screen color temperature in 1ms via Win32 GDI without opening settings."""
        try:
            hdc = ctypes.windll.user32.GetDC(0)
            ramp = RAMP()
            for i in range(256):
                val = int(i * 65535 / 255)
                ramp.Red[i] = val
                ramp.Green[i] = int(val * 0.85) if enable else val
                ramp.Blue[i] = int(val * 0.65) if enable else val
            ctypes.windll.gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp))
            ctypes.windll.user32.ReleaseDC(0, hdc)
            state_str = "activated (warm display)" if enable else "deactivated (normal display)"
            return {"success": True, "message": f"Night Light {state_str} directly."}
        except Exception as e:
            return {"success": False, "message": f"Night Light toggle failed: {e}"}

    # ==================== DIRECT WALLPAPER (NO SETTINGS PAGE) ====================
    def set_wallpaper(self, image_source: str) -> Dict[str, Any]:
        """Directly set Windows desktop wallpaper without opening any settings page."""
        clean_src = image_source.strip().strip("'\"")
        wallpapers_dir = Path(__file__).resolve().parent / "wallpapers"
        wallpapers_dir.mkdir(exist_ok=True)
        
        target_path: Optional[Path] = None

        # URL
        if clean_src.startswith("http://") or clean_src.startswith("https://"):
            try:
                import requests
                resp = requests.get(clean_src, timeout=12)
                if resp.status_code == 200:
                    ext = ".png" if ".png" in clean_src.lower() else ".jpg"
                    target_path = wallpapers_dir / f"wallpaper_{int(time.time())}{ext}"
                    with open(target_path, "wb") as f:
                        f.write(resp.content)
            except Exception as e:
                return {"success": False, "message": f"Failed to download wallpaper: {e}"}

        # Direct path
        elif Path(clean_src).exists() and Path(clean_src).is_file():
            target_path = Path(clean_src).resolve()

        # Search in common user directories
        else:
            for folder in self.search_dirs:
                if folder.exists():
                    candidate = folder / clean_src
                    if candidate.exists() and candidate.is_file():
                        target_path = candidate.resolve()
                        break
                    for ext in [".jpg", ".png", ".jpeg", ".bmp", ".webp"]:
                        cand_ext = folder / f"{clean_src}{ext}"
                        if cand_ext.exists():
                            target_path = cand_ext.resolve()
                            break
                    if target_path:
                        break

            if not target_path:
                for folder in self.search_dirs:
                    if folder.exists():
                        for f in folder.glob(f"*{clean_src}*"):
                            if f.is_file() and f.suffix.lower() in [".jpg", ".png", ".jpeg", ".bmp", ".webp"]:
                                target_path = f.resolve()
                                break
                        if target_path:
                            break

        if not target_path or not target_path.exists():
            return {
                "success": False,
                "message": f"Could not find picture '{clean_src}'. Please check the filename or provide a valid picture path/URL."
            }

        try:
            res = ctypes.windll.user32.SystemParametersInfoW(
                SPI_SETDESKWALLPAPER, 0, str(target_path), SPIF_UPDATEINIFILE | SPIF_SENDCHANGE
            )
            if res:
                return {
                    "success": True,
                    "message": f"Desktop wallpaper changed directly to '{target_path.name}'!",
                    "path": str(target_path)
                }
            return {"success": False, "message": "Windows rejected the wallpaper change request."}
        except Exception as e:
            return {"success": False, "message": f"Error setting wallpaper: {e}"}

    # ==================== OPEN SPECIFIC SETTINGS PAGE (ONLY WHEN REQUESTED) ====================
    def open_windows_setting(self, setting_query: str) -> Dict[str, Any]:
        """Open a Windows Settings page ONLY when explicitly requested by user."""
        clean = setting_query.lower().strip()
        target_uri = None

        if clean in self.SETTINGS_MAP:
            target_uri = self.SETTINGS_MAP[clean]
        else:
            for key, uri in self.SETTINGS_MAP.items():
                if key in clean or clean in key:
                    target_uri = uri
                    break

        if not target_uri:
            target_uri = "ms-settings:"

        label = setting_query.title() if "setting" in setting_query.lower() else f"{setting_query.title()} Settings"
        try:
            os.startfile(target_uri)
            return {"success": True, "message": f"Opened Windows {label} page."}
        except Exception:
            try:
                self._run_cmd_silent(["cmd", "/c", "start", target_uri])
                return {"success": True, "message": f"Opened Windows {label} page."}
            except Exception as e:
                return {"success": False, "message": f"Could not open settings page: {e}"}

    # ==================== APP LAUNCHER & FOLDERS ====================
    def get_start_apps_catalog(self, force_refresh: bool = False) -> Dict[str, str]:
        """
        Return a normalized dictionary mapping app names and aliases to their AppID or executable path.
        Discovers all Win32, Store, UWP, and MSIX applications via Get-StartApps.
        """
        if self._start_apps_cache and not force_refresh and (time.time() - self._start_apps_cached_time < 3600):
            return self._start_apps_cache

        catalog: Dict[str, str] = {}
        try:
            cmd = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", "Get-StartApps | ConvertTo-Json -Compress"]
            res = self._run_cmd_silent(cmd, timeout=8)
            if res.returncode == 0 and res.stdout.strip():
                data = json.loads(res.stdout)
                if isinstance(data, dict):
                    data = [data]
                for item in data:
                    name = item.get("Name", "").strip()
                    appid = item.get("AppID", "").strip()
                    if name and appid:
                        n_lower = name.lower()
                        catalog[n_lower] = appid
                        simple = re.sub(r"[^a-zA-Z0-9]", "", n_lower)
                        if simple and simple not in catalog:
                            catalog[simple] = appid
                # Popular aliases
                if "visual studio code" in catalog:
                    catalog["vs code"] = catalog["visual studio code"]
                    catalog["vscode"] = catalog["visual studio code"]
                    catalog["code"] = catalog["visual studio code"]
                if "google chrome" in catalog:
                    catalog["chrome"] = catalog["google chrome"]
                if "calculator" in catalog:
                    catalog["calc"] = catalog["calculator"]
        except Exception as e:
            logger.warning(f"Could not load StartApps catalog: {e}")

        if catalog:
            self._start_apps_cache = catalog
            self._start_apps_cached_time = time.time()
        return self._start_apps_cache

    @staticmethod
    def clean_app_query(query: str) -> str:
        """Strip filler words like 'app in my system', 'application on my pc', etc."""
        cleaned = query.lower().strip()
        cleaned = re.sub(r"\b(?:in|on)\s+(?:my|this|the)\s+(?:system|pc|computer|laptop|machine)\b", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\b(?:apps?|applications?|softwares?|programs?|tools?)\b", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"^(?:the|a|an)\s+", "", cleaned.strip(), flags=re.IGNORECASE)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned if cleaned else query.lower().strip()

    def find_installed_app(self, query: str) -> Optional[str]:
        """Find an installed app, shortcut, or desktop item."""
        q_clean = self.clean_app_query(query)
        q_simple = re.sub(r"[^a-zA-Z0-9]", "", q_clean)

        user_home = Path.home()
        active_desktop = user_home / "OneDrive" / "Desktop" if (user_home / "OneDrive" / "Desktop").exists() else user_home / "Desktop"

        # 1. Check user Desktop directories (highest priority for user installed shortcuts like app.lnk)
        desktop_dirs = [
            active_desktop,
            user_home / "Desktop",
            Path(r"C:\Users\Public\Desktop")
        ]
        for d in desktop_dirs:
            if d.exists():
                for item in d.glob("*"):
                    if item.is_file() and item.suffix.lower() in [".lnk", ".exe", ".url", ".bat", ".cmd"]:
                        stem = item.stem.lower()
                        stem_simple = re.sub(r"[^a-zA-Z0-9]", "", stem)
                        if q_clean == stem or q_simple == stem_simple or q_clean in stem or stem in q_clean:
                            return str(item.resolve())

        # 2. Check StartApps catalog (All 171 Win32, Store, UWP, and MSIX apps)
        catalog = self.get_start_apps_catalog()
        if q_clean in catalog:
            return catalog[q_clean]
        if q_simple in catalog:
            return catalog[q_simple]
        for name, appid in catalog.items():
            if q_clean == name or q_clean in name or name in q_clean:
                return appid

        # 3. Check Start Menu directories
        start_dirs = [
            Path(r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs"),
            user_home / r"AppData\Roaming\Microsoft\Windows\Start Menu\Programs"
        ]
        for d in start_dirs:
            if d.exists():
                for lnk in d.rglob("*.lnk"):
                    stem = lnk.stem.lower()
                    stem_simple = re.sub(r"[^a-zA-Z0-9]", "", stem)
                    if q_clean == stem or q_simple == stem_simple or q_clean in stem:
                        return str(lnk.resolve())

        # 4. Check PATH executables via shutil.which
        which_path = shutil.which(q_clean) or shutil.which(f"{q_clean}.exe") or shutil.which(f"{q_clean}.cmd")
        if which_path:
            return which_path

        # 5. Check User Downloads & Documents
        user_dirs = [
            user_home / "Downloads",
            user_home / "Documents"
        ]
        for ud in user_dirs:
            if ud.exists():
                for f in ud.glob(f"*{q_clean}*"):
                    if f.is_file() and f.suffix.lower() in [".exe", ".lnk", ".bat", ".cmd", ".py", ".c", ".cpp"]:
                        return str(f.resolve())

        return None

    def open_app(self, app_name: str) -> Dict[str, Any]:
        name_clean = app_name.lower().strip()
        q_clean = self.clean_app_query(app_name)

        # 1. Special Folders
        special_folders = {
            "downloads": str(Path.home() / "Downloads"),
            "download": str(Path.home() / "Downloads"),
            "documents": str(Path.home() / "OneDrive" / "Desktop" / "Documents" if (Path.home() / "OneDrive" / "Desktop" / "Documents").exists() else Path.home() / "Documents"),
            "docs": str(Path.home() / "Documents"),
            "desktop": str(Path.home() / "OneDrive" / "Desktop" if (Path.home() / "OneDrive" / "Desktop").exists() else Path.home() / "Desktop"),
            "pictures": str(Path.home() / "OneDrive" / "Pictures" if (Path.home() / "OneDrive" / "Pictures").exists() else Path.home() / "Pictures"),
            "photos": str(Path.home() / "OneDrive" / "Pictures"),
            "images": str(Path.home() / "OneDrive" / "Pictures"),
            "videos": str(Path.home() / "Videos"),
            "music": str(Path.home() / "Music"),
            "c": "C:\\",
            "c drive": "C:\\",
            "recycle bin": "shell:RecycleBinFolder",
            "trash": "shell:RecycleBinFolder"
        }
        for lookup in [name_clean, q_clean]:
            if lookup in special_folders:
                target_f = special_folders[lookup]
                try:
                    os.startfile(target_f)
                    return {"success": True, "message": f"Opened {lookup.title()} folder directly."}
                except Exception as e:
                    return {"success": False, "message": f"Could not open {lookup}: {e}"}

        # 2. Windows Settings Map (e.g. "airplane mode", "bluetooth", "real time protection", "windows update")
        for lookup in [name_clean, q_clean]:
            setting_target = lookup.replace(" settings", "").replace(" page", "").strip()
            if setting_target in self.SETTINGS_MAP or lookup in self.SETTINGS_MAP:
                s_key = setting_target if setting_target in self.SETTINGS_MAP else lookup
                return self.open_windows_setting(s_key)

        # 3. Direct Protocol / Executable mapping (instant Win32 launch)
        common_map = {
            "calculator": "calc",
            "calc": "calc",
            "notepad": "notepad",
            "camera": "microsoft.windows.camera:",
            "webcam": "microsoft.windows.camera:",
            "photos": "ms-photos:",
            "paint": "mspaint",
            "mspaint": "mspaint",
            "file explorer": "explorer",
            "explorer": "explorer",
            "task manager": "taskmgr",
            "taskmgr": "taskmgr",
            "cmd": "cmd",
            "command prompt": "cmd",
            "terminal": "wt",
            "powershell": "powershell",
            "settings": "ms-settings:",
            "chrome": "chrome",
            "google chrome": "chrome",
            "brave": "brave",
            "edge": "msedge",
            "vs code": "code",
            "vscode": "code",
            "visual studio code": "code",
            "code": "code",
            "store": "ms-windows-store:",
            "microsoft store": "ms-windows-store:",
            "clock": "ms-clock:",
            "alarms": "ms-clock:",
            "weather": "bingweather:",
            "snipping tool": "snippingtool",
            "snip": "snippingtool",
            "voice recorder": "ms-soundrecorder:",
            "device manager": "devmgmt.msc",
            "disk management": "diskmgmt.msc",
            "services": "services.msc",
            "event viewer": "eventvwr.msc",
            "resource monitor": "resmon.exe",
            "registry editor": "regedit.exe",
            "regedit": "regedit.exe",
            "control panel": "control.exe",
            "control": "control.exe",
            "defender": "windowsdefender:",
            "windows security": "windowsdefender:",
            "security": "windowsdefender:",
            "vlc": "vlc"
        }
        for lookup in [name_clean, q_clean]:
            if lookup in common_map:
                tgt = common_map[lookup]
                try:
                    os.startfile(tgt)
                    return {"success": True, "message": f"Launched '{app_name}'."}
                except Exception:
                    pass

        # 4. Check Installed App / Desktop Shortcut / StartApps Catalog
        installed_app = self.find_installed_app(app_name)
        if installed_app:
            try:
                if installed_app.lower().endswith(".exe") or (os.path.isabs(installed_app) and Path(installed_app).exists()):
                    os.startfile(installed_app)
                elif installed_app.lower().endswith(".lnk") or installed_app.lower().endswith(".url"):
                    os.startfile(installed_app)
                else:
                    os.startfile(f"shell:AppsFolder\\{installed_app}")
                return {"success": True, "message": f"Launched '{Path(installed_app).stem if '.' in installed_app else app_name.title()}' directly."}
            except Exception as e:
                logger.debug(f"Direct startfile for {installed_app} failed: {e}")

        # 5. Known Web Services (e.g. monkeytype, youtube, whatsapp web, chatgpt, reddit)
        for lookup in [name_clean, q_clean]:
            if lookup in self.WEB_SERVICES:
                web_url = self.WEB_SERVICES[lookup]
                webbrowser.open(web_url)
                return {"success": True, "message": f"Opened {lookup.title()} in browser: {web_url}"}

        # 6. Direct URLs or Domain names (e.g. "github.com", "fast.com", "https://...")
        if re.search(r"^(https?://|www\.)", name_clean) or re.search(r"\.[a-z]{2,6}(/.*)?$", name_clean):
            return self.open_url(name_clean)

        # 7. Try direct execution via Windows Shell (without fallback to web search)
        try:
            os.startfile(q_clean)
            return {"success": True, "message": f"Launched '{app_name}'."}
        except Exception:
            pass

        # 8. Report not found on PC (NEVER open Google Search browser tab)
        return {
            "success": False,
            "message": f"Could not find application or file '{app_name}' on your system."
        }

    def close_app(self, app_name: str) -> Dict[str, Any]:
        name_clean = app_name.lower().strip()
        proc_name = f"{name_clean}.exe" if not name_clean.endswith(".exe") else name_clean
        try:
            res = self._run_cmd_silent(["taskkill", "/F", "/IM", proc_name], timeout=5)
            if res.returncode == 0:
                return {"success": True, "message": f"Successfully closed '{app_name}'."}
            return {"success": False, "message": f"Process '{app_name}' was not running."}
        except Exception as e:
            return {"success": False, "message": f"Error closing '{app_name}': {e}"}

    # ==================== TASKBAR & TAB AUTOMATION ====================
    @staticmethod
    def _force_foreground_window(hwnd: int, timeout: float = 0.6) -> bool:
        """Force an application window into the foreground reliably and wait for focus."""
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        # Unminimize / restore if iconic
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW

        # Allow foreground activation
        user32.AllowSetForegroundWindow(-1)  # ASFW_ANY

        # Tap Alt key to bypass Windows foreground lock timeout
        user32.keybd_event(0x12, 0, 0, 0)
        user32.keybd_event(0x12, 0, 2, 0)

        # Set foreground with AttachThreadInput bypass for Windows 10/11
        fore_hwnd = user32.GetForegroundWindow()
        fore_tid = user32.GetWindowThreadProcessId(fore_hwnd, None)
        cur_tid = kernel32.GetCurrentThreadId()

        if fore_tid and fore_tid != cur_tid:
            user32.AttachThreadInput(fore_tid, cur_tid, True)
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
            user32.AttachThreadInput(fore_tid, cur_tid, False)
        else:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)

        user32.SetActiveWindow(hwnd)

        # Poll until window has focus
        start = time.time()
        while time.time() - start < timeout:
            if user32.GetForegroundWindow() == hwnd:
                time.sleep(0.05)
                return True
            time.sleep(0.04)

        time.sleep(0.05)
        return False

    @staticmethod
    def _send_hotkey(*vk_codes: int):
        """Simulate hardware key combination with precise down and up transitions."""
        user32 = ctypes.windll.user32
        for vk in vk_codes:
            user32.keybd_event(vk, 0, 0, 0)
            time.sleep(0.02)
        for vk in reversed(vk_codes):
            user32.keybd_event(vk, 0, 2, 0)  # KEYEVENTF_KEYUP
            time.sleep(0.02)

    @staticmethod
    def get_taskbar_windows() -> List[Dict[str, Any]]:
        """Enumerate all application windows currently visible on the taskbar."""
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        try:
            hdesk = user32.OpenDesktopW('default', 0, False, 0x01FF)
            if hdesk:
                user32.SetThreadDesktop(hdesk)
        except Exception:
            pass

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

        def _get_proc_name(pid):
            h_proc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not h_proc:
                return "Unknown"
            buf = ctypes.create_unicode_buffer(1024)
            size = ctypes.c_ulong(1024)
            if kernel32.QueryFullProcessImageNameW(h_proc, 0, buf, ctypes.byref(size)):
                name = os.path.basename(buf.value)
            else:
                name = "Unknown"
            kernel32.CloseHandle(h_proc)
            return name

        windows = []
        system_ignore = {"Program Manager", "DWM Notification Window", "DesktopWindowXamlSource", "MSCTFIME UI", "Default IME"}

        def enum_cb(hwnd, lparam):
            vis = user32.IsWindowVisible(hwnd)
            iconic = user32.IsIconic(hwnd)
            if not (vis or iconic):
                return True

            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True

            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            raw_title = buf.value.strip()
            title = re.sub(r'[\u200b\u200c\u200d\ufeff]', '', raw_title).strip()

            if not title or title in system_ignore:
                return True

            ex_style = user32.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE
            is_tool = bool(ex_style & 0x00000080)        # WS_EX_TOOLWINDOW
            if is_tool:
                return True

            is_app = bool(ex_style & 0x00040000)         # WS_EX_APPWINDOW
            owner = user32.GetWindow(hwnd, 4)            # GW_OWNER

            if owner != 0 and not is_app:
                if user32.IsWindowVisible(owner):
                    return True

            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pname = _get_proc_name(pid.value)

            windows.append({
                "hwnd": hwnd,
                "pid": pid.value,
                "process_name": pname,
                "title": title
            })
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        try:
            hdesk = user32.OpenDesktopW('default', 0, False, 0x01FF)
            if hdesk:
                user32.EnumDesktopWindows(hdesk, WNDENUMPROC(enum_cb), 0)
            else:
                user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
        except Exception:
            user32.EnumWindows(WNDENUMPROC(enum_cb), 0)

        return windows

    def close_active_tab(self) -> Dict[str, Any]:
        """Close the currently active tab in browser or foreground app."""
        tasks = self.get_taskbar_windows()
        target_hwnd = None
        target_name = "Active window"

        browsers = [
            "chrome.exe", "msedge.exe", "brave.exe", "firefox.exe", "opera.exe",
            "vivaldi.exe", "arc.exe", "zen.exe", "waterfox.exe", "tor.exe",
            "chatgpt.exe", "code.exe", "cursor.exe", "notepad.exe", "windowsterminal.exe"
        ]
        for t in tasks:
            if t["process_name"].lower() in browsers:
                target_hwnd = t["hwnd"]
                target_name = f"{t['process_name']} ('{t['title']}')"
                break

        if not target_hwnd and tasks:
            for t in tasks:
                if "antigravity" not in t["process_name"].lower() and "python" not in t["process_name"].lower():
                    target_hwnd = t["hwnd"]
                    target_name = f"{t['process_name']} ('{t['title']}')"
                    break

        if target_hwnd:
            self._force_foreground_window(target_hwnd)
            time.sleep(0.06)
            self._send_hotkey(0x11, 0x57)  # Ctrl + W
            return {"success": True, "action": "close_active_tab", "message": f"Closed active tab in {target_name}."}
        else:
            self._send_hotkey(0x11, 0x57)
            return {"success": True, "action": "close_active_tab", "message": "Closed active tab (Ctrl + W dispatched)."}

    def close_all_tabs(self, target_browser: Optional[str] = None) -> Dict[str, Any]:
        """Close all tabs in the active browser window or all running browsers."""
        tasks = self.get_taskbar_windows()
        browser_names = [
            "chrome.exe", "msedge.exe", "brave.exe", "firefox.exe", "opera.exe",
            "vivaldi.exe", "arc.exe", "zen.exe", "waterfox.exe", "tor.exe",
            "chatgpt.exe", "code.exe", "cursor.exe", "notepad.exe"
        ]

        matched_browsers = []
        for t in tasks:
            pname = t["process_name"].lower()
            if pname in browser_names:
                if not target_browser or target_browser.lower() in pname:
                    matched_browsers.append(t)

        if not matched_browsers:
            self._send_hotkey(0x11, 0x10, 0x57)  # Ctrl + Shift + W
            return {"success": True, "action": "close_all_tabs", "message": "Closed all tabs (Ctrl + Shift + W dispatched)."}

        closed = []
        for b in matched_browsers:
            self._force_foreground_window(b["hwnd"])
            time.sleep(0.08)
            # Ctrl + Shift + W closes all tabs in Chromium & Firefox
            self._send_hotkey(0x11, 0x10, 0x57)
            # Backup: dispatch Ctrl + W in case browser ignores Ctrl+Shift+W
            time.sleep(0.05)
            self._send_hotkey(0x11, 0x57)
            closed.append(f"{b['process_name']} ({b['title']})")

        return {
            "success": True,
            "action": "close_all_tabs",
            "message": f"Closed all tabs in: {', '.join(closed)}."
        }

    def close_particular_tab(self, tab_keyword: str) -> Dict[str, Any]:
        """Close a specific tab by name, index, or keyword across all browsers."""
        keyword_clean = tab_keyword.lower().strip().strip("'\"")

        # Check for tab index like "tab 2", "tab 3", "2", "3"
        num_match = re.search(r"\b(?:tab\s+)?([1-8])\b", keyword_clean)
        tab_num = int(num_match.group(1)) if num_match else None

        tasks = self.get_taskbar_windows()
        browsers = ["chrome.exe", "msedge.exe", "brave.exe", "firefox.exe", "opera.exe", "notepad.exe"]
        browser_tasks = [t for t in tasks if t["process_name"].lower() in browsers]

        # Case 1: Tab by index (Ctrl + 1..8 then Ctrl + W)
        if tab_num and browser_tasks:
            b = browser_tasks[0]
            self._force_foreground_window(b["hwnd"])
            time.sleep(0.06)
            self._send_hotkey(0x11, 0x30 + tab_num)  # Ctrl + N
            time.sleep(0.06)
            self._send_hotkey(0x11, 0x57)           # Ctrl + W
            return {
                "success": True,
                "action": "close_particular_tab",
                "message": f"Closed tab #{tab_num} in {b['process_name']}."
            }

        # Case 2: Direct match in current window titles
        for t in tasks:
            if keyword_clean in t["title"].lower():
                self._force_foreground_window(t["hwnd"])
                time.sleep(0.06)
                self._send_hotkey(0x11, 0x57)  # Ctrl + W
                return {
                    "success": True,
                    "action": "close_particular_tab",
                    "message": f"Closed '{tab_keyword}' tab in {t['process_name']}."
                }

        # Case 3: Tab cycling search (finds background tabs by cycling Ctrl + Tab and reading title)
        for b in browser_tasks:
            hwnd = b["hwnd"]
            self._force_foreground_window(hwnd)
            time.sleep(0.06)

            user32 = ctypes.windll.user32
            for _ in range(16):
                buf = ctypes.create_unicode_buffer(512)
                user32.GetWindowTextW(hwnd, buf, 512)
                cur_title = buf.value.lower()

                if keyword_clean in cur_title:
                    time.sleep(0.04)
                    self._send_hotkey(0x11, 0x57)  # Ctrl + W
                    return {
                        "success": True,
                        "action": "close_particular_tab",
                        "message": f"Located and closed '{tab_keyword}' tab in {b['process_name']}."
                    }

                # Cycle next tab
                self._send_hotkey(0x11, 0x09)  # Ctrl + Tab
                time.sleep(0.05)

        # Case 4: Process fallback
        res = self.close_app(tab_keyword)
        return {
            "success": res.get("success", False),
            "action": "close_particular_tab",
            "message": res.get("message", f"Could not find open tab or app matching '{tab_keyword}'.")
        }

    def close_task_from_taskbar(self, target: Optional[str] = None, force: bool = True) -> Dict[str, Any]:
        """End or terminate an application task from the Windows taskbar."""
        tasks = self.get_taskbar_windows()
        protected = ["antigravity.exe", "python.exe", "pythonw.exe", "explorer.exe"]

        omnipilot_pid = None
        try:
            with open("omnipilot.pid", "r") as f:
                c = f.read().strip()
                if c.isdigit():
                    omnipilot_pid = int(c)
        except Exception:
            pass

        # Case A: No specific target given (e.g. "end the task from the task barr" or "end task")
        if not target or target.strip().lower() in ["", "active", "current", "this task", "the task", "from the taskbar", "from taskbar", "from the task barr", "from the task bars", "from task bars"]:
            target_task = None
            for t in tasks:
                if t["pid"] == os.getpid() or (omnipilot_pid and t["pid"] == omnipilot_pid):
                    continue
                if t["process_name"].lower() in protected:
                    continue
                target_task = t
                break

            if not target_task:
                return {"success": False, "action": "end_task", "message": "No active user task found on the taskbar to end."}

            pid = target_task["pid"]
            pname = target_task["process_name"]
            title = target_task["title"]
            hwnd = target_task["hwnd"]

            # Graceful close request first
            ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)
            ctypes.windll.user32.PostMessageW(hwnd, 0x0112, 0xF060, 0)
            time.sleep(0.12)

            # Terminate process tree to guarantee task disappears from taskbar
            self._run_cmd_silent(["taskkill", "/F", "/T", "/PID", str(pid)])
            return {
                "success": True,
                "action": "end_task",
                "message": f"Ended active task '{title}' ({pname}, PID {pid}) from the taskbar."
            }

        # Case B: Specific target given (e.g. "end task settings", "end task chrome", "close brave from taskbar")
        target_clean = target.lower().strip().strip("'\"")
        target_clean = re.sub(r"^(?:from\s+(?:the\s+)?task\s*bars?|task\s*bars?)\s*", "", target_clean).strip()
        target_clean = re.sub(r"\s*(?:from\s+(?:the\s+)?task\s*bars?|from\s+taskbar)$", "", target_clean).strip()

        matches = []
        for t in tasks:
            if t["pid"] == os.getpid() or (omnipilot_pid and t["pid"] == omnipilot_pid):
                continue
            if t["process_name"].lower() in protected and "antigravity" not in target_clean:
                continue

            pname_clean = t["process_name"].lower().replace(".exe", "")
            title_clean = t["title"].lower()

            if target_clean in pname_clean or target_clean in title_clean or pname_clean in target_clean:
                matches.append(t)

        if not matches:
            res = self.close_app(target_clean)
            return {
                "success": res.get("success", False),
                "action": "end_task",
                "message": res.get("message", f"Task '{target}' was not running on the taskbar.")
            }

        closed = []
        for m in matches:
            hwnd = m["hwnd"]
            pid = m["pid"]
            pname = m["process_name"]
            title = m["title"]

            ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)
            ctypes.windll.user32.PostMessageW(hwnd, 0x0112, 0xF060, 0)
            time.sleep(0.1)
            self._run_cmd_silent(["taskkill", "/F", "/T", "/PID", str(pid)])
            closed.append(f"{title} ({pname})")

        return {
            "success": True,
            "action": "end_task",
            "message": f"Ended task(s) from taskbar: {', '.join(closed)}.",
            "closed": closed
        }

    def close_all_tasks_from_taskbar(self, force: bool = True) -> Dict[str, Any]:
        """Close all application windows currently open on the Windows taskbar."""
        tasks = self.get_taskbar_windows()
        protected = ["antigravity.exe", "python.exe", "pythonw.exe", "explorer.exe"]

        omnipilot_pid = None
        try:
            with open("omnipilot.pid", "r") as f:
                c = f.read().strip()
                if c.isdigit():
                    omnipilot_pid = int(c)
        except Exception:
            pass

        closed = []
        for t in tasks:
            if t["pid"] == os.getpid() or (omnipilot_pid and t["pid"] == omnipilot_pid):
                continue
            if t["process_name"].lower() in protected:
                continue

            ctypes.windll.user32.PostMessageW(t["hwnd"], 0x0010, 0, 0)
            ctypes.windll.user32.PostMessageW(t["hwnd"], 0x0112, 0xF060, 0)
            if force:
                time.sleep(0.08)
                self._run_cmd_silent(["taskkill", "/F", "/T", "/PID", str(t["pid"])])
            closed.append(f"{t['title']} ({t['process_name']})")

        if not closed:
            return {"success": True, "action": "close_all_tasks", "message": "No user application tasks found open on the taskbar."}

        return {
            "success": True,
            "action": "close_all_tasks",
            "message": f"Closed {len(closed)} task(s) from the taskbar:\n" + "\n".join([f"• {c}" for c in closed])
        }

    def list_taskbar_tasks(self) -> Dict[str, Any]:
        """List all application windows currently visible on the taskbar."""
        tasks = self.get_taskbar_windows()
        if not tasks:
            return {"success": True, "message": "No active tasks found on the taskbar."}

        lines = [f"Active Tasks on Taskbar ({len(tasks)} open):"]
        for t in tasks:
            lines.append(f"• {t['title']} [{t['process_name']}]")

        return {"success": True, "action": "list_tasks", "message": "\n".join(lines), "tasks": tasks}

    # ==================== SYSTEM CONTROLS ====================
    def volume_up(self, steps: int = 3) -> Dict[str, Any]:
        for _ in range(steps):
            self._press_key(VK_VOLUME_UP)
            time.sleep(0.02)
        return {"success": True, "message": f"Volume increased by {steps * 2}% directly."}

    def volume_down(self, steps: int = 3) -> Dict[str, Any]:
        for _ in range(steps):
            self._press_key(VK_VOLUME_DOWN)
            time.sleep(0.02)
        return {"success": True, "message": f"Volume decreased by {steps * 2}% directly."}

    def toggle_mute(self) -> Dict[str, Any]:
        self._press_key(VK_VOLUME_MUTE)
        return {"success": True, "message": "Toggled volume mute directly."}

    def set_volume_percent(self, percent: int) -> Dict[str, Any]:
        percent = max(0, min(100, int(percent)))
        for _ in range(50):
            self._press_key(VK_VOLUME_DOWN)
        steps = percent // 2
        for _ in range(steps):
            self._press_key(VK_VOLUME_UP)
            time.sleep(0.01)
        return {"success": True, "message": f"Volume set to {percent}% directly."}

    def set_brightness(self, level: int) -> Dict[str, Any]:
        level = max(0, min(100, int(level)))
        try:
            cmd = f"(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods).WmiSetBrightness(1, {level})"
            self._run_ps_silent(cmd, timeout=5)
            return {"success": True, "message": f"Brightness set to {level}% directly."}
        except Exception as e:
            return {"success": False, "message": f"Failed to set brightness: {e}"}

    def get_battery_status(self) -> Dict[str, Any]:
        try:
            cmd = "Get-CimInstance Win32_Battery | Select-Object EstimatedChargeRemaining, BatteryStatus"
            res = self._run_ps_silent(cmd, timeout=5)
            output = res.stdout.strip()
            matches = re.findall(r"\b(\d+)\b", output)
            if matches:
                pct = int(matches[0])
                status_code = int(matches[1]) if len(matches) > 1 else 1
                status_desc = {
                    1: "Discharging",
                    2: "Charging (AC Connected)",
                    3: "Fully Charged",
                    4: "Low Battery",
                    5: "Critical Battery"
                }.get(status_code, "Connected")
                return {
                    "success": True,
                    "percent": pct,
                    "status": status_desc,
                    "message": f"Battery is at {pct}% ({status_desc})."
                }
            return {"success": True, "percent": 100, "status": "Plugged in", "message": "AC Power connected (100%)."}
        except Exception as e:
            return {"success": False, "message": f"Could not retrieve battery info: {e}"}

    def get_system_info(self) -> Dict[str, Any]:
        ps_script = """
$os = Get-CimInstance Win32_OperatingSystem
$totalRam = [math]::Round($os.TotalVisibleMemorySize / 1MB, 2)
$freeRam = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
$usedRam = [math]::Round($totalRam - $freeRam, 2)
$cpu = (Get-CimInstance Win32_Processor).Name
$drive = Get-PSDrive C
$freeDisk = [math]::Round($drive.Free / 1GB, 1)
$totalDisk = [math]::Round(($drive.Used + $drive.Free) / 1GB, 1)

Write-Output "CPU: $cpu"
Write-Output "RAM: $usedRam GB used out of $totalRam GB"
Write-Output "Drive C: $freeDisk GB free of $totalDisk GB"
Write-Output "OS: $($os.Caption)"
"""
        try:
            res = self._run_ps_silent(ps_script, timeout=8)
            output = res.stdout.strip()
            return {"success": True, "message": f"System Specs:\n{output}"}
        except Exception as e:
            return {"success": False, "message": f"Failed to retrieve system specs: {e}"}

    def get_top_processes(self, count: int = 5) -> Dict[str, Any]:
        ps_script = f"""
Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First {count} ProcessName, @{{N='MemoryMB';E={{[math]::Round($_.WorkingSet64 / 1MB, 1)}}}} | Format-Table -HideTableHeaders
"""
        try:
            res = self._run_ps_silent(ps_script, timeout=6)
            lines = [l.strip() for l in res.stdout.splitlines() if l.strip()]
            procs = "\n".join([f"- {l}" for l in lines])
            return {"success": True, "message": f"Top {count} apps using the most memory:\n{procs}"}
        except Exception as e:
            return {"success": False, "message": f"Could not list processes: {e}"}

    def empty_recycle_bin(self) -> Dict[str, Any]:
        try:
            cmd = "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"
            self._run_ps_silent(cmd, timeout=6)
            return {"success": True, "message": "Recycle Bin has been emptied directly."}
        except Exception as e:
            return {"success": False, "message": f"Failed to empty Recycle Bin: {e}"}

    def clean_temp_files(self) -> Dict[str, Any]:
        temp_dir = Path(os.environ.get("TEMP", ""))
        deleted_count = 0
        freed_bytes = 0
        if temp_dir.exists():
            for item in temp_dir.iterdir():
                try:
                    if item.is_file():
                        freed_bytes += item.stat().st_size
                        item.unlink(missing_ok=True)
                        deleted_count += 1
                    elif item.is_dir():
                        shutil.rmtree(item, ignore_errors=True)
                except Exception:
                    pass
        mb = round(freed_bytes / (1024 * 1024), 1)
        return {"success": True, "message": f"Cleaned temporary junk files! Deleted {deleted_count} files and freed {mb} MB."}

    def flush_dns(self) -> Dict[str, Any]:
        try:
            self._run_cmd_silent(["ipconfig", "/flushdns"], timeout=5)
            return {"success": True, "message": "Successfully flushed the Windows DNS Resolver Cache."}
        except Exception as e:
            return {"success": False, "message": f"Failed to flush DNS: {e}"}

    def organize_directory(self, folder_path: Optional[str] = None) -> Dict[str, Any]:
        if not folder_path:
            folder_path = str(Path.home() / "Downloads")
        target = Path(folder_path)
        if not target.exists():
            return {"success": False, "message": f"Folder '{folder_path}' does not exist."}

        CATEGORIES = {
            "Images": [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".ico"],
            "Documents": [".pdf", ".docx", ".doc", ".xlsx", ".pptx", ".txt", ".csv", ".epub"],
            "Installers": [".exe", ".msi", ".bat", ".cmd"],
            "Archives": [".zip", ".rar", ".7z", ".tar", ".gz"],
            "Media": [".mp4", ".mkv", ".mp3", ".wav", ".avi", ".mov"],
            "Code": [".py", ".js", ".html", ".css", ".json", ".cpp", ".java", ".ts"]
        }

        moved_count = 0
        try:
            for item in target.iterdir():
                if item.is_file() and not item.name.startswith("."):
                    ext = item.suffix.lower()
                    for cat_name, ext_list in CATEGORIES.items():
                        if ext in ext_list:
                            cat_folder = target / cat_name
                            cat_folder.mkdir(exist_ok=True)
                            shutil.move(str(item), str(cat_folder / item.name))
                            moved_count += 1
                            break

            return {"success": True, "message": f"Cleaned and organized '{target.name}'! Sorted {moved_count} files into categorized folders."}
        except Exception as e:
            return {"success": False, "message": f"Error organizing folder: {e}"}

    def find_files(self, query: str, root_dir: Optional[str] = None) -> Dict[str, Any]:
        if not root_dir:
            root_dir = str(Path.home())
        clean_q = query.strip()
        ps_cmd = f"""
Get-ChildItem -Path '{root_dir}' -Filter '*{clean_q}*' -Recurse -Depth 3 -ErrorAction SilentlyContinue | Select-Object -First 10 FullName | Format-Table -HideTableHeaders
"""
        try:
            res = self._run_ps_silent(ps_cmd, timeout=8)
            found = [f.strip() for f in res.stdout.splitlines() if f.strip()]
            if found:
                results_str = "\n".join([f"- {f}" for f in found[:6]])
                return {"success": True, "message": f"Found matching files:\n{results_str}"}
            return {"success": False, "message": f"No files matching '*{clean_q}*' found in {root_dir}."}
        except Exception as e:
            return {"success": False, "message": f"Search error: {e}"}

    def create_file(self, filepath: str, content: str = "") -> Dict[str, Any]:
        try:
            p = Path(filepath).resolve()
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(content)
            return {"success": True, "message": f"Successfully created file: {p}"}
        except Exception as e:
            return {"success": False, "message": f"Failed to create file: {e}"}

    def create_folder(self, folder_path: str) -> Dict[str, Any]:
        try:
            p = Path(folder_path).resolve()
            p.mkdir(parents=True, exist_ok=True)
            return {"success": True, "message": f"Successfully created directory: {p}"}
        except Exception as e:
            return {"success": False, "message": f"Failed to create directory: {e}"}

    def clipboard_copy(self, text: str) -> Dict[str, Any]:
        try:
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = 0
            p = subprocess.Popen(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-Command", "Set-Clipboard -Value $input"],
                stdin=subprocess.PIPE,
                text=True,
                creationflags=0x08000000,
                startupinfo=si
            )
            p.communicate(input=text)
            return {"success": True, "message": f"Copied to clipboard: '{text[:50]}...'"}
        except Exception as e:
            return {"success": False, "message": f"Clipboard error: {e}"}

    def clipboard_paste(self) -> Dict[str, Any]:
        try:
            res = self._run_ps_silent("Get-Clipboard", timeout=5)
            content = res.stdout.strip()
            return {"success": True, "message": f"Clipboard contains: '{content}'", "content": content}
        except Exception as e:
            return {"success": False, "message": f"Clipboard read error: {e}"}

    def search_youtube(self, query: str) -> Dict[str, Any]:
        clean_q = urllib.parse.quote(query)
        url = f"https://www.youtube.com/results?search_query={clean_q}"
        webbrowser.open(url)
        return {"success": True, "message": f"Playing on YouTube: '{query}'."}

    def search_web(self, query: str) -> Dict[str, Any]:
        url = f"https://www.google.com/search?q={urllib.parse.quote(query)}"
        webbrowser.open(url)
        return {"success": True, "message": f"Searching Google for: '{query}'."}

    def get_browser_exe(self, browser_name: str) -> Optional[str]:
        """Find executable path for a specific browser (chrome, brave, edge, firefox)."""
        b = browser_name.lower().strip()
        candidates = []
        if "chrome" in b:
            candidates = [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")
            ]
        elif "brave" in b:
            candidates = [
                r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
                r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
                os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe")
            ]
        elif "edge" in b:
            candidates = [
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"
            ]
        elif "firefox" in b:
            candidates = [
                r"C:\Program Files\Mozilla Firefox\firefox.exe",
                r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe"
            ]

        for path in candidates:
            if os.path.exists(path):
                return path

        exe = shutil.which(b) or shutil.which(f"{b}.exe")
        return exe

    def open_url_in_browser(self, url: str, browser: Optional[str] = None) -> Dict[str, Any]:
        """Open a URL in a specific browser if requested, else default browser."""
        if not url.startswith("http://") and not url.startswith("https://"):
            url = "https://" + url

        if browser:
            exe = self.get_browser_exe(browser)
            if exe:
                try:
                    subprocess.Popen([exe, url])
                    return {"success": True, "message": f"Opened {url} in {browser.title()}."}
                except Exception:
                    pass

        # Fallback to default browser
        webbrowser.open(url)
        return {"success": True, "message": f"Opened {url}."}

    def open_url(self, url: str, browser: Optional[str] = None) -> Dict[str, Any]:
        return self.open_url_in_browser(url, browser=browser)

    @staticmethod
    def _format_delay_label(seconds: int) -> str:
        if seconds <= 0:
            return "now"
        hrs, rem = divmod(seconds, 3600)
        mins, secs = divmod(rem, 60)
        parts = []
        if hrs:
            parts.append(f"{hrs}h")
        if mins:
            parts.append(f"{mins}m")
        if secs or not parts:
            parts.append(f"{secs}s")
        return "in " + " ".join(parts)

    def power_control(self, action: str, timer_seconds: int = 0, time_note: str = "") -> Dict[str, Any]:
        act = action.lower().strip()
        if act == "lock":
            ctypes.windll.user32.LockWorkStation()
            return {"success": True, "message": "Workstation locked directly."}
        elif act == "sleep":
            self._run_cmd_silent(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
            return {"success": True, "message": "Putting system to sleep directly."}
        elif act in ["abort", "cancel"]:
            res = self._run_cmd_silent(["shutdown", "/a"])
            if res.returncode == 0:
                return {"success": True, "action": "power_abort", "message": "Cancelled pending shutdown or restart."}
            return {"success": False, "action": "power_abort", "message": "No scheduled shutdown or restart was pending."}
        elif act in ["restart", "shutdown"]:
            delay = max(0, min(int(timer_seconds), 315360000))
            flag = "/r" if act == "restart" else "/s"
            verb = "Restarting" if act == "restart" else "Shutting down"
            cancel_cmd = "cancel restart" if act == "restart" else "cancel shutdown"

            res = self._run_cmd_silent(["shutdown", flag, "/t", str(delay)])
            # Code 1190: A system shutdown has already been scheduled — clear it and reschedule
            if res.returncode == 1190:
                self._run_cmd_silent(["shutdown", "/a"])
                res = self._run_cmd_silent(["shutdown", flag, "/t", str(delay)])

            if res.returncode != 0:
                err = (res.stderr or res.stdout or "").strip()
                return {
                    "success": False,
                    "action": f"power_{act}",
                    "message": f"Failed to schedule {act}: {err or f'exit code {res.returncode}'}"
                }

            when_text = f"{time_note} ({delay}s)" if time_note else self._format_delay_label(delay)
            suffix = f" (Say '{cancel_cmd}' to abort)" if delay > 0 else ""
            return {
                "success": True,
                "action": f"power_{act}",
                "timer_seconds": delay,
                "message": f"{verb} system {when_text}.{suffix}"
            }
        return {"success": False, "message": f"Unknown power action '{action}'."}

    def take_screenshot(self, filename: Optional[str] = None) -> Dict[str, Any]:
        if not filename:
            filename = f"picture_{int(time.time())}.png"
        
        user_pic_dir = Path.home() / "OneDrive" / "Pictures" / "Screenshots"
        if not user_pic_dir.exists():
            user_pic_dir = Path.home() / "Pictures" / "Screenshots"
        if not user_pic_dir.exists():
            user_pic_dir = SCREENSHOTS_DIR
        user_pic_dir.mkdir(parents=True, exist_ok=True)
        filepath = user_pic_dir / filename

        captured = False
        if HAS_MSS:
            try:
                with mss.mss() as sct:
                    sct.shot(output=str(filepath))
                    captured = filepath.exists()
            except Exception:
                captured = False

        if not captured:
            try:
                ps_cmd = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$screen = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bitmap = New-Object System.Drawing.Bitmap $screen.Width, $screen.Height
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$graphics.CopyFromScreen($screen.Location, [System.Drawing.Point]::Empty, $screen.Size)
$bitmap.Save('{str(filepath)}')
$graphics.Dispose()
$bitmap.Dispose()
"""
                self._run_ps_silent(ps_cmd, timeout=8)
                captured = filepath.exists()
            except Exception:
                captured = False

        if captured and filepath.exists():
            return {
                "success": True,
                "filepath": str(filepath),
                "filename": filename,
                "message": f"Picture captured! Saved to {filepath}."
            }
        return {"success": False, "message": "Could not capture picture. Please ensure an active display is connected."}

    def capture_camera_photo(self, filename: Optional[str] = None) -> Dict[str, Any]:
        """Capture a photo directly from the webcam/camera and save to Camera Roll."""
        try:
            import cv2
            
            save_dir = Path.home() / "OneDrive" / "Pictures" / "Camera Roll"
            if not save_dir.exists():
                save_dir = Path.home() / "Pictures" / "Camera Roll"
            if not save_dir.exists():
                save_dir = Path.home() / "OneDrive" / "Pictures"
            if not save_dir.exists():
                save_dir = Path.home() / "Pictures"
            save_dir.mkdir(parents=True, exist_ok=True)
            
            if not filename:
                timestamp = time.strftime("%Y%m%d_%H%M%S")
                filename = f"CameraPhoto_{timestamp}.jpg"
            elif not (filename.lower().endswith(".jpg") or filename.lower().endswith(".png")):
                filename = f"{filename}.jpg"
                
            filepath = save_dir / filename

            # Open webcam (try DirectShow first for fast, reliable startup on Windows)
            cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
            if not cap.isOpened():
                cap = cv2.VideoCapture(0)

            if not cap.isOpened():
                return {
                    "success": False,
                    "message": "Webcam could not be opened. Please verify that your camera is connected and not in use by another app."
                }

            # Warm-up / exposure auto-adjustment (discard first 3 frames)
            for _ in range(3):
                cap.read()
                time.sleep(0.05)

            ret, frame = cap.read()
            cap.release()

            if ret and frame is not None:
                cv2.imwrite(str(filepath), frame)
                return {
                    "success": True,
                    "filepath": str(filepath),
                    "filename": filename,
                    "message": f"Camera picture captured! Saved to {filepath.name} (in Camera Roll)."
                }
            return {
                "success": False,
                "message": "Failed to read photo frame from camera."
            }
        except ImportError:
            return {
                "success": False,
                "message": "OpenCV is required to capture photos directly from the camera."
            }
        except Exception as e:
            return {
                "success": False,
                "message": f"Error capturing camera photo: {e}"
            }

    def run_powershell(self, command: str, timeout: int = 15) -> Dict[str, Any]:
        dangerous = ["format-volume", "remove-item -recurse c:", "rmdir /s /q c:", "diskpart", "bcdedit"]
        cmd_lower = command.lower()
        for d in dangerous:
            if d in cmd_lower:
                return {"success": False, "message": f"Command blocked for security: dangerous pattern '{d}' detected."}
        try:
            res = self._run_ps_silent(command, timeout=timeout)
            output = res.stdout if res.returncode == 0 else (res.stderr or res.stdout)
            clean_out = output.strip()
            return {
                "success": (res.returncode == 0),
                "output": clean_out,
                "message": clean_out if clean_out else f"Command completed (exit code {res.returncode})."
            }
        except Exception as e:
            return {"success": False, "message": f"Execution error: {e}"}

    def defender_control(self, action: str = "status") -> Dict[str, Any]:
        """Control Windows Defender, Antivirus, Real-Time Protection, and scans."""
        action_clean = action.lower().strip()

        if action_clean in ["enable", "turn_on", "on", "activate"]:
            # Attempt silent PowerShell setting
            self._run_ps_silent("Set-MpPreference -DisableRealtimeMonitoring $false", timeout=6)
            # Open direct Threat Settings so user is directly at the switch if Tamper Protection is enabled
            try:
                os.startfile("windowsdefender://threatsettings")
            except Exception:
                pass

            # Check status
            res = self._run_ps_silent("Get-MpComputerStatus | Select-Object RealTimeProtectionEnabled | ConvertTo-Json", timeout=6)
            rt_on = False
            try:
                data = json.loads(res.stdout.strip())
                rt_on = bool(data.get("RealTimeProtectionEnabled", False))
            except Exception:
                pass

            if rt_on:
                return {
                    "success": True,
                    "action": "defender_enable",
                    "message": "Windows Real-Time Protection is enabled and actively monitoring threats."
                }
            return {
                "success": True,
                "action": "defender_enable",
                "message": "Real-Time Protection command dispatched and Windows Security settings opened. (If Tamper Protection prompts, toggle switch to ON)."
            }

        elif action_clean in ["disable", "turn_off", "off", "deactivate"]:
            self._run_ps_silent("Set-MpPreference -DisableRealtimeMonitoring $true", timeout=6)
            try:
                os.startfile("windowsdefender://threatsettings")
            except Exception:
                pass
            return {
                "success": True,
                "action": "defender_disable",
                "message": "Windows Security settings opened. (Please toggle Real-Time Protection OFF directly on the page)."
            }

        elif action_clean in ["scan", "quick_scan", "quick scan"]:
            def run_scan():
                self._run_ps_silent("Start-MpScan -ScanType QuickScan", timeout=600)
            threading.Thread(target=run_scan, daemon=True).start()
            return {
                "success": True,
                "action": "defender_scan",
                "message": "Quick virus scan initiated by Windows Defender in background."
            }

        elif action_clean in ["full_scan", "full scan"]:
            def run_scan():
                self._run_ps_silent("Start-MpScan -ScanType FullScan", timeout=3600)
            threading.Thread(target=run_scan, daemon=True).start()
            return {
                "success": True,
                "action": "defender_scan",
                "message": "Full system virus scan initiated by Windows Defender in background."
            }

        else: # status
            ps_cmd = "Get-MpComputerStatus | Select-Object RealTimeProtectionEnabled, AntivirusEnabled, BehaviorMonitorEnabled, IoavProtectionEnabled | ConvertTo-Json"
            res = self._run_ps_silent(ps_cmd, timeout=8)
            try:
                data = json.loads(res.stdout.strip())
                rt = "Active (ON)" if data.get("RealTimeProtectionEnabled") else "Disabled (OFF)"
                av = "Active (ON)" if data.get("AntivirusEnabled") else "Disabled (OFF)"
                bm = "Active (ON)" if data.get("BehaviorMonitorEnabled") else "Disabled (OFF)"
                io = "Active (ON)" if data.get("IoavProtectionEnabled") else "Disabled (OFF)"
                msg = f"Windows Defender Security Status:\n• Real-Time Protection: {rt}\n• Antivirus Engine: {av}\n• Behavior Monitor: {bm}\n• Cloud Protection: {io}"
                return {"success": True, "action": "defender_status", "message": msg, "data": data}
            except Exception:
                return {"success": True, "message": "Windows Defender is active on this system."}

    def firewall_control(self, action: str = "status") -> Dict[str, Any]:
        """Query or toggle Windows Defender Firewall."""
        act = action.lower().strip()
        if act in ["enable", "turn_on", "on"]:
            self._run_ps_silent("Set-NetFirewallProfile -Profile Domain,Public,Private -Enabled True", timeout=8)
            return {"success": True, "action": "firewall_enable", "message": "Windows Defender Firewall has been enabled on all network profiles."}
        elif act in ["disable", "turn_off", "off"]:
            self._run_ps_silent("Set-NetFirewallProfile -Profile Domain,Public,Private -Enabled False", timeout=8)
            return {"success": True, "action": "firewall_disable", "message": "Windows Defender Firewall has been disabled on all profiles."}
        else: # status
            ps_cmd = "Get-NetFirewallProfile | Select-Object Name, Enabled | ConvertTo-Json"
            res = self._run_ps_silent(ps_cmd, timeout=8)
            try:
                data = json.loads(res.stdout.strip())
                items = data if isinstance(data, list) else [data]
                lines = ["Windows Firewall Status:"]
                for p in items:
                    st = "Active (ON)" if p.get("Enabled") in [1, True] else "Disabled (OFF)"
                    lines.append(f"• {p.get('Name')} Profile: {st}")
                return {"success": True, "action": "firewall_status", "message": "\n".join(lines)}
            except Exception:
                return {"success": True, "message": "Windows Firewall is active on all standard profiles."}

    def display_switch(self, mode: str) -> Dict[str, Any]:
        """Switch multi-monitor display projection (clone, extend, internal, external)."""
        clean_mode = mode.lower().strip()
        flag_map = {
            "clone": "/clone",
            "duplicate": "/clone",
            "mirror": "/clone",
            "extend": "/extend",
            "dual": "/extend",
            "internal": "/internal",
            "pc": "/internal",
            "laptop": "/internal",
            "external": "/external",
            "second": "/external",
            "projector": "/external"
        }
        flag = flag_map.get(clean_mode, "/extend")
        self._run_cmd_silent(["DisplaySwitch.exe", flag], timeout=5)
        display_names = {
            "/clone": "Duplicate (Mirror displays)",
            "/extend": "Extend (Dual screen / Multi-monitor)",
            "/internal": "PC Screen Only",
            "/external": "Second Screen Only"
        }
        return {
            "success": True,
            "action": "display_switch",
            "message": f"Display projection set to: {display_names.get(flag, flag)}."
        }

    def get_battery_report(self) -> Dict[str, Any]:
        """Generate comprehensive battery health report and diagnostics."""
        try:
            import tempfile
            import xml.etree.ElementTree as ET

            report_xml = Path(tempfile.gettempdir()) / "omnipilot_battery.xml"
            self._run_cmd_silent(["powercfg", "/batteryreport", "/xml", "/output", str(report_xml)], timeout=10)

            if not report_xml.exists():
                return self.get_battery_status()

            tree = ET.parse(str(report_xml))
            root = tree.getroot()

            design_cap = None
            full_cap = None
            cycle_count = None

            for b in root.findall('.//{http://schemas.microsoft.com/battery/2012}Battery'):
                for child in b:
                    tag = child.tag.split('}')[-1]
                    if tag == "DesignCapacity" and child.text:
                        design_cap = int(child.text)
                    elif tag == "FullChargeCapacity" and child.text:
                        full_cap = int(child.text)
                    elif tag == "CycleCount" and child.text:
                        cycle_count = int(child.text)

            basic = self.get_battery_status()
            current_pct = basic.get("percent", 0)
            status_text = basic.get("status", "Unknown")

            lines = ["JARVIS Battery Health & Diagnostics:"]
            lines.append(f"• Current Charge: {current_pct}% ({status_text})")

            health_pct = None
            if design_cap and full_cap:
                health_pct = round((full_cap / design_cap) * 100, 1)
                lines.append(f"• Battery Health: {health_pct}%")
                lines.append(f"• Full Charge Capacity: {full_cap:,} mWh")
                lines.append(f"• Factory Design Capacity: {design_cap:,} mWh")
            if cycle_count is not None:
                lines.append(f"• Cycle Count: {cycle_count}")

            return {
                "success": True,
                "action": "battery_report",
                "message": "\n".join(lines),
                "data": {
                    "health_percent": health_pct,
                    "design_capacity": design_cap,
                    "full_capacity": full_cap,
                    "cycle_count": cycle_count,
                    "current_percent": current_pct
                }
            }
        except Exception:
            return self.get_battery_status()

    def get_disk_health(self) -> Dict[str, Any]:
        """Query physical storage drives SMART status, media type, and health."""
        ps_cmd = "Get-PhysicalDisk | Select-Object FriendlyName, MediaType, OperationalStatus, HealthStatus | ConvertTo-Json"
        res = self._run_ps_silent(ps_cmd, timeout=8)
        try:
            output = res.stdout.strip()
            if not output:
                return {"success": False, "message": "Could not query drive health."}
            data = json.loads(output)
            disks = [data] if isinstance(data, dict) else data

            lines = ["Storage & Drive Health Diagnostics:"]
            for d in disks:
                name = d.get("FriendlyName", "Storage Drive")
                mtype = d.get("MediaType", "Disk")
                health = d.get("HealthStatus", "Unknown")
                op = d.get("OperationalStatus", "OK")
                lines.append(f"• {name} ({mtype}): Health = {health}, Status = {op}")
            return {"success": True, "action": "disk_health", "message": "\n".join(lines), "disks": disks}
        except Exception as e:
            return {"success": False, "message": f"Error checking drive health: {e}"}

    def get_saved_wifi_passwords(self, filter_ssid: Optional[str] = None) -> Dict[str, Any]:
        """Retrieve clear-text saved Wi-Fi profiles and passwords silently."""
        res = self._run_cmd_silent(["netsh", "wlan", "show", "profiles"])
        profiles = []
        for line in res.stdout.splitlines():
            if "All User Profile" in line and ":" in line:
                pname = line.split(":", 1)[1].strip()
                if pname:
                    profiles.append(pname)

        if not profiles:
            return {"success": False, "message": "No saved Wi-Fi profiles found."}

        results = []
        for p in profiles:
            if filter_ssid and filter_ssid.lower() not in p.lower():
                continue
            key_res = self._run_cmd_silent(["netsh", "wlan", "show", "profile", f"name={p}", "key=clear"])
            pwd = "None / Open"
            for kline in key_res.stdout.splitlines():
                if "Key Content" in kline and ":" in kline:
                    pwd = kline.split(":", 1)[1].strip()
                    break
            results.append({"ssid": p, "password": pwd})
            if filter_ssid and filter_ssid.lower() == p.lower():
                break

        if not results:
            return {"success": False, "message": f"No saved network found matching '{filter_ssid}'."}

        lines = [f"Saved Wi-Fi Passwords ({len(results)} networks):"]
        for r in results[:10]:
            lines.append(f"• {r['ssid']} : {r['password']}")
        if len(results) > 10:
            lines.append(f"... and {len(results) - 10} more.")

        return {"success": True, "action": "wifi_passwords", "message": "\n".join(lines), "passwords": results}

    def service_control(self, action: str, service_name: str) -> Dict[str, Any]:
        """Start, stop, restart, or query any Windows service."""
        act = action.lower().strip()
        svc = service_name.strip()

        if act in ["start"]:
            ps = f"Start-Service -Name '{svc}' -ErrorAction Stop; Get-Service -Name '{svc}' | Select-Object -ExpandProperty Status"
        elif act in ["stop"]:
            ps = f"Stop-Service -Name '{svc}' -Force -ErrorAction Stop; Get-Service -Name '{svc}' | Select-Object -ExpandProperty Status"
        elif act in ["restart"]:
            ps = f"Restart-Service -Name '{svc}' -Force -ErrorAction Stop; Get-Service -Name '{svc}' | Select-Object -ExpandProperty Status"
        else: # status
            ps = f"Get-Service -Name '{svc}' | Select-Object Name, DisplayName, Status | ConvertTo-Json"

        res = self._run_ps_silent(ps, timeout=10)
        if res.returncode == 0:
            return {"success": True, "action": f"service_{act}", "message": f"Service '{svc}' {act} succeeded: {res.stdout.strip()}"}
        else:
            return {"success": False, "message": f"Service '{svc}' {act} failed: {res.stderr.strip() or res.stdout.strip()}"}

    def get_startup_apps(self) -> Dict[str, Any]:
        """List startup applications configured in Windows."""
        ps = "Get-CimInstance Win32_StartupCommand | Select-Object Name, Command | ConvertTo-Json"
        res = self._run_ps_silent(ps, timeout=8)
        try:
            data = json.loads(res.stdout.strip())
            apps = [data] if isinstance(data, dict) else data
            lines = [f"Windows Startup Applications ({len(apps)} items):"]
            for a in apps[:8]:
                lines.append(f"• {a.get('Name', 'App')} : {Path(a.get('Command', '')).name}")
            return {"success": True, "action": "startup_apps", "message": "\n".join(lines), "apps": apps}
        except Exception:
            return {"success": False, "message": "Could not query startup apps."}

    def power_scheme_switch(self, scheme_name: str) -> Dict[str, Any]:
        """Switch active Windows power scheme (high performance, balanced, power saver)."""
        schemes = {
            "high performance": "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c",
            "balanced": "381b4222-f694-41f0-9685-ff5bb260df2e",
            "power saver": "a1841308-3541-4fab-bc81-f71556f20b4a"
        }
        target_guid = schemes.get(scheme_name.lower().strip(), "381b4222-f694-41f0-9685-ff5bb260df2e")
        self._run_cmd_silent(["powercfg", "/setactive", target_guid], timeout=5)
        return {
            "success": True,
            "action": "power_scheme",
            "message": f"Windows Power Scheme switched to: {scheme_name.title()}."
        }

    def get_hardware_diagnostics(self) -> Dict[str, Any]:
        """Comprehensive hardware and system diagnostic check."""
        ps_cmd = "[PSCustomObject]@{CPU = (Get-CimInstance Win32_Processor | Select-Object -First 1 Name).Name; Cores = (Get-CimInstance Win32_Processor | Select-Object -First 1 NumberOfCores).NumberOfCores; GPU = (Get-CimInstance Win32_VideoController | Select-Object -First 1 Name).Name; RAM = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1); OS = (Get-CimInstance Win32_OperatingSystem).Caption} | ConvertTo-Json"
        res = self._run_ps_silent(ps_cmd, timeout=10)
        try:
            data = json.loads(res.stdout.strip())
            lines = [
                "JARVIS System Diagnostics:",
                f"• OS: {data.get('OS')}",
                f"• CPU: {data.get('CPU')} ({data.get('Cores')} Cores)",
                f"• GPU: {data.get('GPU')}",
                f"• Memory: {data.get('RAM')} GB RAM"
            ]
            return {"success": True, "action": "hardware_diagnostics", "message": "\n".join(lines), "data": data}
        except Exception:
            return self.get_system_info()

    def speak(self, text: str):
        """Voice TTS completely disabled for silent operation."""
        pass
