import sys
import os
import json
import time
import threading
import webbrowser
import ctypes
from ctypes import wintypes
from typing import Optional, Dict, Any, List

from pynput import keyboard as pynput_keyboard
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer, QSize, QPoint, QObject
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QTextEdit, QScrollArea, QFrame,
    QDialog, QFormLayout, QComboBox, QMessageBox, QInputDialog,
    QGraphicsDropShadowEffect, QMenu, QSystemTrayIcon
)
from PyQt6.QtGui import QFont, QIcon, QColor, QPalette, QCursor, QAction, QPixmap, QPainter

from ai_engine import AIEngine
from wifi_controller import WiFiController
from system_controller import SystemController
from config import load_config, save_config


class WorkerThread(QThread):
    """Background worker to execute AI and system commands without blocking UI."""
    finished_signal = pyqtSignal(dict)
    log_signal = pyqtSignal(str)

    def __init__(self, task_type: str, payload: Any, engine: AIEngine):
        super().__init__()
        self.task_type = task_type
        self.payload = payload
        self.engine = engine

    def run(self):
        result = {}
        try:
            if self.task_type == "execute_command":
                self.log_signal.emit(f"⚙️ Processing: '{self.payload}'...")
                result = self.engine.execute_command(self.payload)
            elif self.task_type == "scan_wifi":
                self.log_signal.emit("📶 Scanning nearby Wi-Fi networks...")
                networks = self.engine.wifi.scan_networks()
                result = {"action": "scan_wifi", "networks": networks, "success": True}
            elif self.task_type == "connect_wifi":
                ssid = self.payload.get("ssid")
                password = self.payload.get("password")
                self.log_signal.emit(f"🔌 Connecting to '{ssid}'...")
                res = self.engine.wifi.connect(ssid, password)
                result = {"action": "connect_wifi", "res": res, "success": res.get("success", False)}
            elif self.task_type == "refresh_status":
                status = self.engine.wifi.get_status()
                battery = self.engine.system.get_battery_status()
                result = {"action": "refresh_status", "wifi": status, "battery": battery, "success": True}
        except Exception as e:
            result = {"success": False, "message": f"Error: {e}"}
        self.finished_signal.emit(result)


class SettingsDialog(QDialog):
    """Preferences modal to configure Gemini Search, AI options, and voice."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("OmniPilot AI • Preferences & Gemini Search")
        self.setFixedSize(490, 360)
        self.setStyleSheet("""
            QDialog {
                background-color: #0F172A;
                color: #F8FAFC;
                border: 1px solid #334155;
                border-radius: 12px;
            }
            QLabel {
                color: #E2E8F0;
                font-size: 13px;
                font-weight: 500;
            }
            QLineEdit, QComboBox {
                background-color: #1E293B;
                color: #F8FAFC;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 8px;
                font-size: 13px;
            }
            QLineEdit:focus, QComboBox:focus {
                border: 1px solid #38BDF8;
            }
            QPushButton {
                background-color: #0284C7;
                color: white;
                font-weight: bold;
                border-radius: 6px;
                padding: 8px 16px;
            }
            QPushButton:hover {
                background-color: #0369A1;
            }
            QPushButton#cancelBtn {
                background-color: #334155;
            }
            QPushButton#subBtn {
                background-color: #1E293B;
                border: 1px solid #475569;
                font-size: 11px;
                padding: 6px 10px;
                font-weight: normal;
            }
            QPushButton#subBtn:hover {
                background-color: #334155;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        title = QLabel("⚙️ Preferences & Gemini Intelligence")
        title.setStyleSheet("font-size: 17px; font-weight: bold; color: #38BDF8;")
        layout.addWidget(title)

        form = QFormLayout()
        form.setSpacing(12)

        self.cfg = load_config()

        # Network & Engine Status
        from gemini_search import is_online
        online = is_online()
        status_text = "● Online (Gemini Search Active)" if online else "○ Offline (Local System Mode Active)"
        status_color = "#34D399" if online else "#FBBF24"
        self.status_lbl = QLabel(status_text)
        self.status_lbl.setStyleSheet(f"color: {status_color}; font-weight: bold; font-size: 12px;")
        form.addRow("Network Status:", self.status_lbl)

        # Gemini API Key Input
        self.key_input = QLineEdit()
        self.key_input.setPlaceholderText("Paste Gemini API Key (or leave blank for free search)")
        self.key_input.setText(self.cfg.get("gemini_api_key", ""))
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Gemini API Key:", self.key_input)

        # Helper buttons row for Gemini Key
        key_actions = QHBoxLayout()
        key_actions.setSpacing(8)

        self.toggle_key_btn = QPushButton("Show Key")
        self.toggle_key_btn.setObjectName("subBtn")
        self.toggle_key_btn.clicked.connect(self._toggle_key_visibility)
        key_actions.addWidget(self.toggle_key_btn)

        get_key_btn = QPushButton("Get Free Key (Google AI)")
        get_key_btn.setObjectName("subBtn")
        get_key_btn.clicked.connect(lambda: webbrowser.open("https://aistudio.google.com/app/apikey"))
        key_actions.addWidget(get_key_btn)

        test_key_btn = QPushButton("Test Key")
        test_key_btn.setObjectName("subBtn")
        test_key_btn.clicked.connect(self._test_gemini_key)
        key_actions.addWidget(test_key_btn)

        form.addRow("", key_actions)

        # Voice TTS
        self.voice_combo = QComboBox()
        self.voice_combo.addItems(["Disabled", "Enabled"])
        self.voice_combo.setCurrentText("Enabled" if self.cfg.get("voice_tts_enabled", False) else "Disabled")
        form.addRow("Voice TTS Audio:", self.voice_combo)

        layout.addLayout(form)

        # Key Test status message
        self.test_status_lbl = QLabel("")
        self.test_status_lbl.setStyleSheet("font-size: 12px;")
        layout.addWidget(self.test_status_lbl)

        btn_box = QHBoxLayout()
        btn_box.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("cancelBtn")
        cancel_btn.clicked.connect(self.reject)
        btn_box.addWidget(cancel_btn)

        save_btn = QPushButton("Save Preferences")
        save_btn.clicked.connect(self.save)
        btn_box.addWidget(save_btn)

        layout.addLayout(btn_box)

    def _toggle_key_visibility(self):
        if self.key_input.echoMode() == QLineEdit.EchoMode.Password:
            self.key_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.toggle_key_btn.setText("Hide Key")
        else:
            self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.toggle_key_btn.setText("Show Key")

    def _test_gemini_key(self):
        k = self.key_input.text().strip()
        if not k:
            self.test_status_lbl.setText("ℹ️ No key entered. Free live search engine active.")
            self.test_status_lbl.setStyleSheet("color: #38BDF8; font-size: 12px;")
            return
        self.test_status_lbl.setText("⏳ Testing key with Gemini...")
        self.test_status_lbl.setStyleSheet("color: #E2E8F0; font-size: 12px;")
        QApplication.processEvents()
        try:
            from google import genai
            client = genai.Client(api_key=k)
            resp = client.models.generate_content(model="gemini-2.5-flash", contents="ping")
            if resp.text:
                self.test_status_lbl.setText("✓ Key Valid! Connected to Gemini 2.5 Flash.")
                self.test_status_lbl.setStyleSheet("color: #34D399; font-weight: bold; font-size: 12px;")
            else:
                self.test_status_lbl.setText("⚠️ Connected, but empty response.")
                self.test_status_lbl.setStyleSheet("color: #FBBF24; font-size: 12px;")
        except Exception as e:
            self.test_status_lbl.setText(f"❌ Key Error: {str(e)[:70]}")
            self.test_status_lbl.setStyleSheet("color: #F87171; font-size: 12px;")

    def save(self):
        new_data = {
            "engine": "auto",
            "gemini_api_key": self.key_input.text().strip(),
            "voice_tts_enabled": (self.voice_combo.currentText() == "Enabled")
        }
        save_config(new_data)
        QMessageBox.information(self, "Saved", "Preferences and Gemini configuration updated!")
        self.accept()


class TrainDialog(QDialog):
    """Interactive Training Center to teach custom commands, macros, and Wi-Fi credentials."""
    def __init__(self, memory_manager, parent=None):
        super().__init__(parent)
        self.memory = memory_manager
        self.setWindowTitle("🎓 OmniPilot AI • Training & Memory Center")
        self.resize(600, 480)
        self.setStyleSheet("""
            QDialog {
                background-color: #0F172A;
                color: #F8FAFC;
                border: 1px solid #334155;
                border-radius: 12px;
            }
            QTabWidget::pane {
                border: 1px solid #334155;
                background-color: #111827;
                border-radius: 8px;
                padding: 10px;
            }
            QTabBar::tab {
                background: #1E293B;
                color: #94A3B8;
                padding: 8px 16px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                margin-right: 4px;
                font-weight: 600;
            }
            QTabBar::tab:selected {
                background: #0284C7;
                color: white;
            }
            QLabel {
                color: #E2E8F0;
                font-size: 13px;
                font-weight: 500;
            }
            QLineEdit {
                background-color: #1E293B;
                color: #F8FAFC;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 8px;
                font-size: 13px;
            }
            QLineEdit:focus {
                border: 1px solid #38BDF8;
            }
            QPushButton {
                background-color: #0284C7;
                color: white;
                font-weight: bold;
                border-radius: 6px;
                padding: 8px 14px;
            }
            QPushButton:hover {
                background-color: #0369A1;
            }
            QPushButton#deleteBtn {
                background-color: #991B1B;
                padding: 4px 10px;
                font-size: 11px;
            }
            QPushButton#deleteBtn:hover {
                background-color: #B91C1C;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel("🎓 Teach OmniPilot AI")
        title.setStyleSheet("font-size: 18px; font-weight: bold; color: #38BDF8;")
        layout.addWidget(title)

        from PyQt6.QtWidgets import QTabWidget
        tabs = QTabWidget()
        layout.addWidget(tabs)

        # Tab 1: Macros & Routines
        macro_tab = QWidget()
        m_layout = QVBoxLayout(macro_tab)
        
        m_form = QHBoxLayout()
        self.macro_trigger = QLineEdit()
        self.macro_trigger.setPlaceholderText("Trigger phrase (e.g. study mode)")
        self.macro_action = QLineEdit()
        self.macro_action.setPlaceholderText("Actions (e.g. volume 20 and open notepad)")
        add_m_btn = QPushButton("Train Macro")
        add_m_btn.clicked.connect(self._add_macro)
        m_form.addWidget(self.macro_trigger, 4)
        m_form.addWidget(self.macro_action, 6)
        m_form.addWidget(add_m_btn, 3)
        m_layout.addLayout(m_form)

        m_scroll = QScrollArea()
        m_scroll.setWidgetResizable(True)
        self.m_list_widget = QWidget()
        self.m_list_layout = QVBoxLayout(self.m_list_widget)
        m_scroll.setWidget(self.m_list_widget)
        m_layout.addWidget(m_scroll)
        tabs.addTab(macro_tab, "⚡ Custom Macros")

        # Tab 2: Wi-Fi Vault
        wifi_tab = QWidget()
        w_layout = QVBoxLayout(wifi_tab)

        w_form = QHBoxLayout()
        self.vault_ssid = QLineEdit()
        self.vault_ssid.setPlaceholderText("SSID (e.g. MyHome)")
        self.vault_pwd = QLineEdit()
        self.vault_pwd.setEchoMode(QLineEdit.EchoMode.Password)
        self.vault_pwd.setPlaceholderText("Password")
        self.vault_alias = QLineEdit()
        self.vault_alias.setPlaceholderText("Alias (e.g. my hotspot)")
        add_w_btn = QPushButton("Remember")
        add_w_btn.clicked.connect(self._add_wifi_vault)
        w_form.addWidget(self.vault_ssid, 3)
        w_form.addWidget(self.vault_pwd, 3)
        w_form.addWidget(self.vault_alias, 3)
        w_form.addWidget(add_w_btn, 2)
        w_layout.addLayout(w_form)

        w_scroll = QScrollArea()
        w_scroll.setWidgetResizable(True)
        self.w_list_widget = QWidget()
        self.w_list_layout = QVBoxLayout(self.w_list_widget)
        w_scroll.setWidget(self.w_list_widget)
        w_layout.addWidget(w_scroll)
        tabs.addTab(wifi_tab, "📶 Wi-Fi Vault")

        # Tab 3: App Aliases
        app_tab = QWidget()
        a_layout = QVBoxLayout(app_tab)

        a_form = QHBoxLayout()
        self.app_alias = QLineEdit()
        self.app_alias.setPlaceholderText("Nickname (e.g. browser)")
        self.app_target = QLineEdit()
        self.app_target.setPlaceholderText("Target App (e.g. chrome)")
        add_a_btn = QPushButton("Save Alias")
        add_a_btn.clicked.connect(self._add_app_alias)
        a_form.addWidget(self.app_alias, 4)
        a_form.addWidget(self.app_target, 6)
        a_form.addWidget(add_a_btn, 3)
        a_layout.addLayout(a_form)

        a_scroll = QScrollArea()
        a_scroll.setWidgetResizable(True)
        self.a_list_widget = QWidget()
        self.a_list_layout = QVBoxLayout(self.a_list_widget)
        a_scroll.setWidget(self.a_list_widget)
        a_layout.addWidget(a_scroll)
        tabs.addTab(app_tab, "🚀 App Aliases")

        self._refresh_all_lists()

    def _refresh_all_lists(self):
        # Refresh Macros
        while self.m_list_layout.count():
            item = self.m_list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        macros = self.memory.memory.get("macros", {})
        for trig, acts in macros.items():
            row = QFrame()
            row.setStyleSheet("background: #1E293B; border-radius: 6px; padding: 4px;")
            r_l = QHBoxLayout(row)
            lbl = QLabel(f"<b>'{trig}'</b> ➔ {acts}")
            del_b = QPushButton("Delete")
            del_b.setObjectName("deleteBtn")
            del_b.clicked.connect(lambda ch, t=trig: self._delete_macro(t))
            r_l.addWidget(lbl)
            r_l.addStretch()
            r_l.addWidget(del_b)
            self.m_list_layout.addWidget(row)
        self.m_list_layout.addStretch()

        # Refresh Wi-Fi
        while self.w_list_layout.count():
            item = self.w_list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        vault = self.memory.memory.get("wifi_vault", {})
        for ssid, data in vault.items():
            row = QFrame()
            row.setStyleSheet("background: #1E293B; border-radius: 6px; padding: 4px;")
            r_l = QHBoxLayout(row)
            alias_txt = f" (Alias: '{data.get('alias')}')" if data.get('alias') else ""
            lbl = QLabel(f"<b>'{ssid}'</b>{alias_txt}")
            del_b = QPushButton("Remove")
            del_b.setObjectName("deleteBtn")
            del_b.clicked.connect(lambda ch, s=ssid: self._delete_wifi_vault(s))
            r_l.addWidget(lbl)
            r_l.addStretch()
            r_l.addWidget(del_b)
            self.w_list_layout.addWidget(row)
        self.w_list_layout.addStretch()

        # Refresh App Aliases
        while self.a_list_layout.count():
            item = self.a_list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        aliases = self.memory.memory.get("app_aliases", {})
        for alias, target in aliases.items():
            row = QFrame()
            row.setStyleSheet("background: #1E293B; border-radius: 6px; padding: 4px;")
            r_l = QHBoxLayout(row)
            lbl = QLabel(f"<b>'{alias}'</b> ➔ '{target}'")
            del_b = QPushButton("Remove")
            del_b.setObjectName("deleteBtn")
            del_b.clicked.connect(lambda ch, a=alias: self._delete_app_alias(a))
            r_l.addWidget(lbl)
            r_l.addStretch()
            r_l.addWidget(del_b)
            self.a_list_layout.addWidget(row)
        self.a_list_layout.addStretch()

    def _add_macro(self):
        trig = self.macro_trigger.text().strip()
        acts_raw = self.macro_action.text().strip()
        if not trig or not acts_raw:
            return
        acts = [a.strip() for a in acts_raw.split(";") if a.strip()]
        if not acts:
            acts = [acts_raw]
        self.memory.train_macro(trig, acts)
        self.macro_trigger.clear()
        self.macro_action.clear()
        self._refresh_all_lists()

    def _delete_macro(self, trig):
        self.memory.remove_macro(trig)
        self._refresh_all_lists()

    def _add_wifi_vault(self):
        ssid = self.vault_ssid.text().strip()
        pwd = self.vault_pwd.text().strip()
        alias = self.vault_alias.text().strip()
        if not ssid or not pwd:
            return
        self.memory.train_wifi_vault(ssid, pwd, alias=alias)
        self.vault_ssid.clear()
        self.vault_pwd.clear()
        self.vault_alias.clear()
        self._refresh_all_lists()

    def _delete_wifi_vault(self, ssid):
        if ssid in self.memory.memory.get("wifi_vault", {}):
            del self.memory.memory["wifi_vault"][ssid]
            self.memory.save_memory()
        self._refresh_all_lists()

    def _add_app_alias(self):
        alias = self.app_alias.text().strip()
        target = self.app_target.text().strip()
        if not alias or not target:
            return
        self.memory.train_app_alias(alias, target)
        self.app_alias.clear()
        self.app_target.clear()
        self._refresh_all_lists()

    def _delete_app_alias(self, alias):
        if alias in self.memory.memory.get("app_aliases", {}):
            del self.memory.memory["app_aliases"][alias]
            self.memory.save_memory()
        self._refresh_all_lists()


class HotkeyBridge(QObject):
    hotkey_triggered = pyqtSignal(str)


class PynputHotkeyListener:
    """
    Low-level Windows keyboard hook (WH_KEYBOARD_LL) via pynput.
    Intercepts global keystrokes across the entire OS without conflicts:
    - <ctrl>+<space>
    - <alt>+<space>
    - <ctrl>+<alt>+o
    - <ctrl>+<shift>+<space>
    """
    def __init__(self, bridge: HotkeyBridge):
        self.bridge = bridge
        self.hotkeys = pynput_keyboard.GlobalHotKeys({
            '<ctrl>+<space>': lambda: self.bridge.hotkey_triggered.emit('ctrl_space'),
            '<alt>+<space>': lambda: self.bridge.hotkey_triggered.emit('alt_space'),
            '<ctrl>+<alt>+o': lambda: self.bridge.hotkey_triggered.emit('ctrl_alt_o'),
            '<ctrl>+<shift>+<space>': lambda: self.bridge.hotkey_triggered.emit('ctrl_shift_space'),
        })

    def start(self):
        try:
            self.hotkeys.start()
        except Exception:
            pass

    def stop(self):
        try:
            self.hotkeys.stop()
        except Exception:
            pass


class DesktopApp(QWidget):
    """
    Super-Compact Minimal Command Box for OmniPilot AI.
    Sleek, floating, zero-clutter interface (Spotlight / Raycast style).
    Executes all commands directly in the background with zero pop-up settings windows.
    """

    COLLAPSED_HEIGHT = 42
    EXPANDED_HEIGHT = 220
    BOX_WIDTH = 320

    def __init__(self):
        super().__init__()
        self.engine = AIEngine()
        self._active_workers = set()
        self._drag_pos = None

        self._init_window()
        self._init_ui()
        self._init_tray()
        self._init_hotkeys()
        self._center_window()

    def _init_window(self):
        self.setWindowTitle("OmniPilot AI")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(self.BOX_WIDTH)
        self.setFixedHeight(self.COLLAPSED_HEIGHT)

    def _center_window(self):
        screen = QApplication.primaryScreen()
        if screen:
            geom = screen.geometry()
            x = (geom.width() - self.BOX_WIDTH) // 2
            y = int(geom.height() * 0.22)  # 22% down from screen top: natural eye focus
            self.move(x, y)

    def _init_hotkeys(self):
        self._hotkey_bridge = HotkeyBridge()
        self._hotkey_bridge.hotkey_triggered.connect(self.toggle_summon)
        self._hotkey_listener = PynputHotkeyListener(self._hotkey_bridge)
        self._hotkey_listener.start()

    def _generate_tray_icon(self) -> QIcon:
        pix = QPixmap(32, 32)
        pix.fill(QColor(0, 0, 0, 0))
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor("#0284C7"))
        p.setPen(QColor("#38BDF8"))
        p.drawRoundedRect(2, 2, 28, 28, 7, 7)
        p.setPen(QColor("#FFFFFF"))
        font = QFont("Segoe UI Symbol", 14, QFont.Weight.Bold)
        p.setFont(font)
        p.drawText(pix.rect(), int(Qt.AlignmentFlag.AlignCenter), "⚡")
        p.end()
        return QIcon(pix)

    def _init_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray_icon = QSystemTrayIcon(self._generate_tray_icon(), self)
        self.tray_icon.setToolTip("OmniPilot AI • Press Ctrl+Space or Alt+Space")

        tray_menu = QMenu()
        tray_menu.setStyleSheet("""
            QMenu {
                background-color: #0F172A;
                color: #F8FAFC;
                border: 1px solid #334155;
                border-radius: 8px;
                padding: 4px;
            }
            QMenu::item {
                padding: 6px 18px;
                border-radius: 4px;
                font-size: 12px;
            }
            QMenu::item:selected {
                background-color: #0284C7;
                color: white;
            }
        """)

        toggle_act = tray_menu.addAction("⚡ Summon OmniPilot (Ctrl+Space / Alt+Space)")
        toggle_act.triggered.connect(self.toggle_summon)

        train_act = tray_menu.addAction("🎓 Train AI")
        train_act.triggered.connect(self.open_train_center)

        settings_act = tray_menu.addAction("⚙ Preferences")
        settings_act.triggered.connect(self.open_settings)

        tray_menu.addSeparator()

        exit_act = tray_menu.addAction("✕ Exit OmniPilot")
        exit_act.triggered.connect(self.quit_app)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.toggle_summon()

    def toggle_summon(self, hotkey_name: str = ""):
        if self.isVisible() and self.isActiveWindow():
            self.hide()
        else:
            self.show_and_focus()

    def show_and_focus(self):
        self._center_window()
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized | Qt.WindowState.WindowActive)
        self.raise_()
        self.activateWindow()

        try:
            hwnd = int(self.winId())
            if hwnd:
                user32 = ctypes.windll.user32
                kernel32 = ctypes.windll.kernel32

                if user32.IsIconic(hwnd):
                    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                else:
                    user32.ShowWindow(hwnd, 5)  # SW_SHOW

                # AttachThreadInput bypass to guarantee foreground focus on Windows 10/11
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

                user32.SetFocus(hwnd)
        except Exception:
            pass

        self.prompt_input.setFocus()
        self.prompt_input.selectAll()

    def quit_app(self):
        if hasattr(self, 'tray_icon') and self.tray_icon:
            self.tray_icon.hide()
        for worker in list(self._active_workers):
            if worker.isRunning():
                worker.wait(200)
        QApplication.quit()
        os._exit(0)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(2, 2, 2, 2)
        main_layout.setSpacing(0)

        # Outer acrylic styled card
        self.card = QFrame(self)
        self.card.setObjectName("mainCard")
        self.card.setStyleSheet("""
            #mainCard {
                background-color: #0B0F19;
                border: 1.5px solid #0284C7;
                border-radius: 9px;
            }
            #mainCard:hover {
                border: 1.5px solid #38BDF8;
            }
        """)

        # Drop shadow effect
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(16)
        shadow.setColor(QColor(0, 0, 0, 180))
        shadow.setOffset(0, 3)
        self.card.setGraphicsEffect(shadow)

        self.card_layout = QVBoxLayout(self.card)
        self.card_layout.setContentsMargins(7, 2, 7, 2)
        self.card_layout.setSpacing(0)

        # ---------------- TOP ROW: INPUT BAR ----------------
        top_row = QHBoxLayout()
        top_row.setSpacing(4)

        # Glowing Icon
        self.icon_lbl = QLabel("⚡")
        self.icon_lbl.setStyleSheet("font-size: 13px; color: #38BDF8; font-weight: bold;")
        self.icon_lbl.setToolTip("OmniPilot AI • Shortcut: Ctrl+Space or Alt+Space")
        top_row.addWidget(self.icon_lbl)

        # Text Input
        self.prompt_input = QLineEdit()
        self.prompt_input.setObjectName("promptInput")
        self.prompt_input.setPlaceholderText("Ask OmniPilot... (Ctrl+Space)")
        self.prompt_input.setFixedHeight(22)
        self.prompt_input.setMinimumWidth(80)
        self.prompt_input.setStyleSheet("""
            QLineEdit {
                background: transparent;
                border: none;
                color: #F8FAFC;
                font-size: 12px;
                font-family: 'Segoe UI', system-ui, sans-serif;
                selection-background-color: #0284C7;
                selection-color: #FFFFFF;
                padding: 0px;
            }
        """)
        self.prompt_input.returnPressed.connect(self.handle_user_submit)
        top_row.addWidget(self.prompt_input, 1)

        # Submit Button
        self.submit_btn = QPushButton("↵")
        self.submit_btn.setObjectName("submitBtn")
        self.submit_btn.setToolTip("Execute Command (Enter)")
        self.submit_btn.setFixedSize(20, 20)
        self.submit_btn.setStyleSheet("""
            QPushButton {
                background-color: #0284C7;
                color: #FFFFFF;
                border: none;
                border-radius: 4px;
                font-size: 11px;
                font-weight: bold;
                padding: 0px;
            }
            QPushButton:hover {
                background-color: #0369A1;
            }
            QPushButton:pressed {
                background-color: #075985;
            }
            QPushButton:disabled {
                background-color: #1E293B;
                color: #64748B;
            }
        """)
        self.submit_btn.clicked.connect(self.handle_user_submit)
        top_row.addWidget(self.submit_btn)

        # Quick Menu Button (Settings & Training)
        self.menu_btn = QPushButton("⚙")
        self.menu_btn.setObjectName("menuBtn")
        self.menu_btn.setToolTip("Options & Training")
        self.menu_btn.setFixedSize(20, 20)
        self.menu_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #64748B;
                border: none;
                border-radius: 4px;
                font-size: 11px;
                padding: 0px;
            }
            QPushButton:hover {
                background-color: #1E293B;
                color: #38BDF8;
            }
        """)
        self.menu_btn.clicked.connect(self.open_menu)
        top_row.addWidget(self.menu_btn)

        # Close Button
        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("closeBtn")
        self.close_btn.setToolTip("Hide OmniPilot (Esc or Ctrl+Space)")
        self.close_btn.setFixedSize(20, 20)
        self.close_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #64748B;
                border: none;
                border-radius: 4px;
                font-size: 10px;
                font-weight: bold;
                padding: 0px;
            }
            QPushButton:hover {
                background-color: #450A0A;
                color: #EF4444;
            }
        """)
        self.close_btn.clicked.connect(self.hide)
        top_row.addWidget(self.close_btn)

        self.card_layout.addLayout(top_row)

        # ---------------- SECOND ROW: STATUS TOAST ----------------
        self.status_label = QLabel("Ready")
        self.status_label.setFixedHeight(12)
        self.status_label.setStyleSheet("color: #475569; font-size: 9.5px; font-family: 'Segoe UI', sans-serif; padding-left: 1px;")
        self.card_layout.addWidget(self.status_label)

        # ---------------- OPTIONAL EXPANDABLE DRAWER (FOR MULTI-LINE DATA) ----------------
        self.result_card = QFrame()
        self.result_card.setStyleSheet("""
            QFrame {
                background-color: #030712;
                border: 1px solid #1E293B;
                border-radius: 8px;
                padding: 2px;
            }
        """)
        r_layout = QVBoxLayout(self.result_card)
        r_layout.setContentsMargins(6, 6, 6, 6)
        r_layout.setSpacing(4)

        self.result_text = QTextEdit()
        self.result_text.setReadOnly(True)
        self.result_text.setStyleSheet("""
            QTextEdit {
                background: transparent;
                border: none;
                color: #E2E8F0;
                font-family: 'Consolas', 'Segoe UI', monospace;
                font-size: 11px;
                line-height: 1.3;
            }
        """)
        r_layout.addWidget(self.result_text)

        # Drawer action footer
        r_footer = QHBoxLayout()
        r_footer.setSpacing(6)

        self.drawer_info = QLabel("Result")
        self.drawer_info.setStyleSheet("color: #64748B; font-size: 10px;")
        r_footer.addWidget(self.drawer_info)
        r_footer.addStretch()

        self.copy_btn = QPushButton("📋 Copy")
        self.copy_btn.setStyleSheet("""
            QPushButton {
                background-color: #1E293B;
                color: #94A3B8;
                border: 1px solid #334155;
                border-radius: 4px;
                font-size: 10px;
                padding: 2px 6px;
            }
            QPushButton:hover {
                background-color: #334155;
                color: white;
            }
        """)
        self.copy_btn.clicked.connect(self.copy_result_to_clipboard)
        r_footer.addWidget(self.copy_btn)

        self.collapse_btn = QPushButton("▲ Collapse")
        self.collapse_btn.setStyleSheet("""
            QPushButton {
                background-color: #1E293B;
                color: #94A3B8;
                border: 1px solid #334155;
                border-radius: 4px;
                font-size: 10px;
                padding: 2px 6px;
            }
            QPushButton:hover {
                background-color: #334155;
                color: white;
            }
        """)
        self.collapse_btn.clicked.connect(self.collapse_result)
        r_footer.addWidget(self.collapse_btn)

        r_layout.addLayout(r_footer)

        self.result_card.setVisible(False)
        self.card_layout.addWidget(self.result_card)

        main_layout.addWidget(self.card)

        # Set default focus to prompt
        self.prompt_input.setFocus()

    # ---------------- DRAGGING & KEY EVENTS ----------------
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and hasattr(self, '_drag_pos') and self._drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if self.result_card.isVisible():
                self.collapse_result()
            elif self.prompt_input.text():
                self.prompt_input.clear()
            else:
                self.hide()
        else:
            super().keyPressEvent(event)

    # ---------------- EXECUTION LOGIC ----------------
    def _start_worker(self, worker: WorkerThread):
        self._active_workers.add(worker)
        worker.finished.connect(lambda: self._active_workers.discard(worker))
        worker.start()

    def handle_user_submit(self):
        text = self.prompt_input.text().strip()
        if not text:
            return

        lower = text.lower()

        # UI Short-circuits for training & settings
        if lower in ["train", "train ai", "training", "teach", "teach ai", "open train", "macros"]:
            self.prompt_input.clear()
            self.open_train_center()
            self._set_status("✓ Opened Training Center.", color="#34D399")
            return

        if lower in ["settings", "config", "preferences", "gemini key", "api key"]:
            self.prompt_input.clear()
            self.open_settings()
            self._set_status("✓ Opened Settings.", color="#34D399")
            return

        # Regular command execution
        self.prompt_input.clear()
        self.submit_btn.setEnabled(False)
        self._set_status(f"⚙️ Working: '{text}'...", color="#38BDF8")

        # Yield keyboard focus immediately if performing window or tab actions
        if any(w in lower for w in ["tab", "task", "close", "end", "kill", "switch"]):
            self.clearFocus()

        worker = WorkerThread("execute_command", text, self.engine)
        worker.finished_signal.connect(self._on_command_finished)
        self._start_worker(worker)

    def _on_command_finished(self, result: dict):
        self.submit_btn.setEnabled(True)
        msg = result.get("message", "Done.")
        success = result.get("success", True)
        color = "#34D399" if success else "#F87171"

        lines = [l for l in msg.strip().split("\n") if l.strip()]
        if len(lines) > 2 or len(msg) > 130:
            # Multi-line data (system specs, processes, ip, search, or file lists)
            first_line = lines[0] if lines else "Done."
            self._set_status(f"{'✓' if success else '✕'} {first_line}", color=color)
            self.show_multiline_result(msg)
        else:
            # Clean single-line toast
            prefix = "✓ " if success else "✕ "
            self._set_status(f"{prefix}{msg}", color=color)
            self.collapse_result()

    def _set_status(self, text: str, color: str = "#94A3B8"):
        self.status_label.setText(text)
        self.status_label.setStyleSheet(f"color: {color}; font-size: 9.5px; font-family: 'Segoe UI', sans-serif; padding-left: 1px;")
        # Reset toast back to idle after 7 seconds
        QTimer.singleShot(7000, self._reset_status_if_idle)

    def _reset_status_if_idle(self):
        if not self._active_workers and not self.result_card.isVisible():
            self.status_label.setText("Ready")
            self.status_label.setStyleSheet("color: #475569; font-size: 9.5px; font-family: 'Segoe UI', sans-serif; padding-left: 1px;")

    def show_multiline_result(self, text: str):
        from math_formatter import format_to_rich_html, latex_to_unicode
        self._raw_result_text = latex_to_unicode(text)
        rich_html = format_to_rich_html(text)
        self.result_text.setHtml(rich_html)
        self.result_card.setVisible(True)
        self.setFixedHeight(self.EXPANDED_HEIGHT)

    def collapse_result(self):
        self.result_card.setVisible(False)
        self.setFixedHeight(self.COLLAPSED_HEIGHT)

    def copy_result_to_clipboard(self):
        cb = QApplication.clipboard()
        if cb:
            raw = getattr(self, "_raw_result_text", None) or self.result_text.toPlainText()
            cb.setText(raw)
            self._set_status("📋 Copied result to clipboard!", color="#38BDF8")

    # ---------------- MODALS & MENU ----------------
    def open_menu(self):
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: #0F172A;
                color: #F8FAFC;
                border: 1px solid #334155;
                border-radius: 8px;
                padding: 4px;
            }
            QMenu::item {
                padding: 6px 18px;
                border-radius: 4px;
                font-size: 13px;
            }
            QMenu::item:selected {
                background-color: #0284C7;
                color: white;
            }
        """)
        train_act = menu.addAction("🎓 Train AI (Macros & Wi-Fi Vault)")
        train_act.triggered.connect(self.open_train_center)

        settings_act = menu.addAction("⚙️ Preferences (Voice TTS)")
        settings_act.triggered.connect(self.open_settings)

        menu.addSeparator()

        wifi_act = menu.addAction("📶 Scan Nearby Wi-Fi")
        wifi_act.triggered.connect(self.scan_wifi_action)

        menu.addSeparator()

        exit_act = menu.addAction("✕ Exit OmniPilot")
        exit_act.triggered.connect(self.quit_app)

        menu.exec(self.menu_btn.mapToGlobal(QPoint(0, self.menu_btn.height() + 4)))

    def open_train_center(self):
        dlg = TrainDialog(self.engine.memory, self)
        if dlg.exec():
            self.engine.reload_config()
            self._set_status("✓ Training memory updated.", color="#38BDF8")

    def open_settings(self):
        dlg = SettingsDialog(self)
        if dlg.exec():
            self.engine.reload_config()
            self._set_status("✓ Settings saved.", color="#38BDF8")

    def scan_wifi_action(self):
        self._set_status("📶 Scanning Wi-Fi networks...", color="#38BDF8")
        worker = WorkerThread("scan_wifi", None, self.engine)
        worker.finished_signal.connect(self._on_wifi_scan_finished)
        self._start_worker(worker)

    def _on_wifi_scan_finished(self, data: dict):
        networks = data.get("networks", [])
        if not networks:
            self._set_status("No Wi-Fi networks found.", color="#F87171")
            return
        lines = ["Available Wi-Fi Networks:"]
        for net in networks:
            status = "OPEN" if net["is_open"] else net["auth"]
            if net["is_saved"]:
                status += " • SAVED"
            lines.append(f"• {net['ssid']} ({net['signal']}%) [{status}]")
        self.show_multiline_result("\n".join(lines))
        self._set_status(f"Found {len(networks)} Wi-Fi networks.", color="#34D399")

    def closeEvent(self, event):
        # Hide to tray instead of quitting process so hotkeys keep working
        event.ignore()
        self.hide()


def run_gui():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    window = DesktopApp()
    window.show()
    window.raise_()
    window.activateWindow()
    return app.exec()


if __name__ == "__main__":
    sys.exit(run_gui())
