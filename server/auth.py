from fastapi import Header, HTTPException
from config import load_config


async def require_api_key(x_api_key: str = Header(..., alias="X-API-Key")) -> None:
    expected = load_config()["api_key"]
    if x_api_key != expected:
        raise HTTPException(status_code=401, detail="Неверный API ключ")
