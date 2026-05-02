# calendar_cli.py
import asyncio
import os
import sys
import argparse
from datetime import datetime, timedelta
from typing import Optional, List, Dict
import uuid

from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal
from textual.widgets import (
    Header, Footer, Static, Input, Button,
    ListView, ListItem, Label, Checkbox
)
from textual.screen import Screen
from textual.binding import Binding

from calendar_api import YandexCalendarClient, TRANSLATIONS

# ---------- Константы ----------
LAYER_ID = "31785750"  # основной слой пользователя

class EventItem(ListItem):
    """Элемент списка событий."""
    def __init__(self, event: Dict, lang: str):
        self.event = event
        t = TRANSLATIONS[lang]
        name = event.get("name", "Без названия")
        start = event.get("startTs", "")
        end = event.get("endTs", "")
        date_str = f"{start} - {end}" if start else ""
        super().__init__(Label(f"{name}  ({date_str})"))

class CalendarScreen(Screen):
    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("a", "add_event", "Add Event"),
        Binding("e", "edit_event", "Edit Event"),
        Binding("d", "delete_event", "Delete Event"),
        Binding("r", "refresh", "Refresh"),
    ]

    def __init__(self, client: YandexCalendarClient, lang: str):
        super().__init__()
        self.client = client
        self.lang = lang

    def compose(self) -> ComposeResult:
        yield Header()
        yield Container(
            Static(id="date_label", classes="label"),
            ListView(id="events_list"),
            Horizontal(
                Button("Add (+)", variant="primary", id="add_btn"),
                Button("Edit", variant="warning", id="edit_btn"),
                Button("Delete (Del)", variant="error", id="del_btn"),
                Button("Refresh", id="refresh_btn"),
            ),
        )
        yield Footer()

    async def on_mount(self):
        self.title = "Yandex Calendar TUI"
        self.query_one("#date_label").update(datetime.now().strftime("%Y-%m-%d"))
        await self.refresh_events()

    async def refresh_events(self):
        list_view = self.query_one("#events_list")
        list_view.clear()
        today = datetime.now().strftime("%Y-%m-%d")
        next_week = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d")
        try:
            events = await self.client.get_events([LAYER_ID], today, next_week)
            for ev in events:
                list_view.append(EventItem(ev, self.lang))
        except Exception as e:
            self.notify(str(e), severity="error")

    async def action_add_event(self):
        await self.app.push_screen(AddEventScreen(self.client, self.lang))

    async def action_edit_event(self):
        """Открыть форму редактирования для выделенного события."""
        list_view = self.query_one("#events_list")
        if list_view.index is not None:
            item = list_view.children[list_view.index]
            event = item.event
            await self.app.push_screen(EditEventScreen(self.client, self.lang, event))

    async def action_delete_event(self):
        list_view = self.query_one("#events_list")
        if list_view.index is not None:
            item = list_view.children[list_view.index]
            event = item.event
            try:
                await self.client.delete_event(
                    event["id"], event["sequence"],
                    event.get("instanceStartTs", ""),
                    int(LAYER_ID)
                )
                await self.refresh_events()
            except Exception as e:
                self.notify(str(e), severity="error")

    async def action_refresh(self):
        await self.refresh_events()

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "add_btn":
            await self.action_add_event()
        elif event.button.id == "edit_btn":
            await self.action_edit_event()
        elif event.button.id == "del_btn":
            await self.action_delete_event()
        elif event.button.id == "refresh_btn":
            await self.action_refresh()

class AddEventScreen(Screen):
    BINDINGS = [Binding("escape", "dismiss", "Cancel")]

    def __init__(self, client: YandexCalendarClient, lang: str):
        super().__init__()
        self.client = client
        self.lang = lang

    def compose(self) -> ComposeResult:
        yield Header()
        yield Container(
            Static("Create new event", classes="label"),
            Input(placeholder="Name", id="name"),
            Input(placeholder="Date (YYYY-MM-DD)", id="date"),
            Input(placeholder="Time (HH:MM, ignored if all day)", id="time"),
            Checkbox("All day", id="all_day"),
            Static("End date (optional, defaults to same day if empty)", classes="label"),
            Input(placeholder="End date (YYYY-MM-DD)", id="end_date"),
            Input(placeholder="End time (HH:MM)", id="end_time"),
            Input(placeholder="Location (optional)", id="location"),
            Input(placeholder="Description (optional)", id="description"),
            Button("Save", variant="primary", id="save"),
            Button("Cancel", id="cancel"),
        )
        yield Footer()

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "save":
            name = self.query_one("#name").value
            date = self.query_one("#date").value
            time = self.query_one("#time").value
            all_day = self.query_one("#all_day").value
            end_date = self.query_one("#end_date").value
            end_time = self.query_one("#end_time").value
            location = self.query_one("#location").value
            description = self.query_one("#description").value

            if not name or not date:
                self.notify("Name and Date are required", severity="error")
                return

            # Формируем start и end
            try:
                if all_day:
                    start_dt = datetime.strptime(date, "%Y-%m-%d")
                    # если не указан end_date, берём тот же день
                    if not end_date:
                        end_dt = start_dt + timedelta(days=1)
                    else:
                        end_dt = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)
                    start = start_dt.strftime("%Y-%m-%dT00:00:00")
                    end = end_dt.strftime("%Y-%m-%dT00:00:00")
                else:
                    # обычное событие: нужно время
                    if not time:
                        self.notify("Time is required for non all-day events", severity="error")
                        return
                    start_dt = datetime.strptime(f"{date} {time}", "%Y-%m-%d %H:%M")
                    if end_date and end_time:
                        end_dt = datetime.strptime(f"{end_date} {end_time}", "%Y-%m-%d %H:%M")
                    elif end_date:
                        end_dt = datetime.strptime(f"{end_date} 23:59", "%Y-%m-%d %H:%M")
                    else:
                        # по умолчанию конец через час
                        end_dt = start_dt + timedelta(hours=1)
                    start = start_dt.isoformat()
                    end = end_dt.isoformat()
            except ValueError as e:
                self.notify(f"Invalid date/time: {e}", severity="error")
                return

            try:
                await self.client.create_event(
                    name, start, end,
                    is_all_day=all_day,
                    location=location,
                    description=description,
                )
                self.dismiss()
                # после закрытия возвращаемся к списку событий и обновляем
                await self.app.get_screen("main").refresh_events()
            except Exception as e:
                self.notify(str(e), severity="error")
        elif event.button.id == "cancel":
            self.dismiss()

class EditEventScreen(Screen):
    BINDINGS = [Binding("escape", "dismiss", "Cancel")]

    def __init__(self, client: YandexCalendarClient, lang: str, event: Dict):
        super().__init__()
        self.client = client
        self.lang = lang
        self.event = event

    def compose(self) -> ComposeResult:
        yield Header()
        yield Container(
            Static("Edit event", classes="label"),
            Input(placeholder="Name", id="name"),
            Input(placeholder="Date (YYYY-MM-DD)", id="date"),
            Input(placeholder="Time (HH:MM)", id="time"),
            Checkbox("All day", id="all_day"),
            Static("End date (optional)", classes="label"),
            Input(placeholder="End date (YYYY-MM-DD)", id="end_date"),
            Input(placeholder="End time (HH:MM)", id="end_time"),
            Input(placeholder="Location (optional)", id="location"),
            Input(placeholder="Description (optional)", id="description"),
            Button("Save", variant="primary", id="save"),
            Button("Cancel", id="cancel"),
        )
        yield Footer()

    async def on_mount(self) -> None:
        """Предзаполняем поля данными из события."""
        event = self.event
        name = event.get("name", "")
        start_ts = event.get("startTs", "")
        end_ts = event.get("endTs", "")
        is_all_day = event.get("isAllDay", False)

        # Парсим дату и время из startTs
        try:
            dt_start = datetime.fromisoformat(start_ts.replace("Z", "+00:00"))
            if is_all_day:
                date_str = dt_start.strftime("%Y-%m-%d")
                time_str = ""
                end_date_str = ""
                end_time_str = ""
                # Для all-day endTs обычно на день больше
                dt_end = datetime.fromisoformat(end_ts.replace("Z", "+00:00"))
                if dt_end != dt_start:
                    end_date_str = (dt_end - timedelta(days=1)).strftime("%Y-%m-%d")
            else:
                date_str = dt_start.strftime("%Y-%m-%d")
                time_str = dt_start.strftime("%H:%M")
                dt_end = datetime.fromisoformat(end_ts.replace("Z", "+00:00"))
                if dt_end.date() != dt_start.date():
                    end_date_str = dt_end.strftime("%Y-%m-%d")
                    end_time_str = dt_end.strftime("%H:%M")
                else:
                    end_date_str = ""
                    end_time_str = dt_end.strftime("%H:%M")
        except (ValueError, KeyError):
            date_str = ""
            time_str = ""
            end_date_str = ""
            end_time_str = ""

        self.query_one("#name").value = name
        self.query_one("#date").value = date_str
        self.query_one("#time").value = time_str
        self.query_one("#all_day").value = is_all_day
        self.query_one("#end_date").value = end_date_str
        self.query_one("#end_time").value = end_time_str
        self.query_one("#location").value = event.get("location", "")
        self.query_one("#description").value = event.get("description", "")

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "save":
            name = self.query_one("#name").value
            date = self.query_one("#date").value
            time = self.query_one("#time").value
            all_day = self.query_one("#all_day").value
            end_date = self.query_one("#end_date").value
            end_time = self.query_one("#end_time").value
            location = self.query_one("#location").value
            description = self.query_one("#description").value
            if not name or not date:
                self.notify("Name and Date are required", severity="error")
                return

            # Формируем start и end
            try:
                if all_day:
                    start_dt = datetime.strptime(date, "%Y-%m-%d")
                    if not end_date:
                        end_dt = start_dt + timedelta(days=1)
                    else:
                        end_dt = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)
                    start = start_dt.strftime("%Y-%m-%dT00:00:00")
                    end = end_dt.strftime("%Y-%m-%dT00:00:00")
                else:
                    if not time:
                        self.notify("Time is required for non all-day events", severity="error")
                        return
                    start_dt = datetime.strptime(f"{date} {time}", "%Y-%m-%d %H:%M")
                    if end_date and end_time:
                        end_dt = datetime.strptime(f"{end_date} {end_time}", "%Y-%m-%d %H:%M")
                    elif end_date:
                        end_dt = datetime.strptime(f"{end_date} 23:59", "%Y-%m-%d %H:%M")
                    else:
                        end_dt = start_dt + timedelta(hours=1)
                    start = start_dt.isoformat()
                    end = end_dt.isoformat()
            except ValueError as e:
                self.notify(f"Invalid date/time: {e}", severity="error")
                return

            try:
                await self.client.update_event(
                    event_id=self.event["id"],
                    sequence=self.event["sequence"],
                    instance_start_ts=self.event.get("instanceStartTs", ""),
                    name=name,
                    start=start,
                    end=end,
                    is_all_day=all_day,
                    description=description,
                    location=location,
                    layer_id=self.event.get("layerId", 31785750),
                )
                self.dismiss()
                await self.app.get_screen("main").refresh_events()
            except Exception as e:
                self.notify(str(e), severity="error")
        elif event.button.id == "cancel":
            self.dismiss()

class CalendarApp(App):
    CSS = """
    Screen {
        align: center middle;
    }
    Label {
        margin: 1;
    }
    #date_label {
        dock: top;
        text-style: bold;
    }
    ListView {
        height: 1fr;
        border: solid green;
    }
    """

    def __init__(self, client: YandexCalendarClient, lang: str = "en"):
        self.client = client
        self.lang = lang
        super().__init__()

    def on_mount(self) -> None:
        self.install_screen(CalendarScreen(self.client, self.lang), name="main")
        self.push_screen("main")

async def main():
    parser = argparse.ArgumentParser(description="Yandex Calendar TUI")
    parser.add_argument("--lang", default="en", choices=["en", "ru"], help="Interface language")
    args = parser.parse_args()

    client = YandexCalendarClient(language=args.lang)
    await client.init_session()
    try:
        app = CalendarApp(client, args.lang)
        await app.run_async()
    finally:
        await client.close()

if __name__ == "__main__":
    asyncio.run(main())