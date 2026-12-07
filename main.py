import sys
import os
import subprocess
import argparse
import traceback

def log_uncaught_exception(exctype, value, tb):
    try:
        with open("crash_debug.txt", "a", encoding="utf-8") as f:
            f.write("UNCAUGHT EXCEPTION:\n")
            traceback.print_exception(exctype, value, tb, file=f)
    except Exception:
        pass
    sys.__excepthook__(exctype, value, tb)

sys.excepthook = log_uncaught_exception

def summon_existing_instance() -> bool:
    """If OmniPilot is already running, summon its window to the foreground and return True."""
    pid_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "omnipilot.pid")
    if not os.path.exists(pid_file):
        return False
    try:
        with open(pid_file, "r") as f:
            content = f.read().strip()
            if not content.isdigit():
                return False
            old_pid = int(content)
            if old_pid == os.getpid():
                return False
    except Exception:
        return False

    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        # Verify old process exists and is actually Python
        h_proc = kernel32.OpenProcess(0x1000, False, old_pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h_proc:
            return False

        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(512)
        res = kernel32.QueryFullProcessImageNameW(h_proc, 0, buf, ctypes.byref(size))
        kernel32.CloseHandle(h_proc)

        if not res or "python" not in buf.value.lower():
            return False

        # Trigger global summon hotkeys (Ctrl + Space and Alt + Space) for running instance
        user32.keybd_event(0x11, 0, 0, 0)  # Ctrl down
        user32.keybd_event(0x20, 0, 0, 0)  # Space down
        user32.keybd_event(0x20, 0, 2, 0)  # Space up
        user32.keybd_event(0x11, 0, 2, 0)  # Ctrl up

        try:
            user32.OpenDesktopW.restype = wintypes.HANDLE
            hdesk = user32.OpenDesktopW("default", 0, False, 0x01FF)
            if hdesk:
                user32.SetThreadDesktop(hdesk)

            hwnd = user32.FindWindowW(None, "OmniPilot AI")
            if hwnd:
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.BringWindowToTop(hwnd)
                user32.SetForegroundWindow(hwnd)
                user32.PostMessageW(hwnd, 0x0312, 1, 0)  # WM_HOTKEY to activate
        except Exception:
            pass

        return True
    except Exception:
        pass
    return False


def terminate_previous_instances():
    """Ensure single instance: terminate any older running OmniPilot process."""
    pid_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "omnipilot.pid")
    my_pid = os.getpid()
    if os.path.exists(pid_file):
        try:
            with open(pid_file, "r") as f:
                content = f.read().strip()
                if content.isdigit():
                    old_pid = int(content)
                    if old_pid != my_pid:
                        subprocess.run(["taskkill", "/F", "/PID", str(old_pid)], capture_output=True, creationflags=0x08000000)
        except Exception:
            pass
    try:
        with open(pid_file, "w") as f:
            f.write(str(my_pid))
    except Exception:
        pass

def main():
    parser = argparse.ArgumentParser(
        description="OmniPilot AI • Windows System Assistant & Wi-Fi Automation",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "command",
        nargs="*",
        help="Optional single command to execute (e.g. 'open wife and connect to any connectible network')"
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Launch in interactive CLI terminal mode"
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Launch in modern PyQt6 Desktop GUI mode (default)"
    )

    args = parser.parse_args()

    # If direct command string is provided
    if args.command:
        full_command = " ".join(args.command)
        from cli_app import run_single_command
        run_single_command(full_command)
        return

    # If explicitly CLI mode requested
    if args.cli:
        from cli_app import run_interactive_cli
        run_interactive_cli()
        return

    # Check if an instance is already running; if so, summon it to the front and exit
    if summon_existing_instance():
        sys.exit(0)

    # Terminate any older background instances before launching GUI
    terminate_previous_instances()

    # Default to Compact GUI mode
    try:
        from desktop_app import run_gui
        sys.exit(run_gui())
    except Exception as e:
        import traceback
        err_msg = traceback.format_exc()
        try:
            with open("gui_error.log", "w", encoding="utf-8") as f:
                f.write(err_msg)
        except Exception:
            pass

        # If run interactively in terminal, fallback to CLI
        if sys.stdin and sys.stdin.isatty():
            print(f"Notice: Could not launch Desktop GUI ({e}). Falling back to CLI mode...")
            from cli_app import run_interactive_cli
            run_interactive_cli()
        else:
            # Display Windows error dialog so user knows what happened
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, f"OmniPilot AI encountered an error:\n\n{e}\n\nDetails saved to gui_error.log", "OmniPilot AI Error", 0x10)

if __name__ == "__main__":
    main()
