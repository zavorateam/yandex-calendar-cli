#!/bin/env python
import asyncio
import json
import os
import uuid
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
import aiohttp
from playwright.async_api import async_playwright

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

# ---------- Конфигурация ----------
CALENDAR_API_URL = "https://calendar.yandex.ru/api/models"
ORIGIN = "https://calendar.yandex.ru"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:151.0) Gecko/20100101 Firefox/151.0"
CONFIG_FILE = ".calendar_config"

# ---------- Таблица меток (цветов) ----------
MARK_COLORS = {
    None: "Без цвета (по умолчанию)",
    49676717: "Синий (#3b82f6)",
    49676718: "Голубой (#0ea5e9)",
    49676719: "Зелёный (#22c55e)",
    49676720: "Салатовый (#84cc16)",
    49676721: "Оранжевый (#f5800b)",
    49676722: "Жёлтый (#ffc107)",
    49676723: "Красный (#ef4444)",
    49676724: "Розовый (#ec48be)",
    49676725: "Фиолетовый (#8b5cf6)",
    49676726: "Серый (#b5b7c0)",
    49676727: "Оливковый (#969d40)",
    49676728: "Малиновый (#f80f51)",
    49676729: "Бирюзовый (#068b73)",
    49676730: "Тёмно-синий (#3146ff)",
}

# ---------- Переводы ----------
TRANSLATIONS = {
    "en": {
        "auth_required": "Authentication required. Opening browser...",
        "auth_success": "Authentication successful. Config saved.",
        "auth_failed": "Authentication failed: {e}",
        "invalid_config": "Config is invalid, re-authenticating...",
        "event_created": "Event created (ID: {id})",
        "event_updated": "Event updated (ID: {id})",
        "event_deleted": "Event deleted (ID: {id})",
    },
    "ru": {
        "auth_required": "Требуется авторизация. Открываю браузер...",
        "auth_success": "Авторизация успешна. Конфиг сохранён.",
        "auth_failed": "Ошибка авторизации: {e}",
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

    async def _load_cookies_and_config(self):
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file) as f:
                    config = json.load(f)
                self.uid = config["uid"]
                self.cid = config["cid"]
                self.ckey = config["ckey"]
                self.cookies = config["cookies"]
                async with aiohttp.ClientSession() as sess:
                    ok = await self._check_auth(sess)
                    if ok:
                        return True
                    else:
                        print(self.t["invalid_config"])
            except Exception:
                pass
        print(self.t["auth_required"])
        return await self._browser_auth()

    async def _check_auth(self, sess):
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
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)
            context = await browser.new_context()
            page = await context.new_page()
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
            with open(self.config_file, "w") as f:
                json.dump({
                    "uid": self.uid, "cid": self.cid,
                    "ckey": self.ckey, "cookies": self.cookies,
                }, f)
            print(self.t["auth_success"])
            return True

    async def init_session(self):
        await self._load_cookies_and_config()
        self.session = aiohttp.ClientSession(headers=self._base_headers(self.cookies))
        return self.session

    async def close(self):
        if self.session:
            await self.session.close()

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
            for model in data.get("models", []):
                if model.get("status") != "ok":
                    raise Exception(f"API error in '{model.get('name')}': {model.get('error', 'Unknown error')}")
                if isinstance(model.get("data"), dict) and model["data"].get("status") == "error":
                    raise Exception(f"API error in '{model.get('name')}': {model['data'].get('error', 'Unknown error')}")
            return data

    async def get_events(self, layer_ids: List[str], from_date: str, to_date: str) -> List[Dict]:
        data = await self._request([{
            "name": "get-events",
            "params": {
                "layerId": layer_ids,
                "limitAttendees": True,
                "from": from_date,
                "to": to_date,
            }
        }])
        return data["models"][0]["data"].get("events", [])

    async def get_event(self, event_id: int, layer_id: str, instance_start_ts: Optional[str] = None) -> Dict:
        params = {
            "eventId": event_id,
            "layerId": layer_id,
            "recurrenceAsOccurrence": False,
            "tz": self.timezone,
        }
        if instance_start_ts:
            params["instanceStartTs"] = instance_start_ts
        data = await self._request([{"name": "get-event", "params": params}])
        return data["models"][0]["data"]

    async def create_event(
        self, name: str, start: str, end: str, is_all_day: bool = False,
        description: str = "", location: str = "", layer_id: int = 31785750,
        notifications: List[Dict] = None, mark_id: Optional[int] = None,
    ) -> Dict:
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
            "start": start,
            "end": end,
            "tz": self.timezone,
            "externalId": external_id,
            "_meta": {"instanceStartTs": datetime.now().isoformat(), "attendeesCount": 0},
            "eventData": {},
            "marks": {"default": {"id": mark_id} if mark_id is not None else {}},
            "notifications": notifications or [],
        }
        data = await self._request([{"name": "create-event", "params": params}])
        res = data["models"][0]["data"]
        print(self.t["event_created"].format(id=res.get("showEventId", "?")))
        return res

    async def update_event(
        self, event_id: int, sequence: int, instance_start_ts: Optional[str] = None,
        **kwargs
    ) -> Dict:
        """
        Обновляет событие. Принимает параметры, идентичные create_event, плюс id/sequence.
        НЕ отправляет лишних полей из get-event, чтобы избежать 504.
        """
        layer_id = kwargs.get("layer_id", 31785750)
        # Получаем актуальные externalId и instanceStartTs (UTC)
        current = await self.get_event(event_id, str(layer_id), instance_start_ts)
        external_id = current["externalId"]
        # instanceStartTs для _meta берём из текущего события (UTC)
        meta_instance_ts = current.get("instanceStartTs", "")

        # Собираем минимально необходимый объект params
        params = {
            "name": kwargs.get("name", current.get("name", "")),
            "eventType": "user",
            "description": kwargs.get("description", current.get("description", "")),
            "descriptionHtml": kwargs.get("description", current.get("description", "")),
            "location": kwargs.get("location", current.get("location", "")),
            "locationHtml": kwargs.get("location", current.get("location", "")),
            "attendees": [],
            "optionalAttendees": [],
            "attachments": [],
            "availability": "busy",
            "participantsCanInvite": True,
            "tz": self.timezone,
            "id": event_id,
            "externalId": external_id,
            "sequence": sequence,
            "eventData": {},
            "start": kwargs.get("start", current.get("startTs")),
            "end": kwargs.get("end", current.get("endTs")),
            "isAllDay": kwargs.get("is_all_day", current.get("isAllDay", False)),
            "layerId": layer_id,
            "tags": [],
            "participantsCanEdit": False,
            "visibility": "participants",
            "userFromTheSameOrganization": False,
            "conferenceUrl": "",
            "_meta": {
                "instanceStartTs": meta_instance_ts,
                "attendeesCount": 0,
            },
            "marks": {},
            "notifications": kwargs.get("notifications", current.get("notifications", [])),
            "extraQuery": {"layerId": layer_id},
        }
        # Обработка цвета (marks)
        mark_id = kwargs.get("mark_id")
        if mark_id is not None:
            params["marks"] = {"default": {"id": mark_id}, "instances": {}}
        else:
            params["marks"] = {"instances": {}}

        # Приводим start/end к строке (на случай, если они пришли как datetime)
        params["start"] = str(params["start"])
        params["end"] = str(params["end"])
        if not isinstance(params["isAllDay"], bool):
            params["isAllDay"] = bool(params["isAllDay"])

        data = await self._request([{"name": "update-event", "params": params}])
        res = data["models"][0]["data"]
        print(self.t["event_updated"].format(id=event_id))
        return res

    async def delete_event(
        self, event_id: int, sequence: int, instance_start_ts: str,
        layer_id: int = 31785750, apply_to_future: bool = False
    ) -> Dict:
        data = await self._request([{
            "name": "delete-event",
            "params": {
                "id": event_id, "sequence": sequence,
                "instanceStartTs": instance_start_ts,
                "layerId": layer_id, "applyToFuture": apply_to_future,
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
                    }},
                    "mark_id": {"type": "integer", "description": f"Color mark ID. Available: {MARK_COLORS}"}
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
                "properties": {"query": {"type": "string"}},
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
            events = await client.get_events(arguments["layer_ids"], arguments["from_date"], arguments["to_date"])
            return [TextContent(type="text", text=json.dumps(events, indent=2, ensure_ascii=False))]
        elif name == "create_event":
            result = await client.create_event(
                arguments["name"], arguments["start"], arguments["end"],
                arguments.get("is_all_day", False),
                arguments.get("description", ""),
                arguments.get("location", ""),
                arguments.get("layer_id", 31785750),
                arguments.get("notifications", []),
                arguments.get("mark_id")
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