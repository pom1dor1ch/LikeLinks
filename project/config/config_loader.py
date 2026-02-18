import json
import sys
from pathlib import Path


def load_config(path: str = "config/config.json") -> dict:
    if getattr(sys, "frozen", False):
        # Frozen exe: config is extracted to sys._MEIPASS (temp dir for --onefile,
        # _internal/ subdir for --onedir). Both cases work the same way.
        base = Path(sys._MEIPASS)
    else:
        # Development: project root (parent of the config/ package)
        base = Path(__file__).parent.parent

    config_path = base / path

    if not config_path.exists():
        raise FileNotFoundError(
            f"Файл конфига не найден: {config_path}\n"
            f"Скопируйте config/config.json.example в config/config.json и заполните."
        )

    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)
