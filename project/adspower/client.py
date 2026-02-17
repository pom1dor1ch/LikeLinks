import time
import requests
from dataclasses import dataclass
from utils.logger import log_info, log_error


@dataclass
class AdsPowerProfile:
    user_id: str
    name: str
    group_name: str


class AdsPowerClient:
    def __init__(self, local_port: int):
        self.local_port = local_port
        self.base_url = f"http://127.0.0.1:{local_port}/api/v1"

    def _fetch_all_profiles(self) -> list[dict] | None:
        """
        Собирает все профили из AdsPower, проходя по всем страницам.
        Возвращает список профилей или None при ошибке.
        """
        page_size = 100
        page = 1
        all_profiles = []

        while True:
            response = requests.get(
                f"{self.base_url}/user/list",
                params={"page": page, "page_size": page_size},
                timeout=10
            ).json()

            if response["code"] != 0:
                log_error(f"AdsPower API ошибка (страница {page}): {response.get('msg', 'Unknown error')}")
                return None

            data = response.get("data", {})
            profiles = data.get("list", [])
            all_profiles.extend(profiles)

            log_info(f"Загружено профилей: {len(all_profiles)} (страница {page})")

            # Если вернули меньше page_size — это последняя страница
            if len(profiles) < page_size:
                break

            page += 1
            time.sleep(1)  # AdsPower: не более 1 запроса в секунду

        return all_profiles

    def find_profile_by_name(self, name: str) -> AdsPowerProfile | None:
        """
        Ищет профиль по точному имени, перебирая все страницы AdsPower API.
        Возвращает AdsPowerProfile или None если не найден.
        """
        try:
            all_profiles = self._fetch_all_profiles()
            if all_profiles is None:
                return None

            for profile in all_profiles:
                if profile.get("name") == name:
                    return AdsPowerProfile(
                        user_id=profile["user_id"],
                        name=profile["name"],
                        group_name=profile.get("group_name", ""),
                    )

            log_error(f"Профиль с именем '{name}' не найден среди {len(all_profiles)} профилей")
            return None

        except requests.exceptions.ConnectionError:
            log_error(
                f"Не удалось подключиться к AdsPower на порту {self.local_port}. "
                f"Убедитесь, что AdsPower запущен."
            )
            return None
        except Exception as e:
            log_error(f"Ошибка при поиске профиля в AdsPower: {e}")
            return None

    def start_browser(self, user_id: str) -> dict | None:
        """
        Запускает браузер профиля через AdsPower API.
        Возвращает данные ответа (включая debug_port) или None при ошибке.
        """
        try:
            response = requests.get(
                f"{self.base_url}/browser/start",
                params={
                    "user_id": user_id,
                    "launch_args": '["--window-size=1920,1030", "--window-position=0,0"]'
                },
                timeout=30
            ).json()

            if response["code"] != 0:
                log_error(f"AdsPower не смог запустить браузер: {response.get('msg', 'Unknown error')}")
                return None

            return response["data"]

        except requests.exceptions.ConnectionError:
            log_error(
                f"Не удалось подключиться к AdsPower на порту {self.local_port}. "
                f"Убедитесь, что AdsPower запущен."
            )
            return None
        except Exception as e:
            log_error(f"Ошибка при запуске браузера: {e}")
            return None

    def stop_browser(self, user_id: str) -> bool:
        """
        Останавливает браузер профиля через AdsPower API.
        Возвращает True при успехе.
        """
        try:
            response = requests.get(
                f"{self.base_url}/browser/stop",
                params={"user_id": user_id},
                timeout=15
            ).json()

            if response["code"] != 0:
                log_error(f"AdsPower не смог остановить браузер: {response.get('msg', 'Unknown error')}")
                return False

            return True

        except Exception as e:
            log_error(f"Ошибка при остановке браузера: {e}")
            return False
