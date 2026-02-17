import json
from pathlib import Path


def load_config(path: str = "config/config.json") -> dict:
    config_path = Path(path)

    if not config_path.exists():
        raise FileNotFoundError(
            f"Файл конфига не найден: {config_path.resolve()}\n"
            f"Скопируйте config/config.json.example в config/config.json и заполните."
        )

    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)
