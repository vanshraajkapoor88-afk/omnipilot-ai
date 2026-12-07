import subprocess
import re
import tempfile
import time
import os
from typing import List, Dict, Optional, Any

class WiFiController:
    """Windows Wi-Fi Controller for scanning, connecting, and managing Wi-Fi adapters."""

    def __init__(self):
        self.interface_name = self._detect_interface_name()

    def _run_cmd(self, args: List[str], timeout: int = 10) -> str:
        """Run a system command silently without showing console window."""
        try:
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = 0
            res = subprocess.run(
                args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=timeout,
                creationflags=0x08000000,
                startupinfo=si
            )
            return res.stdout
        except Exception as e:
            return f"Error executing {args}: {e}"

    def _detect_interface_name(self) -> str:
        """Detect the active or primary WLAN interface name on Windows."""
        output = self._run_cmd(["netsh", "wlan", "show", "interfaces"])
        match = re.search(r"^\s*Name\s*:\s*(.+)$", output, re.MULTILINE)
        if match:
            return match.group(1).strip()
        # Fallback to standard "Wi-Fi"
        return "Wi-Fi"

    def get_status(self) -> Dict[str, Any]:
        """Get the current Wi-Fi status and connection details."""
        output = self._run_cmd(["netsh", "wlan", "show", "interfaces"])
        status = {
            "interface": self.interface_name,
            "connected": False,
            "state": "disconnected",
            "ssid": None,
            "bssid": None,
            "signal": "0%",
            "radio_type": "Unknown",
            "auth": "Unknown",
            "cipher": "Unknown"
        }

        for line in output.splitlines():
            line = line.strip()
            if line.startswith("State"):
                val = line.split(":", 1)[1].strip()
                status["state"] = val
                status["connected"] = (val.lower() == "connected")
            elif re.match(r"^SSID\s*:\s*(.+)$", line):
                status["ssid"] = re.match(r"^SSID\s*:\s*(.+)$", line).group(1).strip()
            elif line.startswith("AP BSSID") or line.startswith("BSSID"):
                status["bssid"] = line.split(":", 1)[1].strip()
            elif line.startswith("Signal"):
                status["signal"] = line.split(":", 1)[1].strip()
            elif line.startswith("Radio type"):
                status["radio_type"] = line.split(":", 1)[1].strip()
            elif line.startswith("Authentication"):
                status["auth"] = line.split(":", 1)[1].strip()
            elif line.startswith("Cipher"):
                status["cipher"] = line.split(":", 1)[1].strip()

        return status

    def get_saved_profiles(self) -> List[str]:
        """Return list of saved Wi-Fi profile names on the system."""
        output = self._run_cmd(["netsh", "wlan", "show", "profiles"])
        profiles = []
        for line in output.splitlines():
            line = line.strip()
            if "All User Profile" in line:
                parts = line.split(":", 1)
                if len(parts) == 2:
                    name = parts[1].strip()
                    if name:
                        profiles.append(name)
        return profiles

    def turn_on_wifi(self) -> Dict[str, Any]:
        """Turn on the Wi-Fi adapter / radio directly in the background."""
        from radio_manager import set_radios
        res = set_radios("WiFi", "On")
        return {
            "success": res.get("success", True),
            "message": "Wi-Fi radio turned ON in background."
        }

    def turn_off_wifi(self) -> Dict[str, Any]:
        """Turn off the Wi-Fi adapter / radio directly in the background."""
        from radio_manager import set_radios
        # Disconnect active network session first
        self._run_cmd(["netsh", "wlan", "disconnect"])
        res = set_radios("WiFi", "Off")
        return {
            "success": res.get("success", True),
            "message": "Wi-Fi radio turned OFF in background."
        }

    def open_wifi_settings(self) -> Dict[str, Any]:
        """Open Windows Wi-Fi flyout panel and Settings silently."""
        try:
            os.startfile("ms-availablenetworks:")
            return {
                "success": True,
                "message": "Opened Windows Available Networks flyout."
            }
        except Exception as e:
            try:
                os.startfile("ms-settings:network-wifi")
                return {
                    "success": True,
                    "message": f"Opened Wi-Fi Settings ({e})"
                }
            except Exception as e2:
                return {"success": False, "message": f"Could not open Wi-Fi settings: {e2}"}

    def scan_networks(self) -> List[Dict[str, Any]]:
        """Scan visible Wi-Fi networks in range."""
        output = self._run_cmd(["netsh", "wlan", "show", "networks", "mode=bssid"])
        saved_profiles = self.get_saved_profiles()
        networks_dict = {}

        current_ssid = None
        current_auth = "Unknown"
        current_encryption = "Unknown"

        for line in output.splitlines():
            line = line.strip()
            if line.startswith("SSID "):
                parts = line.split(":", 1)
                if len(parts) == 2:
                    current_ssid = parts[1].strip()
                    current_auth = "Unknown"
                    current_encryption = "Unknown"
                    if current_ssid and current_ssid not in networks_dict:
                        networks_dict[current_ssid] = {
                            "ssid": current_ssid,
                            "signal": 0,
                            "auth": "Unknown",
                            "encryption": "Unknown",
                            "is_open": False,
                            "is_saved": (current_ssid in saved_profiles)
                        }
            elif current_ssid and current_ssid in networks_dict:
                net = networks_dict[current_ssid]
                if line.startswith("Authentication"):
                    auth_val = line.split(":", 1)[1].strip()
                    net["auth"] = auth_val
                    net["is_open"] = (auth_val.lower() == "open" or "open" in auth_val.lower())
                elif line.startswith("Encryption"):
                    net["encryption"] = line.split(":", 1)[1].strip()
                elif line.startswith("Signal"):
                    match = re.search(r"(\d+)%", line)
                    if match:
                        sig = int(match.group(1))
                        # Keep the strongest signal if multiple APs
                        if sig > net["signal"]:
                            net["signal"] = sig

        # Sort by signal strength descending
        network_list = list(networks_dict.values())
        network_list.sort(key=lambda x: x["signal"], reverse=True)
        return network_list

    def _generate_profile_xml(self, ssid: str, password: Optional[str] = None, auth: str = "WPA2PSK") -> str:
        """Generate Windows WLANProfile XML."""
        hex_ssid = ssid.encode("utf-8").hex().upper()

        if not password or password.strip() == "":
            # Open Network profile
            xml = f"""<?xml version="1.0"?>
<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
    <name><![CDATA[{ssid}]]></name>
    <SSIDConfig>
        <SSID>
            <hex>{hex_ssid}</hex>
            <name><![CDATA[{ssid}]]></name>
        </SSID>
    </SSIDConfig>
    <connectionType>ESS</connectionType>
    <connectionMode>auto</connectionMode>
    <MSM>
        <security>
            <authEncryption>
                <authentication>open</authentication>
                <encryption>none</encryption>
                <useOneX>false</useOneX>
            </authEncryption>
        </security>
    </MSM>
</WLANProfile>"""
        else:
            # Check if WPA3 or WPA2
            is_wpa3 = "wpa3" in auth.lower()
            if is_wpa3:
                xml = f"""<?xml version="1.0"?>
<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
    <name><![CDATA[{ssid}]]></name>
    <SSIDConfig>
        <SSID>
            <hex>{hex_ssid}</hex>
            <name><![CDATA[{ssid}]]></name>
        </SSID>
    </SSIDConfig>
    <connectionType>ESS</connectionType>
    <connectionMode>auto</connectionMode>
    <MSM>
        <security>
            <authEncryption>
                <authentication>WPA3SAE</authentication>
                <encryption>AES</encryption>
                <useOneX>false</useOneX>
                <transitionMode xmlns="http://www.microsoft.com/networking/WLAN/profile/v4">true</transitionMode>
            </authEncryption>
            <sharedKey>
                <keyType>passPhrase</keyType>
                <protected>false</protected>
                <keyMaterial><![CDATA[{password}]]></keyMaterial>
            </sharedKey>
        </security>
    </MSM>
</WLANProfile>"""
            else:
                xml = f"""<?xml version="1.0"?>
<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
    <name><![CDATA[{ssid}]]></name>
    <SSIDConfig>
        <SSID>
            <hex>{hex_ssid}</hex>
            <name><![CDATA[{ssid}]]></name>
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
                <keyMaterial><![CDATA[{password}]]></keyMaterial>
            </sharedKey>
        </security>
    </MSM>
</WLANProfile>"""
        return xml

    def connect(self, ssid: str, password: Optional[str] = None) -> Dict[str, Any]:
        """Connect to a Wi-Fi network by SSID, optionally providing a password."""
        ssid = ssid.strip()
        saved_profiles = self.get_saved_profiles()
        
        # Check matching profile
        exact_profile = next((p for p in saved_profiles if p.lower() == ssid.lower()), None)
        target_profile_name = exact_profile or ssid

        # If password is provided, create or update profile
        if password:
            # Check visible networks to see if it's WPA3 or WPA2
            networks = self.scan_networks()
            matching_net = next((n for n in networks if n["ssid"].lower() == ssid.lower()), None)
            auth = matching_net["auth"] if matching_net else "WPA2PSK"

            xml_content = self._generate_profile_xml(ssid, password, auth=auth)
            with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False, encoding="utf-8") as temp_file:
                temp_file.write(xml_content)
                temp_path = temp_file.name

            try:
                # Add profile
                add_res = self._run_cmd(["netsh", "wlan", "add", "profile", f"filename={temp_path}", "user=all"])
            finally:
                if os.path.exists(temp_path):
                    try:
                        os.remove(temp_path)
                    except Exception:
                        pass
            target_profile_name = ssid

        elif not exact_profile:
            # No password provided and not in saved profiles. Check if open network:
            networks = self.scan_networks()
            matching_net = next((n for n in networks if n["ssid"].lower() == ssid.lower()), None)
            if matching_net and matching_net["is_open"]:
                xml_content = self._generate_profile_xml(ssid, password=None)
                with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False, encoding="utf-8") as temp_file:
                    temp_file.write(xml_content)
                    temp_path = temp_file.name
                try:
                    self._run_cmd(["netsh", "wlan", "add", "profile", f"filename={temp_path}", "user=all"])
                finally:
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
                target_profile_name = ssid
            else:
                return {
                    "success": False,
                    "message": f"Network '{ssid}' requires a password and is not saved on this PC. Please provide the password to connect.",
                    "ssid": ssid
                }

        # Issue connect command
        conn_cmd = ["netsh", "wlan", "connect", f"name={target_profile_name}", f"ssid={ssid}"]
        connect_res = self._run_cmd(conn_cmd)

        # Poll status for up to 6 seconds to verify connection
        connected = False
        final_signal = "Unknown"
        for _ in range(6):
            time.sleep(1)
            st = self.get_status()
            if st["connected"] and st["ssid"] and (st["ssid"].lower() == ssid.lower() or target_profile_name.lower() in st["ssid"].lower()):
                connected = True
                final_signal = st["signal"]
                break

        if connected:
            return {
                "success": True,
                "message": f"Successfully connected to Wi-Fi network '{ssid}'! Signal strength: {final_signal}.",
                "ssid": ssid,
                "signal": final_signal
            }
        else:
            # Check current status anyway
            st = self.get_status()
            if st["connected"]:
                return {
                    "success": True,
                    "message": f"Connection command issued. Connected to '{st['ssid']}' (Signal: {st['signal']}).",
                    "ssid": st["ssid"],
                    "signal": st["signal"]
                }
            else:
                return {
                    "success": False,
                    "message": f"Attempted to connect to '{ssid}', but connection was not completed. Verify password or signal range.",
                    "ssid": ssid,
                    "raw_output": connect_res
                }

    def connect_to_best_or_open(self) -> Dict[str, Any]:
        """Automatically scan and connect to any connectible network (saved or open)."""
        # Ensure Wi-Fi is enabled
        self.turn_on_wifi()
        time.sleep(1)

        networks = self.scan_networks()
        if not networks:
            return {
                "success": False,
                "message": "No Wi-Fi networks found in range. Please verify your Wi-Fi antenna or router."
            }

        saved_profiles = self.get_saved_profiles()

        # Priority 1: Visible saved networks with highest signal
        saved_in_range = [n for n in networks if n["ssid"] in saved_profiles]
        if saved_in_range:
            best_saved = saved_in_range[0]
            conn_res = self.connect(best_saved["ssid"])
            if conn_res["success"]:
                return {
                    "success": True,
                    "message": f"Connected to known network '{best_saved['ssid']}' (Signal: {best_saved['signal']}%).",
                    "network": best_saved
                }

        # Priority 2: Visible open/unsecured networks
        open_in_range = [n for n in networks if n["is_open"]]
        if open_in_range:
            best_open = open_in_range[0]
            conn_res = self.connect(best_open["ssid"])
            if conn_res["success"]:
                return {
                    "success": True,
                    "message": f"Connected to open network '{best_open['ssid']}' (Signal: {best_open['signal']}%).",
                    "network": best_open
                }

        # No automatic connectible network found
        network_summary = ", ".join([f"'{n['ssid']}' ({n['signal']}%, {n['auth']})" for n in networks[:5]])
        return {
            "success": False,
            "message": f"Found secured networks: {network_summary}. None are open or pre-saved. Tell me which one to connect to and provide its password.",
            "available_networks": networks
        }

    def disconnect(self) -> Dict[str, Any]:
        """Disconnect from the current Wi-Fi network."""
        res = self._run_cmd(["netsh", "wlan", "disconnect"])
        return {
            "success": True,
            "message": "Disconnected from Wi-Fi."
        }
