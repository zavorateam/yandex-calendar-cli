# calendar_api.py
import asyncio
import json
import os
import sys
import uuid
import time
import argparse
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
import aiohttp
import websockets
from playwright.async_api import async_playwright

# MCP server
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

# ---------- Конфигурация ----------
CALENDAR_API_URL = "https://calendar.yandex.ru/api/models"
CALENDAR_WS_URL = "wss://push.yandex.ru/v2/subscribe/websocket"
ORIGIN = "https://calendar.yandex.ru"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:151.0) Gecko/20100101 Firefox/151.0"
COOKIE_FILE = ".alice_cookies"
CONFIG_FILE = ".calendar_config"

# ---------- Переводы ----------
TRANSLATIONS = {
    "en": {
        "auth_required": "Authentication required. Opening browser...",
        "auth_success": "Authentication successful. Config saved.",
        "auth_failed": "Authentication failed: {e}",
        "missing_config": "Config file not found. Please authenticate first.",
        "invalid_config": "Config is invalid, re-authenticating...",
        "event_created": "Event created (ID: {id})",
        "event_updated": "Event updated (ID: {id})",
        "event_deleted": "Event deleted (ID: {id})",
    },
    "ru": {
        "auth_required": "Требуется авторизация. Открываю браузер...",
        "auth_success": "Авторизация успешна. Конфиг сохранён.",
        "auth_failed": "Ошибка авторизации: {e}",
        "missing_config": "Файл конфигурации не найден. Сначала авторизуйтесь.",
        "invalid_config": "Конфиг повреждён, повторная авторизация...",
        "event_created": "Событие создано (ID: {id})",
        "event_updated": "Событие обновлено (ID: {id})",
        "event_deleted": "Событие удалено (ID: {id})",
    }
}

class YandexCalendarClient:
    def __init__(self, language="en", config_file=CONFIG_FILE):
        self.lang = language
        self.t = TRANSLATIONS[language]
        self.config_file = config_file
        self.session = None
        self.uid = None
        self.cid = None
        self.ckey = None
        self.cookies = None
        self.timezone = "Europe/Moscow"
        self.locale = "ru"
        self._ws = None

    async def _load_cookies_and_config(self):
        """Загружает или получает параметры Maya (ckey, cid, uid) и куки."""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file) as f:
                    config = json.load(f)
                self.uid = config["uid"]
                self.cid = config["cid"]
                self.ckey = config["ckey"]
                self.cookies = config["cookies"]
                # Проверка актуальности: делаем пробный запрос
                async with aiohttp.ClientSession() as sess:
                    ok = await self._check_auth(sess)
                    if ok:
                        return True
                    else:
                        print(self.t["invalid_config"])
            except Exception:
                pass
        # Получение новых данных через Playwright
        print(self.t["auth_required"])
        return await self._browser_auth()

    async def _check_auth(self, sess):
        """Проверяет, действительны ли текущие ckey и куки."""
        try:
            headers = self._base_headers(self.cookies)
            async with sess.post(
                CALENDAR_API_URL,
                params={"_models": "get-status"},
                json={"models": [{"name": "get-status"}]},
                headers=headers,
            ) as resp:
                return resp.status == 200
        except Exception:
            return False

    def _base_headers(self, cookies: str) -> dict:
        return {
            "Host": "calendar.yandex.ru",
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": "https://calendar.yandex.ru/",
            "x-yandex-maya-uid": str(self.uid),
            "x-yandex-maya-locale": self.locale,
            "x-yandex-maya-cid": self.cid,
            "x-yandex-maya-user-agent": "maya-frontend",
            "x-yandex-maya-ckey": self.ckey,
            "x-yandex-maya-timezone": self.timezone,
            "Content-Type": "application/json",
            "Origin": "https://calendar.yandex.ru",
            "Cookie": cookies,
        }

    async def _browser_auth(self):
        """Запускает браузер, ждёт входа, перехватывает заголовки Maya."""
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)
            context = await browser.new_context()
            page = await context.new_page()
            # Слушаем запросы к api/models, чтобы поймать ckey
            captured_headers = {}
            async def handle_request(request):
                if "/api/models" in request.url:
                    headers = request.headers
                    if "x-yandex-maya-ckey" in headers:
                        captured_headers["ckey"] = headers["x-yandex-maya-ckey"]
                        captured_headers["cid"] = headers["x-yandex-maya-cid"]
                        captured_headers["uid"] = headers["x-yandex-maya-uid"]
            page.on("request", handle_request)

            await page.goto("https://calendar.yandex.ru/", wait_until="domcontentloaded")
            print(">>> Пожалуйста, войдите в аккаунт в открывшемся браузере и нажмите Enter здесь.")
            input()

            # Ждём, пока появится первый запрос к API
            for _ in range(60):
                if captured_headers:
                    break
                await asyncio.sleep(0.5)
            else:
                raise RuntimeError("Could not capture Maya headers.")

            cookies = await context.cookies()
            yandex_cookies = " ".join(f"{c['name']}={c['value']}" for c in cookies if ".yandex.ru" in c["domain"])
            await browser.close()

            self.uid = captured_headers["uid"]
            self.cid = captured_headers["cid"]
            self.ckey = captured_headers["ckey"]
            self.cookies = yandex_cookies
            # Сохраняем в конфиг
            with open(self.config_file, "w") as f:
                json.dump({
                    "uid": self.uid,
                    "cid": self.cid,
                    "ckey": self.ckey,
                    "cookies": self.cookies,
                }, f)
            print(self.t["auth_success"])
            return True

    async def init_session(self):
        """Инициализирует aiohttp сессию с заголовками."""
        await self._load_cookies_and_config()
        self.session = aiohttp.ClientSession(headers=self._base_headers(self.cookies))
        return self.session

    async def close(self):
        if self.session:
            await self.session.close()

    # ---------- Методы API ----------
    async def _request(self, models: List[Dict]) -> Dict:
        if not self.session:
            await self.init_session()
        payload = {"models": models}
        async with self.session.post(
            CALENDAR_API_URL,
            params={"_models": ",".join(m["name"] for m in models)},
            json=payload,
        ) as resp:
            if resp.status != 200:
                raise Exception(f"HTTP {resp.status}: {await resp.text()}")
            data = await resp.json()
            # Проверяем каждую модель на ошибку
            for model in data.get("models", []):
                if model.get("status") != "ok":
                    error_info = model.get("error", "Unknown error")
                    raise Exception(f"API error in '{model.get('name')}': {error_info}")
            return data

    async def get_events(self, layer_ids: List[str], from_date: str, to_date: str) -> List[Dict]:
        """Получить список событий."""
        data = await self._request([{
            "name": "get-events",
            "params": {
                "layerId": layer_ids,
                "limitAttendees": True,
                "from": from_date,
                "to": to_date,
            }
        }])
        events = data["models"][0]["data"]["events"]
        return events

    async def get_event(self, event_id: int, layer_id: str, instance_start_ts: str) -> Dict:
        data = await self._request([{
            "name": "get-event",
            "params": {
                "eventId": event_id,
                "layerId": layer_id,
                "instanceStartTs": instance_start_ts,
                "recurrenceAsOccurrence": False,
                "tz": self.timezone,
            }
        }])
        return data["models"][0]["data"]

    async def create_event(self, name: str, start: str, end: str, is_all_day: bool = False,
                           description: str = "", location: str = "",
                           layer_id: int = 31785750, notifications: List[Dict] = None) -> Dict:
        external_id = f"cli_{uuid.uuid4().hex}@yandex.ru"
        params = {
            "name": name,
            "eventType": "user",
            "description": description,
            "descriptionHtml": description,
            "location": location,
            "locationHtml": location,
            "attendees": [],
            "optionalAttendees": [],
            "attachments": [],
            "availability": "busy",
            "participantsCanInvite": True,
            "isAllDay": is_all_day,
            "participantsCanEdit": False,
            "visibility": "participants",
            "layerId": layer_id,
            "start": start + ("T00:00:00" if is_all_day else ""),
            "end": end + ("T23:59:59" if is_all_day else ""),
            "tz": self.timezone,
            "externalId": external_id,
            "_meta": {
                "instanceStartTs": datetime.now().isoformat(),
                "attendeesCount": 0,
            },
            "eventData": {},
            "marks": {},
            "notifications": notifications or [],
        }
        data = await self._request([{"name": "create-event", "params": params}])
        res = data["models"][0]
        if "data" not in res:
            raise Exception(f"Unexpected response: {res}")
        result = res["data"]
        print(self.t["event_created"].format(id=result.get("showEventId", "?")))
        return result

    async def update_event(self, event_id: int, sequence: int, instance_start_ts: str, **kwargs) -> Dict:
        event = await self.get_event(event_id, str(kwargs.get("layer_id", 31785750)), instance_start_ts)
        params = {**event, **kwargs, "id": event_id, "sequence": sequence}
        data = await self._request([{"name": "update-event", "params": params}])
        res = data["models"][0]["data"]
        print(self.t["event_updated"].format(id=event_id))
        return res

    async def delete_event(self, event_id: int, sequence: int, instance_start_ts: str,
                           layer_id: int = 31785750, apply_to_future: bool = False) -> Dict:
        data = await self._request([{
            "name": "delete-event",
            "params": {
                "id": event_id,
                "sequence": sequence,
                "instanceStartTs": instance_start_ts,
                "layerId": layer_id,
                "applyToFuture": apply_to_future,
            }
        }])
        res = data["models"][0]["data"]
        print(self.t["event_deleted"].format(id=event_id))
        return res

    async def search_locations(self, query: str) -> List[Dict]:
        data = await self._request([{"name": "get-locations", "params": {"part": query}}])
        return data["models"][0]["data"]


# ---------- MCP Server ----------
app = Server("yandex-calendar")

@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="get_events",
            description="Get calendar events for a date range",
            inputSchema={
                "type": "object",
                "properties": {
                    "layer_ids": {"type": "array", "items": {"type": "string"}},
                    "from_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "to_date": {"type": "string", "description": "YYYY-MM-DD"},
                },
                "required": ["layer_ids", "from_date", "to_date"]
            }
        ),
        Tool(
            name="create_event",
            description="Create a new calendar event",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "start": {"type": "string", "description": "ISO datetime or date"},
                    "end": {"type": "string"},
                    "is_all_day": {"type": "boolean"},
                    "description": {"type": "string"},
                    "location": {"type": "string"},
                    "layer_id": {"type": "integer"},
                    "notifications": {"type": "array", "items": {
                        "type": "object", "properties": {
                            "channel": {"type": "string"},
                            "offset": {"type": "string"}
                        }
                    }}
                },
                "required": ["name", "start", "end"]
            }
        ),
        Tool(
            name="delete_event",
            description="Delete an event by ID",
            inputSchema={
                "type": "object",
                "properties": {
                    "event_id": {"type": "integer"},
                    "sequence": {"type": "integer"},
                    "instance_start_ts": {"type": "string"},
                    "layer_id": {"type": "integer"},
                    "apply_to_future": {"type": "boolean"},
                },
                "required": ["event_id", "sequence", "instance_start_ts"]
            }
        ),
        Tool(
            name="search_locations",
            description="Search for location suggestions",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"}
                },
                "required": ["query"]
            }
        ),
    ]

@app.call_tool()
async def call_tool(name: str, arguments: Any) -> list[TextContent]:
    client = YandexCalendarClient()
    await client.init_session()
    try:
        if name == "get_events":
            events = await client.get_events(
                arguments["layer_ids"], arguments["from_date"], arguments["to_date"]
            )
            return [TextContent(type="text", text=json.dumps(events, indent=2, ensure_ascii=False))]
        elif name == "create_event":
            result = await client.create_event(
                arguments["name"], arguments["start"], arguments["end"],
                arguments.get("is_all_day", False),
                arguments.get("description", ""),
                arguments.get("location", ""),
                arguments.get("layer_id", 31785750),
                arguments.get("notifications", [])
            )
            return [TextContent(type="text", text=json.dumps(result, indent=2))]
        elif name == "delete_event":
            result = await client.delete_event(
                arguments["event_id"], arguments["sequence"],
                arguments["instance_start_ts"],
                arguments.get("layer_id", 31785750),
                arguments.get("apply_to_future", False)
            )
            return [TextContent(type="text", text=json.dumps(result, indent=2))]
        elif name == "search_locations":
            locations = await client.search_locations(arguments["query"])
            return [TextContent(type="text", text=json.dumps(locations, indent=2, ensure_ascii=False))]
        else:
            return [TextContent(type="text", text=f"Unknown tool: {name}")]
    except Exception as e:
        return [TextContent(type="text", text=f"Error: {e}")]
    finally:
        await client.close()

async def main_mcp():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())

if __name__ == "__main__":
    asyncio.run(main_mcp())
