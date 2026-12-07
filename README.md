# ⚡ OmniPilot AI

> A compact, Spotlight-style Windows 11 desktop command bar and autonomous system assistant built with Python, PyQt6, WinRT/PowerShell automation, and Google Gemini.

OmniPilot AI lets you control Windows hardware, launch local apps, automate browser/taskbar workflows, run scheduled power commands, search the web, and render formatted math/science responses directly from anywhere on your PC.

---

## ✨ Key Features

- **Compact Global Command Bar (`desktop_app.py`)**
  - Floating Spotlight/Raycast-style widget (`320×42` collapsed, expanding to `320×220` for rich multi-line answers) with system tray support.
  - Summon or hide instantly from any window using global shortcuts:
    - <kbd>Ctrl</kbd> + <kbd>Space</kbd>
    - <kbd>Alt</kbd> + <kbd>Space</kbd>
    - <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>O</kbd>
    - <kbd>Ctrl</kbd> + <kbd>Shift</kbd> + <kbd>Space</kbd>
  - Press <kbd>Esc</kbd> once to collapse/clear results, twice to hide to the tray.

- **Multi-Step Planner & Auto-Order Correction (`command_planner.py`)**
  - Understands compound commands and reorders prerequisites automatically:
    - **Browser + YouTube Top Result**: *"open youtube in chrome and search lofi beats and click the first video"* launches Chrome directly to the top video result (`https://www.youtube.com/watch?v=...`).
    - **Wi-Fi Turn On + Connect**: *"connect to \<network\> and turn on wifi"* enables the Wi-Fi radio first, then connects.
    - **Code + Editor Launch**: Creates code/files on your Desktop before opening VS Code or Notepad.
    - Handles general multi-step prompts via Gemini when online.

- **LaTeX & Math Symbol Rendering (`math_formatter.py`)**
  - Converts raw LaTeX expressions (`$\Phi_E$`, `\mathbf{E} \cdot \mathbf{A}`, `\theta = 0^\circ`, `\frac{Q_{\text{enclosed}}}{\varepsilon_0}`) into readable Unicode (`Φₑ = E · A`, `θ = 0°`, `Q_enclosed / ε₀`) inside dark-mode HTML cards and copies clean Unicode text to the clipboard.

- **Direct Windows Hardware, Radio & Power Control (`system_controller.py`, `wifi_controller.py`, `radio_manager.py`)**
  - **Radios (WinRT / No UAC popups)**: Toggle Wi-Fi, Bluetooth, and Airplane Mode silently in the background.
  - **Wi-Fi Automation**: Scan networks, generate WPA2 XML profiles on the fly, connect to open/best networks, store aliases in the Wi-Fi Vault, and reveal saved Wi-Fi passwords.
  - **Power & Timers (`ai_engine.py`)**: Lock workstation, sleep, cancel pending timers (`cancel restart` / `cancel shutdown`), and schedule `restart` or `shutdown` using relative delays (`in 5 minutes`, `after 30 seconds`, `in 1 hour 30 minutes`, `in two minutes`) or clock times (`at 11:30 pm`), with typo tolerance.
  - **Display, Audio & Security**: Brightness slider/presets, display projection modes (`extend`, `clone`, `pc screen only`, `second screen only`), Night Light, Windows Dark/Light mode toggle, volume/mute, Windows Defender quick/full scans, Real-Time Protection, and Firewall status/toggle.
  - **Media & Capture**: Desktop screenshots (`mss`), direct webcam capture (`opencv-python`), and local/URL desktop wallpaper switcher.

- **Universal App, Tab & Taskbar Automation**
  - Searches your Desktop shortcuts, `StartApps` catalog, Start Menu, and `PATH` cleanly without falling back to unwanted Google searches for missing local apps.
  - Launch URLs in a specific browser (`chrome`, `brave`, `edge`, `firefox`), close active/named browser tabs, or inspect/end open taskbar windows.

- **Online AI + Offline Resilience (`gemini_search.py`, `memory_manager.py`)**
  - **Online**: Uses Google Gemini (`google-genai`) with Google Search grounding when a Gemini API key is configured, and falls back to live DuckDuckGo Search (`ddgs`) when no key is set.
  - **Offline & Trainable**: Offline system rules + PowerShell synthesizer keep working without internet, and you can teach custom macros, app aliases, and Wi-Fi aliases via the built-in **Train AI** dialog or natural phrases (e.g., `learn: when I say ...`, `make macro ...`).

---

## 📁 Project Structure

| File | Purpose |
| :--- | :--- |
| [`main.py`](main.py) | Single-instance launcher (`--gui`, `--cli`, or direct CLI command) |
| [`desktop_app.py`](desktop_app.py) | Floating PyQt6 command bar, tray icon, global hotkeys, Training Center & Preferences |
| [`cli_app.py`](cli_app.py) | Interactive terminal shell and single-command execution mode |
| [`ai_engine.py`](ai_engine.py) | Typo normalization, command router, power delay parser & offline PowerShell synthesizer |
| [`command_planner.py`](command_planner.py) | Compound-command parser and prerequisite order-correction engine |
| [`system_controller.py`](system_controller.py) | Windows OS automation (apps, browsers, tabs, taskbar, display, security, captures) |
| [`wifi_controller.py`](wifi_controller.py) | Wireless profile management, scanning, and network connections via `netsh` |
| [`radio_manager.py`](radio_manager.py) | Background WinRT radio toggles (`Windows.Devices.Radios`) |
| [`gemini_search.py`](gemini_search.py) | Google Gemini + Search Grounding and DuckDuckGo live web search fallback |
| [`math_formatter.py`](math_formatter.py) | LaTeX-to-Unicode converter and dark-mode HTML equation formatter |
| [`memory_manager.py`](memory_manager.py) | Persistent macros, Wi-Fi Vault aliases, and app alias storage |
| [`config.py`](config.py) | Configuration loader/saver and local runtime directories |
| [`config.example.json`](config.example.json) | Safe template for `config.json` |
| [`memory.example.json`](memory.example.json) | Safe template for `memory.json` |
| [`requirements.txt`](requirements.txt) | Python package dependencies |
| [`Start-AI.bat`](Start-AI.bat) | Windows batch launcher |
| [`create_shortcut.ps1`](create_shortcut.ps1) | PowerShell script to create a Desktop shortcut |

---

## 🛠️ Setup & Installation (Windows 10 / 11)

1. **Clone the repository**
   ```powershell
   git clone https://github.com/vanshraajkapoor88-afk/omnipilot-ai.git
   cd omnipilot-ai
   ```

2. **Create a virtual environment & install dependencies**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. **Create your local config & memory files**
   ```powershell
   copy config.example.json config.json
   copy memory.example.json memory.json
   ```
   *(Optional)* Add your Gemini API key in [`config.json`](config.example.json), set the `GEMINI_API_KEY` environment variable, or configure it inside **Preferences** (`settings` in the bar).

---

## 🚀 Usage

```powershell
# Launch the floating Desktop GUI (default)
python main.py

# Launch interactive CLI mode
python main.py --cli

# Run a single command directly
python main.py "system specs"
python main.py "restart in 10 minutes"
```

### Example Commands
- **Apps & Browsers**: `"open vs code"`, `"open youtube in chrome and search lofi beats and click the first video"`, `"close youtube tab"`
- **System & Diagnostics**: `"system specs"`, `"top processes"`, `"battery report"`, `"clean temp files"`, `"turn on dark mode"`
- **Radios & Wi-Fi**: `"scan wifi"`, `"turn on wifi"`, `"connect to MyWiFi password secret"`, `"airplane mode"`
- **Power Timers**: `"restart in 5 minutes"`, `"restart after 30 seconds"`, `"restart at 11:30 pm"`, `"cancel restart"`, `"lock pc"`
- **Training Macros**: `"make macro work mode: open chrome and volume 40"`

---

## 🔒 Security Note

`config.json` (which stores your Gemini API key) and `memory.json` (which can store Wi-Fi Vault credentials) are listed in [`.gitignore`](.gitignore) so personal secrets are never committed to version control.
