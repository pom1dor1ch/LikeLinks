import json
from pathlib import Path

_config: dict | None = None


def load_config() -> dict:
    global _config
    if _config is not None:
        return _config

    path = Path(__file__).parent / "config.json"
    if not path.exists():
        raise FileNotFoundError(
            f"Файл конфига не найден: {path}\n"
            f"Скопируйте config.json.example в config.json и заполните."
        )

    with open(path, encoding="utf-8") as f:
        _config = json.load(f)

    return _config
