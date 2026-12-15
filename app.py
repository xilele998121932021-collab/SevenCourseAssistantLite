"""Seven Course Assistant Lite desktop entry point."""

import os
import sys
from datetime import datetime
from pathlib import Path
from queue import Empty, Queue
from threading import Event
from urllib.parse import urlsplit

from playwright.sync_api import Error, sync_playwright
from PySide6.QtCore import Qt, QThread, Signal, Slot
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPlainTextEdit, QProgressBar,
    QPushButton, QVBoxLayout, QWidget,
)

from browser_install import find_browser
from course import CourseSession, SessionStop

NAME = "Seven Course Assistant Lite"
COURSE_HOME = "https://i.chaoxing.com/"
PROFILE_ROOT = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "SevenCourseAssistantLite"
NATURAL_BROWSER_FLAGS = [
    "--disable-backgrounding-occluded-windows",
    "--disable-background-timer-throttling",
    "--disable-renderer-backgrounding",
]


def show_course_browser(context, entry=""):
    pages = context.pages
    existing = [page for page in pages if page.url != "about:blank"]
    if not entry and existing:
        existing[-1].bring_to_front()
        return
    page = next((page for page in pages if page.url == "about:blank"), None)
    if page is None:
        page = context.new_page()
    page.bring_to_front()
    page.goto(entry or COURSE_HOME, wait_until="commit", timeout=12000)


class BrowserWorker(QThread):
    state = Signal(str)
    browser_changed = Signal(str)
    playback = Signal(str, str, float, object)
    log = Signal(str)
    notice = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.commands = Queue()
        self.stopped = Event()
        self.closing = Event()

    def run(self):
        context = None
        browser = None
        try:
            with sync_playwright() as playwright:
                try:
                    while not self.closing.is_set():
                        try:
                            command, entry = self.commands.get(timeout=0.2)
                        except Empty:
                            continue
                        if command == "close":
                            break
                        ready = False
                        try:
                            if command == "open":
                                if context is None or not context.pages:
                                    if context is not None:
                                        context.close()
                                        context = None
                                    self.browser_changed.emit("")
                                    browser = find_browser()
                                    if browser is None:
                                        raise SessionStop("未找到 Google Chrome 或 Microsoft Edge。请安装其中一个，再点「打开学习通浏览器」。")
                                    profile = PROFILE_ROOT / browser.profile_name
                                    profile.mkdir(parents=True, exist_ok=True)
                                    context = playwright.chromium.launch_persistent_context(
                                        str(profile), executable_path=browser.executable, headless=False, timeout=12000,
                                        chromium_sandbox=True, no_viewport=True,
                                        ignore_default_args=NATURAL_BROWSER_FLAGS,
                                    )
                                    context.set_default_timeout(2200)
                                    self.browser_changed.emit(browser.name)
                                ready = True
                                show_course_browser(context, entry)
                                self.playback.emit(f"请在 {browser.name} 中选好学校和角色，再打开课程视频", "", 0, None)
                                self.log.emit(f"已打开专用 {browser.name}。可以在网页中手动登录和切换学校或角色。")
                            else:
                                ready = context is not None and bool(context.pages)
                                if not ready:
                                    raise SessionStop("请先打开学习通浏览器。")
                                self.log.emit("助手已启动，等待课程浏览器进入前台。")
                                CourseSession(self.stopped, self.playback.emit, self.log.emit, follow_directory=entry).run(context)
                                if self.stopped.is_set():
                                    self.notice.emit("已手动停止。")
                        except SessionStop as exc:
                            self.notice.emit("已手动停止。" if self.stopped.is_set() else str(exc))
                        except (Error, OSError) as exc:
                            if self.stopped.is_set() and command == "start":
                                message = "已手动停止。"
                            elif command == "open" and not ready:
                                browser_name = browser.name if browser else "浏览器"
                                message = f"无法启动专用 {browser_name}。请关闭其他助手实例后重试。"
                            elif command == "open":
                                message = "无法打开入口，请检查链接或在专用浏览器地址栏中手动打开。"
                            else:
                                message = f"浏览器或页面发生错误（{type(exc).__name__}），请在浏览器中检查。"
                            self.notice.emit(message)
                        except Exception as exc:
                            self.notice.emit(f"助手发生错误（{type(exc).__name__}），请重新打开应用。")
                        if not self.closing.is_set():
                            has_pages = bool(context and context.pages)
                            if not has_pages:
                                self.browser_changed.emit("")
                            self.state.emit("ready" if ready and has_pages else "idle")
                finally:
                    if context is not None:
                        try:
                            context.close()
                        except Error:
                            pass
        except Exception:
            self.notice.emit("无法初始化浏览器组件，请按安装说明检查依赖。")
            self.state.emit("unavailable")


def clock(seconds):
    minutes, second = divmod(max(0, int(seconds)), 60)
    hours, minute = divmod(minutes, 60)
    return f"{hours:d}:{minute:02d}:{second:02d}" if hours else f"{minute:02d}:{second:02d}"


def card(layout, name="card", stretch=0):
    frame = QFrame()
    frame.setObjectName(name)
    body = QVBoxLayout(frame)
    body.setContentsMargins(19, 15, 19, 15)
    body.setSpacing(9)
    layout.addWidget(frame, stretch)
    return body


def label(text, name):
    widget = QLabel(text)
    widget.setObjectName(name)
    return widget


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(NAME)
        self.resize(720, 690)
        self.setMinimumSize(540, 615)
        self.worker = BrowserWorker(self)
        self.worker.state.connect(self.set_state)
        self.worker.browser_changed.connect(self.show_browser)
        self.worker.playback.connect(self.show_playback)
        self.worker.log.connect(self.append_log)
        self.worker.notice.connect(self.show_stop)
        self.worker.finished.connect(self.worker_finished)

        panel = QWidget()
        panel.setObjectName("workspace")
        self.setCentralWidget(panel)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        header = card(layout, "hero")
        heading = QHBoxLayout()
        heading.addWidget(label("学习通课程助手", "heading"), 1)
        self.browser_badge = label("浏览器未打开", "browserBadge")
        self.browser_badge.setTextFormat(Qt.TextFormat.PlainText)
        heading.addWidget(self.browser_badge)
        header.addLayout(heading)
        guide = label("在专用浏览器打开课程视频，再回来点「开始播放」。", "heroGuide")
        guide.setWordWrap(True)
        header.addWidget(guide)

        entry_card = card(layout)
        entry_card.addWidget(label("课程入口", "section"))
        entry_label = label("学校链接（可选）", "muted")
        entry_card.addWidget(entry_label)
        entry_row = QHBoxLayout()
        self.entry = QLineEdit()
        self.entry.setPlaceholderText("粘贴学校的 HTTPS 登录或课程链接")
        entry_label.setBuddy(self.entry)
        self.open_button = QPushButton("打开学习通浏览器")
        self.open_button.clicked.connect(self.open_browser)
        self.entry.returnPressed.connect(self.open_browser)
        entry_row.addWidget(self.entry, 1)
        entry_row.addWidget(self.open_button)
        entry_card.addLayout(entry_row)
        entry_card.addWidget(label("自动查找浏览器，优先 Chrome，其次 Edge。", "muted"))

        playback_card = card(layout)
        playback_card.addWidget(label("播放控制", "section"))
        self.video = label("尚未识别到视频", "videoTitle")
        self.video.setTextFormat(Qt.TextFormat.PlainText)
        self.video.setWordWrap(True)
        playback_card.addWidget(self.video)
        self.status = label("等待打开学习通浏览器", "muted")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        playback_card.addWidget(self.status)
        progress_row = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setAccessibleName("视频播放进度")
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)
        self.progress.setFixedHeight(8)
        self.playback_time = label("— / —", "time")
        self.playback_time.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.playback_time.setMinimumWidth(107)
        progress_row.addWidget(self.progress, 1)
        progress_row.addWidget(self.playback_time)
        playback_card.addLayout(progress_row)

        actions = QHBoxLayout()
        self.start_button = QPushButton("开始播放")
        self.start_button.setObjectName("primary")
        self.stop_button = QPushButton("停止助手")
        self.start_button.clicked.connect(self.start_session)
        self.stop_button.clicked.connect(self.stop_session)
        self.follow_directory = QCheckBox("同章自动续播")
        self.follow_directory.setToolTip("视频自然播完后进入同章下一节，碰到测验或找不到视频时停止。")
        actions.addWidget(self.follow_directory, 1)
        actions.addWidget(self.stop_button)
        actions.addWidget(self.start_button)
        playback_card.addLayout(actions)

        log_card = card(layout, stretch=1)
        log_heading = QHBoxLayout()
        log_heading.addWidget(label("事件日志", "section"), 1)
        self.copy_button = QPushButton("复制日志")
        self.copy_button.setObjectName("copyLog")
        self.copy_button.setEnabled(False)
        self.copy_button.clicked.connect(self.copy_logs)
        log_heading.addWidget(self.copy_button)
        log_card.addLayout(log_heading)
        self.events = QPlainTextEdit(readOnly=True)
        self.events.setMaximumBlockCount(250)
        self.events.setAccessibleName("事件日志")
        self.events.setPlaceholderText("浏览器启动、播放进度变化和停止原因会显示在这里。")
        log_card.addWidget(self.events, 1)
        self.setStyleSheet("""
            QWidget { color: #182D32; font-family: 'Microsoft YaHei UI', 'Segoe UI'; font-size: 14px; }
            QWidget#workspace { background: #EDF3F1; }
            QFrame#hero { background: #17383C; border-radius: 13px; }
            QFrame#card { background: #FFFFFF; border: 1px solid #D6E3DF; border-radius: 12px; }
            QLabel#heading { color: #FFFFFF; font-size: 26px; font-weight: 700; }
            QLabel#heroGuide { color: #C2D8D4; font-size: 13px; }
            QLabel#browserBadge { background: #234A4D; color: #D5EFE8;
                                  padding: 5px 10px; border-radius: 10px; font-size: 12px; }
            QLabel#section, QLabel#videoTitle { font-weight: 700; }
            QLabel#section { font-size: 17px; }
            QLabel#videoTitle { font-size: 15px; }
            QLabel#muted, QLabel#time { color: #4E6666; font-size: 13px; }
            QLabel#time { font-family: 'Cascadia Mono', Consolas; }
            QPushButton, QLineEdit { border: 1px solid #B8CECA; border-radius: 7px; padding: 7px 12px; }
            QPushButton { background: #F8FBFA; color: #1D4A49; font-weight: 600; }
            QPushButton:hover { background: #E8F5F1; }
            QPushButton#primary { color: #FFFFFF; background: #087565; border-color: #087565; }
            QPushButton#primary:hover { background: #076353; border-color: #076353; }
            QPushButton#copyLog { font-size: 12px; padding: 4px 8px; }
            QPushButton:disabled, QPushButton#primary:disabled { background: #EDF2F0; color: #637778; border-color: #DAE4E1; }
            QLineEdit { background: #FAFCFB; }
            QLineEdit:focus, QPushButton:focus, QPlainTextEdit:focus { border-color: #087565; }
            QCheckBox { spacing: 7px; color: #365455; font-size: 13px; }
            QCheckBox:disabled { color: #677C7A; }
            QProgressBar { background: #E4EFEB; border: 0; border-radius: 4px; }
            QProgressBar::chunk { background: #168675; border-radius: 4px; }
            QPlainTextEdit { background: #F3F8F6; border: 1px solid #DCE8E4; border-radius: 7px;
                             padding: 8px; font-size: 13px; selection-background-color: #146B5F; }
        """)
        self.set_state("idle")
        self.worker.start()

    @Slot(str)
    def set_state(self, state):
        self.open_button.setEnabled(state in {"idle", "ready"})
        self.entry.setEnabled(state in {"idle", "ready"})
        self.follow_directory.setEnabled(state in {"idle", "ready"})
        self.start_button.setEnabled(state == "ready")
        self.stop_button.setEnabled(state == "running")

    def open_browser(self):
        if not self.open_button.isEnabled():
            return
        entry = self.entry.text().strip()
        if entry:
            try:
                parts = urlsplit(entry)
                valid = parts.scheme == "https" and bool(parts.hostname) and not parts.username and not parts.password
            except ValueError:
                valid = False
            if not valid:
                self.status.setText("请输入学校提供的完整 HTTPS 链接，或留空打开现有浏览器。")
                return
            self.entry.clear()
        self.set_state("busy")
        self.status.setText("正在打开专用浏览器…")
        self.worker.stopped.clear()
        self.worker.commands.put(("open", entry))

    def start_session(self):
        self.set_state("running")
        self.status.setText("等待切回课程浏览器…")
        self.worker.stopped.clear()
        self.worker.commands.put(("start", self.follow_directory.isChecked()))

    def stop_session(self):
        self.set_state("busy")
        self.status.setText("正在停止助手…")
        self.worker.stopped.set()

    @Slot(str)
    def show_browser(self, browser):
        self.browser_badge.setText(browser or "浏览器未打开")

    @Slot(str, str, float, object)
    def show_playback(self, status, title, time, duration):
        self.video.setText(title or "尚未识别到视频")
        self.status.setText(status)
        self.progress.setValue(min(1000, int(1000 * time / duration)) if duration else 0)
        self.playback_time.setText(f"{clock(time)} / {clock(duration)}" if duration else "— / —")

    @Slot(str)
    def append_log(self, text):
        self.events.appendPlainText(f"{datetime.now():%H:%M:%S}  {text}")
        self.copy_button.setEnabled(True)

    def copy_logs(self):
        QApplication.clipboard().setText(self.events.toPlainText())

    @Slot(str)
    def show_stop(self, text):
        if not self.worker.closing.is_set():
            self.status.setText(text)
            self.append_log(text)
            QApplication.alert(self, 5000)

    @Slot()
    def worker_finished(self):
        if self.worker.closing.is_set():
            self.close()

    def closeEvent(self, event):
        if self.worker.isRunning():
            self.set_state("busy")
            self.status.setText("正在关闭专用浏览器…")
            self.worker.stopped.set()
            self.worker.closing.set()
            self.worker.commands.put(("close", ""))
            event.ignore()
        else:
            event.accept()


def resource_path(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(NAME)
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SevenCourseAssistantLite")
        except Exception:
            pass
    icon = resource_path("icon.ico")
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
