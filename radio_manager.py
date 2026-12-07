"""
radio_manager.py - Local Windows Radio Manager
Uses WinRT Windows.Devices.Radios API to toggle Wi-Fi, Bluetooth, and Airplane Mode
directly in the background with zero elevation requirements and 100% offline.
"""
import subprocess
from typing import Dict, Any, Optional

def set_radios(kind: Optional[str], state_str: str) -> Dict[str, Any]:
    """
    kind: 'WiFi', 'Bluetooth', or None/'ALL' (Airplane Mode)
    state_str: 'Off' or 'On'
    """
    kind_filter = kind if kind else "ALL"
    ps_cmd = f"""
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {{ $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' }})[0]
    Function Await($WinRtTask, $ResultType) {{
        $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
        $netTask = $asTask.Invoke($null, @($WinRtTask))
        $netTask.Wait(-1) | Out-Null
        $netTask.Result
    }}
    [Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType = WindowsRuntime] | Out-Null
    $radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
    $targetState = [Windows.Devices.Radios.RadioState]::{state_str}
    $updated = @()
    foreach ($r in $radios) {{
        if ('{kind_filter}' -eq 'ALL' -or $r.Kind.ToString() -eq '{kind_filter}') {{
            $res = Await ($r.SetStateAsync($targetState)) ([Windows.Devices.Radios.RadioAccessStatus])
            $updated += "$($r.Name): $res"
        }}
    }}
    $updated -join '; '
    """
    try:
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=0x08000000,
            startupinfo=si
        )
        return {"success": res.returncode == 0, "output": res.stdout.strip()}
    except Exception as e:
        return {"success": False, "error": str(e)}

def get_radios_status() -> Dict[str, str]:
    """Return dict of current radio states (e.g. {'Bluetooth': 'On', 'Wi-Fi': 'On'})."""
    ps_cmd = """
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
    Function Await($WinRtTask, $ResultType) {
        $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
        $netTask = $asTask.Invoke($null, @($WinRtTask))
        $netTask.Wait(-1) | Out-Null
        $netTask.Result
    }
    [Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType = WindowsRuntime] | Out-Null
    $radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
    $res = @()
    foreach ($r in $radios) {
        $res += "$($r.Kind):$($r.State)"
    }
    $res -join ';'
    """
    try:
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=0x08000000,
            startupinfo=si
        )
        status = {}
        for item in res.stdout.strip().split(";"):
            if ":" in item:
                k, v = item.split(":", 1)
                status[k.strip()] = v.strip()
        return status
    except Exception:
        return {}

if __name__ == "__main__":
    print("Testing get_radios_status():", get_radios_status())
