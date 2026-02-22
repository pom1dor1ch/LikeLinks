import asyncio
from datetime import datetime

from qasync import asyncSlot
from PySide6.QtWidgets import (
    QApplication,
    QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLineEdit, QLabel, QFrame,
    QDialog, QListWidget, QListWidgetItem, QAbstractItemView,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont

from adspower.client import AdsPowerClient
from browser.browser_manager import BrowserManager
from parsing.like_interceptor import attach_to_browser
from utils.logger import log_info, log_error, log_exception


# ─── Links dialog ─────────────────────────────────────────────────────────────

class LinksDialog(QDialog):
    """Shows collected links sorted by post creation time (newest first)."""

    def __init__(self, posts: list[tuple[str, int, bool]], parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Ссылки ({len(posts)})")
        self.resize(620, 420)

        layout = QVBoxLayout()
        layout.setSpacing(8)
        layout.setContentsMargins(12, 12, 12, 12)

        self.list_widget = QListWidget()
        self.list_widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list_widget.setFont(QFont("Courier New", 9))

        for url, created_at_ms, is_priority in sorted(posts, key=lambda x: -x[1]):
            dt = datetime.fromtimestamp(created_at_ms / 1000)
            time_str = dt.strftime("%d.%m  %H:%M")
            prefix = "★  " if is_priority else "      "
            self.list_widget.addItem(QListWidgetItem(f"{prefix}{url}    ({time_str})"))

        layout.addWidget(self.list_widget)

        btn_row = QHBoxLayout()
        lbl_hint = QLabel("Двойной клик — скопировать ссылку")
        lbl_hint.setStyleSheet("color: #888; font-size: 11px;")
        self.copy_all_btn = QPushButton("Копировать все")
        self.copy_all_btn.setFixedWidth(130)
        btn_row.addWidget(lbl_hint)
        btn_row.addStretch()
        btn_row.addWidget(self.copy_all_btn)
        layout.addLayout(btn_row)

        self.setLayout(layout)

        self.list_widget.itemDoubleClicked.connect(self._copy_item)
        self.copy_all_btn.clicked.connect(self._copy_all)

    def _copy_item(self, item: QListWidgetItem):
        url = item.text().split("    ")[0].strip().lstrip("★").strip()
        QApplication.clipboard().setText(url)

    def _copy_all(self):
        lines = [
            self.list_widget.item(i).text().split("    ")[0].strip().lstrip("★").strip()
            for i in range(self.list_widget.count())
        ]
        QApplication.clipboard().setText("\n".join(lines))


# ─── Main window ──────────────────────────────────────────────────────────────

class MainWindow(QWidget):
    def __init__(self, config: dict):
        super().__init__()
        self._config = config
        self.worker_task = None
        self._posts: list[tuple[str, int, bool]] = []  # (url, created_at_ms, is_priority)

        self.setWindowTitle("LikeLinks")
        self.setMinimumWidth(340)

        root = QVBoxLayout()
        root.setSpacing(10)
        root.setContentsMargins(16, 16, 16, 16)

        # ─── Input row ────────────────────────────────────────────────
        input_row = QHBoxLayout()
        input_row.setSpacing(8)

        self.profile_input = QLineEdit()
        self.profile_input.setPlaceholderText("Имя профиля AdsPower")
        self.profile_input.setFixedHeight(34)

        self.start_button = QPushButton("Запуск")
        self.start_button.setFixedSize(88, 34)

        input_row.addWidget(self.profile_input)
        input_row.addWidget(self.start_button)
        root.addLayout(input_row)

        # ─── Stats section (hidden until session starts) ───────────────
        self.stats_widget = QWidget()
        self.stats_widget.setVisible(False)

        stats_layout = QVBoxLayout()
        stats_layout.setContentsMargins(0, 4, 0, 0)
        stats_layout.setSpacing(8)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("color: #555;")
        stats_layout.addWidget(sep)

        lbl_font = QFont()
        lbl_font.setPointSize(12)

        val_font = QFont()
        val_font.setPointSize(12)
        val_font.setBold(True)

        # Ссылок
        links_row = QHBoxLayout()
        lbl_links = QLabel("Ссылок:")
        lbl_links.setFont(lbl_font)
        self.val_links = QLabel("0")
        self.val_links.setFont(val_font)
        self.val_links.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        links_row.addWidget(lbl_links)
        links_row.addStretch()
        links_row.addWidget(self.val_links)
        stats_layout.addLayout(links_row)

        # Приоритетные
        prio_row = QHBoxLayout()
        lbl_prio = QLabel("Приоритетные:")
        lbl_prio.setFont(lbl_font)
        self.val_prio = QLabel("0")
        self.val_prio.setFont(val_font)
        self.val_prio.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        prio_row.addWidget(lbl_prio)
        prio_row.addStretch()
        prio_row.addWidget(self.val_prio)
        stats_layout.addLayout(prio_row)

        # Buttons row: [Ссылки] ··· [Стоп]
        btn_row = QHBoxLayout()
        self.links_button = QPushButton("Ссылки")
        self.links_button.setFixedSize(88, 30)
        self.stop_button = QPushButton("Стоп")
        self.stop_button.setFixedSize(88, 30)
        btn_row.addWidget(self.links_button)
        btn_row.addStretch()
        btn_row.addWidget(self.stop_button)
        stats_layout.addLayout(btn_row)

        self.stats_widget.setLayout(stats_layout)
        root.addWidget(self.stats_widget)

        self.setLayout(root)

        self.start_button.clicked.connect(self.on_start_clicked)
        self.stop_button.clicked.connect(self.on_stop_clicked)
        self.links_button.clicked.connect(self.on_links_clicked)

    # ─── Helpers ──────────────────────────────────────────────────────

    def _reset_counts(self):
        self.val_links.setText("0")
        self.val_prio.setText("0")

    def _show_stats(self, visible: bool):
        self.stats_widget.setVisible(visible)
        self.adjustSize()

    async def _cancel_worker(self):
        if self.worker_task and not self.worker_task.done():
            self.worker_task.cancel()
            try:
                await self.worker_task
            except asyncio.CancelledError:
                pass
        self.worker_task = None

    # ─── Slots ────────────────────────────────────────────────────────

    @asyncSlot()
    async def on_start_clicked(self):
        profile_name = self.profile_input.text().strip()
        if not profile_name:
            self.profile_input.setPlaceholderText("Нужно ввести имя профиля!")
            return

        await self._cancel_worker()
        self._reset_counts()
        self._posts.clear()
        self._show_stats(True)

        self.worker_task = asyncio.create_task(self.background_worker(profile_name))

    def on_stop_clicked(self):
        if self.worker_task and not self.worker_task.done():
            self.worker_task.cancel()
            asyncio.create_task(self._silent_cancel(self.worker_task))
        self.worker_task = None
        self._reset_counts()
        self._posts.clear()
        self._show_stats(False)

    def on_links_clicked(self):
        LinksDialog(self._posts, parent=self).exec()

    @staticmethod
    async def _silent_cancel(task):
        try:
            await task
        except asyncio.CancelledError:
            pass

    # ─── Worker ───────────────────────────────────────────────────────

    async def background_worker(self, profile_name: str):
        links = 0
        prio = 0

        try:
            client = AdsPowerClient(local_port=self._config["local_port"])

            log_info(f"Поиск профиля '{profile_name}'...")
            profile = client.find_profile_by_name(profile_name)

            if profile is None:
                log_error(f"Профиль '{profile_name}' не найден.")
                self._show_stats(False)
                return

            log_info(f"Профиль найден: {profile.name} (id={profile.user_id})")

            async def on_post_result(
                status: str, post_url: str, created_at_ms: int, is_priority: bool
            ) -> None:
                nonlocal links, prio
                if status == "created":
                    links += 1
                    if is_priority:
                        prio += 1
                    self._posts.append((post_url, created_at_ms, is_priority))
                elif status == "updated":
                    prio += 1
                    for i, (url, ts, _) in enumerate(self._posts):
                        if url == post_url:
                            self._posts[i] = (url, ts, True)
                            break
                self.val_links.setText(str(links))
                self.val_prio.setText(str(prio))

            async with BrowserManager(client, profile) as bm:
                log_info(f"Браузер готов. Contexts: {len(bm.browser.contexts)}")
                await attach_to_browser(bm.browser, self._config, on_post_added=on_post_result)
                log_info("Перехватчики активны. Ожидание лайков/репостов...")
                await asyncio.Event().wait()

        except asyncio.CancelledError:
            log_info("Сессия остановлена.")
            raise

        except Exception:
            log_exception("background_worker")
            self._show_stats(False)

    # ─── Close ────────────────────────────────────────────────────────

    def closeEvent(self, event):
        if self.worker_task and not self.worker_task.done():
            self.worker_task.cancel()
        event.accept()
