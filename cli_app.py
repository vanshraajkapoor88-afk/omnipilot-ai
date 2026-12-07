import sys
import os
import time
from ai_engine import AIEngine
from config import load_config

# ANSI Escape Sequences for terminal styling
CYAN = "\033[96m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
MAGENTA = "\033[95m"
BOLD = "\033[1m"
DIM = "\033[2m"
RESET = "\033[0m"

def print_banner():
    banner = rf"""{CYAN}{BOLD}
   ____                 _ ____  _ _       _     _    ___ 
  / __ \               (_)  _ \(_) |     | |   / \  |_ _|
 | |  | |_ __ ___  _ __  | |_) |_| | ___ | |_ / _ \  | | 
 | |  | | '_ ` _ \| '_ \ |  __/| | |/ _ \| __/ ___ \ | | 
 | |__| | | | | | | | | || |   | | | (_) | |_/ /   \ \| | 
  \____/|_| |_| |_|_| |_||_|   |_|_|\___/ \__/_/   \_\___|
{RESET}{DIM}   Autonomous Windows System Assistant & Wi-Fi Automation{RESET}
"""
    print(banner)

def print_status(engine: AIEngine):
    wifi_status = engine.wifi.get_status()
    battery_status = engine.system.get_battery_status()
    cfg = load_config()

    wifi_info = f"{GREEN}Connected to '{wifi_status.get('ssid')}' ({wifi_status.get('signal')}){RESET}" if wifi_status.get("connected") else f"{RED}Disconnected{RESET}"
    bat_info = f"{battery_status.get('percent', 100)}% ({battery_status.get('status', 'Plugged in')})"
    eng_mode = "100% Local Offline Engine (Zero-Lag, Internet-less)"

    print(f" {BOLD}• Wi-Fi:{RESET} {wifi_info}")
    print(f" {BOLD}• Battery:{RESET} {bat_info}")
    print(f" {BOLD}• Engine:{RESET} {CYAN}{eng_mode}{RESET}")
    print(f"{DIM}" + "-" * 65 + f"{RESET}")

def run_interactive_cli():
    print_banner()
    engine = AIEngine()
    print_status(engine)

    print(f"\n{BOLD}Type any system command or question below.{RESET}")
    print(f"{DIM}Examples:{RESET}")
    print(f"  - 'open wife and connect to any connectible network'")
    print(f"  - 'connect to <NetworkName> password <Password>'")
    print(f"  - 'scan wifi' / 'wifi status'")
    print(f"  - 'open chrome' / 'volume 80' / 'take screenshot' / 'battery'")
    print(f"  - 'exit' or 'quit' to close.\n")

    while True:
        try:
            user_input = input(f"{CYAN}{BOLD}OmniPilot > {RESET}").strip()
            if not user_input:
                continue

            if user_input.lower() in ["exit", "quit", "q"]:
                print(f"{MAGENTA}Exiting OmniPilot AI. Goodbye!{RESET}")
                break

            print(f"{DIM}⚙️  Executing...{RESET}")
            start_t = time.time()
            result = engine.execute_command(user_input)
            duration = round(time.time() - start_t, 2)

            msg = result.get("message", "Done.")
            if result.get("success", True):
                print(f"{GREEN}✓ {msg}{RESET} {DIM}({duration}s){RESET}\n")
            else:
                print(f"{YELLOW}! {msg}{RESET} {DIM}({duration}s){RESET}\n")

        except (KeyboardInterrupt, EOFError):
            print(f"\n{MAGENTA}Session closed.{RESET}")
            break

def run_single_command(cmd: str):
    engine = AIEngine()
    result = engine.execute_command(cmd)
    msg = result.get("message", "Done.")
    if result.get("success", True):
        print(f"[SUCCESS] {msg}")
    else:
        print(f"[NOTICE] {msg}")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        raw_cmd = " ".join(sys.argv[1:])
        run_single_command(raw_cmd)
    else:
        run_interactive_cli()
