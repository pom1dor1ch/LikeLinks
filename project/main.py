import sys
import asyncio
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from PySide6.QtWidgets import QApplication
from qasync import QEventLoop

from utils.logger import setup_logger
from config.config_loader import load_config
from gui import MainWindow


def main():
    setup_logger()
    config = load_config("config/config.json")

    app = QApplication(sys.argv)
    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)

    win = MainWindow(config)
    win.show()

    with loop:
        try:
            loop.run_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
