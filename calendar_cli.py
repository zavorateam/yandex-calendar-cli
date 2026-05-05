#!/bin/env python
import asyncio
import argparse
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal, VerticalScroll
from textual.widgets import Header, Footer, Static, Input, Button, ListView, ListItem, Label, Checkbox, Select
from textual.screen import Screen
from textual.binding import Binding
from textual.widget import Widget

from calendar_api import YandexCalendarClient, TRANSLATIONS, MARK_COLORS

# ---------- Константы ----------
LAYER_ID = "31785750"
NOTIFICATION_CHANNELS = ["mobile", "email", "sms", "display", "webpush"]

class EventItem(ListItem):
    def __init__(self, event: Dict, lang: str):
        self.event = event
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
        list_view = self.query_one("#events_list")
        if list_view.index is not None:
            item = list_view.children[list_view.index]
            await self.app.push_screen(EditEventScreen(self.client, self.lang, item.event))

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

# ---------- Виджет одного напоминания ----------
class NotificationRow(Widget):
    def __init__(self, channel: str = "mobile", offset_raw: str = "10m"):
        super().__init__()
        self.channel = channel
        self.offset_raw = offset_raw  # без минуса, например "10m"

    def compose(self) -> ComposeResult:
        yield Horizontal(
            Label("Напомнить в "),
            Select(
                [(ch, ch) for ch in NOTIFICATION_CHANNELS],
                id="channel",
                classes="channel_select"
            ),
            Label(" за "),
            Input(placeholder="напр. 10m, 1h, 1d", id="offset_raw", value=self.offset_raw),
            Button("✕", variant="error", id="remove_notification"),
            classes="notification_row"
        )

    def on_mount(self) -> None:
        # Устанавливаем значение канала после монтирования, чтобы Select успел загрузить опции
        select = self.query_one("#channel")
        select.value = self.channel

    def get_notification(self) -> Dict:
        channel = self.query_one("#channel").value
        raw = self.query_one("#offset_raw").value.strip()
        # автоматически подставляем минус
        if not raw.startswith("-"):
            raw = "-" + raw
        offset = raw
        return {"channel": channel, "offset": offset}

class EventFormMixin:
    """Общие элементы для форм."""
    def compose_color_select(self):
        options = [(name, str(mid) if mid is not None else "None") for mid, name in MARK_COLORS.items()]
        yield Static("Color mark:")
        yield Select(options, id="color_mark", value="None")

    def compose_notifications_section(self):
        yield Static("Reminders:")
        yield Container(id="notifications_container")
        yield Button("+ Add Reminder", variant="primary", id="add_notification")

    async def load_notifications(self, notifications: List[Dict]):
        """Загружает переданные уведомления в контейнер, очищая его."""
        container = self.query_one("#notifications_container")
        # Удаляем все существующие строки
        for child in list(container.children):
            await child.remove()
        for n in notifications:
            # offset может быть с минусом, убираем его для отображения
            raw = n.get("offset", "-10m").lstrip("-")
            await container.mount(NotificationRow(n.get("channel", "mobile"), raw))

    def get_notifications_from_form(self) -> List[Dict]:
        container = self.query_one("#notifications_container")
        notifications = []
        for child in container.children:
            if hasattr(child, "get_notification"):
                notifications.append(child.get_notification())
        return notifications

    def get_color_mark_id(self, value: str) -> Optional[int]:
        if value == "None":
            return None
        try:
            return int(value)
        except ValueError:
            return None

    # Обработчики кнопок добавления/удаления
    async def on_button_pressed_add_notification(self, event: Button.Pressed):
        if event.button.id == "add_notification":
            container = self.query_one("#notifications_container")
            await container.mount(NotificationRow())

    async def on_button_pressed_remove_notification(self, event: Button.Pressed):
        if event.button.id == "remove_notification":
            # Получаем родительский NotificationRow
            row = event.button.parent
            if row and hasattr(row, "remove"):
                await row.remove()

# ---------- Экран добавления ----------
class AddEventScreen(Screen, EventFormMixin):
    BINDINGS = [Binding("escape", "dismiss", "Cancel")]

    def __init__(self, client: YandexCalendarClient, lang: str):
        super().__init__()
        self.client = client
        self.lang = lang

    def compose(self) -> ComposeResult:
        yield Header()
        with VerticalScroll():
            yield Static("Create new event", classes="label")
            yield Input(placeholder="Name", id="name")
            yield Input(placeholder="Date (YYYY-MM-DD)", id="date")
            yield Input(placeholder="Time (HH:MM, ignored if all day)", id="time")
            yield Checkbox("All day", id="all_day")
            yield Static("End date (optional, defaults to same day if empty)", classes="label")
            yield Input(placeholder="End date (YYYY-MM-DD)", id="end_date")
            yield Input(placeholder="End time (HH:MM)", id="end_time")
            yield Input(placeholder="Location (optional)", id="location")
            yield Input(placeholder="Description (optional)", id="description")
            yield from self.compose_color_select()
            yield from self.compose_notifications_section()
            yield Button("Save", variant="primary", id="save")
            yield Button("Cancel", id="cancel")
        yield Footer()

    async def on_mount(self):
        await self.load_notifications([])  # пустой список для нового события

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
            color_val = self.query_one("#color_mark").value

            if not name or not date:
                self.notify("Name and Date are required", severity="error")
                return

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

            mark_id = self.get_color_mark_id(color_val)
            notifications = self.get_notifications_from_form()

            try:
                await self.client.create_event(
                    name, start, end,
                    is_all_day=all_day,
                    location=location,
                    description=description,
                    notifications=notifications,
                    mark_id=mark_id,
                )
                self.dismiss()
                await self.app.get_screen("main").refresh_events()
            except Exception as e:
                self.notify(str(e), severity="error")
        elif event.button.id == "cancel":
            self.dismiss()
        else:
            await self.on_button_pressed_add_notification(event)
            await self.on_button_pressed_remove_notification(event)

# ---------- Экран редактирования ----------
class EditEventScreen(Screen, EventFormMixin):
    BINDINGS = [Binding("escape", "dismiss", "Cancel")]

    def __init__(self, client: YandexCalendarClient, lang: str, event: Dict):
        super().__init__()
        self.client = client
        self.lang = lang
        self.event = event

    def compose(self) -> ComposeResult:
        yield Header()
        with VerticalScroll():
            yield Static("Edit event", classes="label")
            yield Input(placeholder="Name", id="name")
            yield Input(placeholder="Date (YYYY-MM-DD)", id="date")
            yield Input(placeholder="Time (HH:MM)", id="time")
            yield Checkbox("All day", id="all_day")
            yield Static("End date (optional)", classes="label")
            yield Input(placeholder="End date (YYYY-MM-DD)", id="end_date")
            yield Input(placeholder="End time (HH:MM)", id="end_time")
            yield Input(placeholder="Location (optional)", id="location")
            yield Input(placeholder="Description (optional)", id="description")
            yield from self.compose_color_select()
            yield from self.compose_notifications_section()
            yield Button("Save", variant="primary", id="save")
            yield Button("Cancel", id="cancel")
        yield Footer()

    async def on_mount(self) -> None:
        event = self.event
        name = event.get("name", "")
        start_ts = event.get("startTs", "")
        end_ts = event.get("endTs", "")
        is_all_day = event.get("isAllDay", False)

        try:
            dt_start = datetime.fromisoformat(start_ts.replace("Z", "+00:00"))
            if is_all_day:
                date_str = dt_start.strftime("%Y-%m-%d")
                time_str = ""
                end_date_str = ""
                end_time_str = ""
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

        mark = event.get("marks", {}).get("default", {}).get("id")
        color_select = self.query_one("#color_mark")
        if mark is not None:
            color_select.value = str(mark)
        else:
            color_select.value = "None"

        # Загружаем уведомления (все, что есть в событии)
        await self.load_notifications(event.get("notifications", []))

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
            color_val = self.query_one("#color_mark").value

            if not name or not date:
                self.notify("Name and Date are required", severity="error")
                return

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

            mark_id = self.get_color_mark_id(color_val)
            notifications = self.get_notifications_from_form()

            try:
                await self.client.update_event(
                    event_id=self.event["id"],
                    sequence=self.event["sequence"],
                    instance_start_ts=self.event.get("instanceStartTs"),
                    name=name,
                    start=start,
                    end=end,
                    is_all_day=all_day,
                    description=description,
                    location=location,
                    layer_id=self.event.get("layerId", 31785750),
                    notifications=notifications,
                    mark_id=mark_id,
                )
                self.dismiss()
                await self.app.get_screen("main").refresh_events()
            except Exception as e:
                self.notify(str(e), severity="error")
        elif event.button.id == "cancel":
            self.dismiss()
        else:
            await self.on_button_pressed_add_notification(event)
            await self.on_button_pressed_remove_notification(event)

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
    .notification_row {
        margin-bottom: 1;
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