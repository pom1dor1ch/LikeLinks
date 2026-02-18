import asyncio

from qasync import asyncSlot
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLineEdit, QLabel, QFrame,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont

from adspower.client import AdsPowerClient
from browser.browser_manager import BrowserManager
from parsing.like_interceptor import attach_to_browser
from utils.logger import log_info, log_error, log_exception


class MainWindow(QWidget):
    def __init__(self, config: dict):
        super().__init__()
        self._config = config
        self.worker_task = None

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

        # Stop button
        stop_row = QHBoxLayout()
        stop_row.addStretch()
        self.stop_button = QPushButton("Стоп")
        self.stop_button.setFixedSize(88, 30)
        stop_row.addWidget(self.stop_button)
        stats_layout.addLayout(stop_row)

        self.stats_widget.setLayout(stats_layout)
        root.addWidget(self.stats_widget)

        self.setLayout(root)

        self.start_button.clicked.connect(self.on_start_clicked)
        self.stop_button.clicked.connect(self.on_stop_clicked)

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
        self._show_stats(True)

        self.worker_task = asyncio.create_task(self.background_worker(profile_name))

    def on_stop_clicked(self):
        if self.worker_task and not self.worker_task.done():
            self.worker_task.cancel()
            asyncio.create_task(self._silent_cancel(self.worker_task))
        self.worker_task = None
        self._reset_counts()
        self._show_stats(False)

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

            async def on_post_result(status: str, is_priority: bool) -> None:
                nonlocal links, prio
                if status == "created":
                    links += 1
                    if is_priority:
                        prio += 1
                elif status == "updated":
                    # уже посчитан как ссылка (лайк), только повышен приоритет
                    prio += 1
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
