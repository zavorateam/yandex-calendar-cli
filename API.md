# API Яндекс.Календаря

Данный документ описывает внутреннее API, используемое веб-версией Яндекс.Календаря (`calendar.yandex.ru`). Вся информация получена из анализа сетевого трафика (HAR-файлы) и предназначена для образовательных целей.

## Общие принципы

- Базовый URL: `https://calendar.yandex.ru/api/models`
- Метод: `POST`
- Формат запроса и ответа: `JSON`
- Аутентификация: Cookies пользователя, авторизованного в Яндексе, плюс специальный подписанный ключ `x-yandex-maya-ckey`.
- Модель запроса: в одном запросе можно передать массив моделей (каждая модель — отдельная операция). Параметр `_models` в query string содержит имя основной модели (при использовании нескольких моделей их перечисляют через `,`).
- Ответ всегда содержит массив `models` с результатами в том же порядке, что и запрос.

## Обязательные заголовки

| Заголовок | Описание |
|-----------|----------|
| `Host` | `calendar.yandex.ru` |
| `User-Agent` | Любой современный браузерный UA, например `Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:151.0) Gecko/20100101 Firefox/151.0` |
| `Accept` | `application/json` |
| `Accept-Language` | `ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7` |
| `Referer` | `https://calendar.yandex.ru/` |
| `x-yandex-maya-uid` | Идентификатор пользователя (`uid`) из кук (числовой) |
| `x-yandex-maya-locale` | Локаль интерфейса (`ru`, `en` и т.д.) |
| `x-yandex-maya-cid` | Уникальный идентификатор клиента (сессии), генерируется фронтендом. Формат: `MAYA-<random>-<timestamp>` |
| `x-yandex-maya-user-agent` | Всегда `maya-frontend` |
| `x-yandex-maya-ckey` | Ключ целостности запроса, вычисляемый на клиенте (подробнее см. раздел «Безопасность») |
| `x-yandex-maya-timezone` | Часовой пояс пользователя, например `Europe/Moscow` |
| `Content-Type` | `application/json` |
| `Origin` | `https://calendar.yandex.ru` |
| `Cookie` | Полный набор cookies, включая `Session_id`, `yandexuid`, `yandex_login`, `alice_uuid` и др. (получается при входе в аккаунт) |

## Получение параметров аутентификации

Для работы API необходимо получить действующий `x-yandex-maya-ckey` и `x-yandex-maya-cid`. Они генерируются JavaScript-кодом после загрузки страницы календаря. Один из способов — использовать Playwright для перехвата любого запроса к `/api/models` после авторизации и извлечения этих заголовков. Также потребуется `uid` (можно взять из cookie `Session_id` или из ответа любого API-вызова).

## Модели

### 1. `get-events` – получить список событий

**Параметры:**

| Поле | Тип | Описание |
|------|-----|----------|
| `layerId` | Array of strings | Идентификаторы слоёв календаря |
| `limitAttendees` | boolean | Ограничить выдачу участников (true/false) |
| `from` | string (YYYY-MM-DD) | Начало периода |
| `to` | string (YYYY-MM-DD) | Конец периода |

**Пример запроса:**
```json
{
  "models": [{
    "name": "get-events",
    "params": {
      "layerId": ["31785750"],
      "limitAttendees": true,
      "from": "2026-06-01",
      "to": "2026-07-05"
    }
  }]
}
```

**Ответ:** массив событий (см. структуру события в ответе `get-event`).

### 2. `get-event` – получить одно событие

**Параметры:**

| Поле | Тип | Описание |
|------|-----|----------|
| `eventId` | number | ID события |
| `layerId` | string | ID слоя |
| `instanceStartTs` | string (ISO-8601 с таймзоной) | Дата начала экземпляра (для повторяющихся) |
| `recurrenceAsOccurrence` | boolean | Флаг представления повторения |
| `tz` | string | Часовой пояс |

**Пример:**
```json
{
  "models": [{
    "name": "get-event",
    "params": {
      "eventId": 172390162728701,
      "layerId": "31785750",
      "instanceStartTs": "2026-04-30T21:00:00",
      "recurrenceAsOccurrence": false,
      "tz": "Europe/Moscow"
    }
  }]
}
```

**Ответ (структура события):**
```json
{
  "id": 172390162728701,
  "externalId": "12lxust2xd4ns1so309l4yandex.ru",
  "sequence": 1,
  "type": "user",       // "user", "holiday", "task", etc.
  "name": "Собеседование",
  "description": "",
  "location": "Свободный проспект, 33А",
  "descriptionHtml": "",
  "locationHtml": "",
  "timezone": "Europe/Moscow",
  "startTs": "2026-05-02T09:00:00",
  "endTs": "2026-05-02T09:45:00",
  "instanceStartTs": "2026-05-02T06:00:00",
  "isAllDay": false,
  "isRecurrence": false,
  "creator": {
    "uid": 1089215201,
    "name": "",
    "email": "romanzavora@yandex.ru",
    "login": "romanzavora",
    "tz": "Europe/Moscow",
    "decision": "yes"
  },
  "attendees": {},
  "optionalAttendees": [],
  "resources": [],
  "subscribers": [],
  "notifications": [
    {"channel": "mobile", "offset": "-180m"},
    {"channel": "mobile", "offset": "-60m"}
  ],
  "actions": {
    "accept": false, "reject": false, "delete": true,
    "attach": false, "detach": false, "edit": true,
    "invite": true, "move": true, "changeOrganizer": false
  },
  "participantsCanInvite": true,
  "participantsCanEdit": false,
  "visibility": "participants",
  "decision": "yes",
  "availability": "busy",
  "layerId": 31785750,
  "organizerLetToEditAnyMeeting": false,
  "userFromTheSameOrganization": false,
  "canAdminAllResources": true,
  "totalAttendees": 0,
  "totalOptionalAttendees": 0,
  "data": {
    "location": {"uri": "ymapsbm1://..."},
    "telemostAdmins": [],
    "hasTelemostLink": false
  },
  "conferenceUrl": "",
  "lastUpdateTs": "2026-04-26T14:05:26",
  "creationTs": "2026-04-26T14:04:55",
  "creationSource": "web-maya",
  "marks": {
    "default": {},
    "instances": {}
  },
  "mainEventId": 163445080559090,
  "eventType": "user"
}
```

### 3. `create-event` – создание события

**Параметры:**

| Поле | Тип | Обязателен | Описание |
|------|-----|------------|----------|
| `name` | string | да | Название |
| `eventType` | string | нет | Обычно "user" |
| `description` | string | нет | Описание |
| `descriptionHtml` | string | нет | HTML-описание |
| `location` | string | нет | Место |
| `locationHtml` | string | нет | HTML-место |
| `attendees` | Array | нет | Участники |
| `optionalAttendees` | Array | нет | Необязательные участники |
| `attachments` | Array | нет | Вложения |
| `availability` | string | нет | "busy", "free", "tentative" |
| `participantsCanInvite` | boolean | нет | Могут ли участники приглашать |
| `isAllDay` | boolean | нет | На весь день? |
| `participantsCanEdit` | boolean | нет | Могут ли участники редактировать |
| `visibility` | string | нет | "participants", "private", "public"? |
| `layerId` | number | да | Слой календаря |
| `start` | string (ISO-8601) | да | Начало |
| `end` | string (ISO-8601) | да | Конец |
| `tz` | string | да | Часовой пояс |
| `externalId` | string | да | Уникальный внешний ID (обычно формируется клиентом) |
| `_meta` | object | нет | Мета-информация (instanceStartTs, attendeesCount) |
| `eventData` | object | нет | Дополнительные данные (например, location URI) |
| `marks` | object | нет | Пользовательские метки |
| `notifications` | Array | нет | Уведомления (см. пример) |

**Пример запроса (минимальный):**
```json
{
  "models": [{
    "name": "create-event",
    "params": {
      "name": "Новое событие",
      "eventType": "user",
      "description": "",
      "descriptionHtml": "",
      "location": "",
      "locationHtml": "",
      "attendees": [],
      "optionalAttendees": [],
      "attachments": [],
      "availability": "busy",
      "participantsCanInvite": true,
      "isAllDay": true,
      "participantsCanEdit": false,
      "visibility": "participants",
      "layerId": 31785750,
      "start": "2026-05-01T00:00:00",
      "end": "2026-05-02T00:00:00",
      "tz": "Europe/Moscow",
      "externalId": "someuniquevalue@yandex.ru",
      "_meta": {
        "instanceStartTs": "2026-05-02T18:44:18",
        "attendeesCount": 0
      },
      "eventData": {},
      "marks": {},
      "notifications": []
    }
  }]
}
```

**Ответ:**
```json
{
  "models": [{
    "name": "create-event",
    "status": "ok",
    "data": {
      "status": "ok",
      "sequence": 0,
      "showEventId": 172390162728701,
      "showDate": "2026-05-01",
      "endTs": "2026-05-01T00:00:00",
      "externalIds": ["someuniquevalue@yandex.ru"]
    }
  }],
  "uid": "1089215201",
  "timestamp": 1777747460827,
  "cookieRenew": false,
  "version": {"duffman": "7.2.1", "maya": "158.0.0"},
  "reqid": "1777747460386434-6562487201270491498"
}
```

### 4. `update-event` – обновление события

**Параметры:** те же, что у `create-event`, плюс идентификация события.

| Дополнительные поля | Тип | Описание |
|---------------------|-----|----------|
| `id` | number | ID события (обязательно) |
| `externalId` | string | Внешний ID |
| `sequence` | number | Версия события (для оптимистичной блокировки) |
| `_meta.instanceStartTs` | string | timestamp начала экземпляра (важно для повторяющихся) |
| Другие поля как в create-event |

**Пример:**
См. HAR-файл `calendar.yandex.ru_api_models_Archive [26-05-02 21-51-22]`.

**Ответ:**
```json
{
  "models": [{
    "name": "update-event",
    "status": "ok",
    "data": {
      "status": "ok",
      "sequence": 1,
      "showEventId": 172390162728701,
      "showDate": "2026-05-03",
      "endTs": "2026-05-03T00:00:00",
      "externalIds": ["12lxust2xd4ns1so309l4yandex.ru"]
    }
  }],
  ...
}
```

### 5. `delete-event` – удаление события

**Параметры:**

| Поле | Тип | Описание |
|------|-----|----------|
| `id` | number | ID события |
| `sequence` | number | Последовательность (версия) |
| `instanceStartTs` | string (ISO-8601) | Дата начала экземпляра |
| `layerId` | number | ID слоя |
| `applyToFuture` | boolean | Применить ко всем будущим повторениям (для повторяющихся) |

**Пример:**
```json
{
  "models": [{
    "name": "delete-event",
    "params": {
      "id": 172377526484995,
      "sequence": 0,
      "instanceStartTs": "2026-04-30T21:00:00",
      "layerId": 31785750,
      "applyToFuture": false
    }
  }]
}
```

**Ответ:** `{"status": "ok"}` в data.

### 6. `get-locations` – поиск местоположений

**Параметры:**

| Поле | Тип | Описание |
|------|-----|----------|
| `part` | string | Часть строки для поиска |

**Пример ответа:**
```json
{
  "models": [{
    "name": "get-locations",
    "status": "ok",
    "data": [
      {
        "description": "Нижний Новгород",
        "value": "Нижний Новгород",
        "uri": "ymapsbm1://geo?data=Cgg1MzEwNTA3OBIr..."
      },
      ...
    ]
  }],
  ...
}
```

### 7. `get-resources-schedule` – расписание переговорных (ресурсов)

**Параметры:**

| Поле | Тип | Описание |
|------|-----|----------|
| `date` | string (YYYY-MM-DD) | Дата |
| `bookableOnly` | boolean | Только бронируемые? |
| `officeId` | number | ID офиса |
| `filter` | Array | Фильтр по названиям ресурсов |

**Ответ:** содержит `events` и `intervals` с офисами.

### 8. `get-availabilities` – проверка занятости участников

**Параметры:**

| Поле | Тип | Описание |
|------|-----|----------|
| `emails` | Array of strings | Email'ы участников |
| `start` | string (ISO-8601) | Начало интервала |
| `end` | string (ISO-8601) | Конец интервала |
| `exceptEventId` | number | Исключить событие (при редактировании) |
| `instanceStartTs` | string (ISO-8601) | Таймстемп начала |

**Ответ:** массив объектов с `email` и `availability` (`"available"` / `"busy"`).

### 9. `get-availability-intervals` – свободные слоты участников на день

**Параметры:**

| Поле | Тип | Описание |
|------|-----|----------|
| `emails` | Array of strings | Email'ы |
| `date` | string (YYYY-MM-DD) | Дата |
| `shape` | string | `"ids-only"` или другое |

**Ответ:** массив с `email` и `intervals`.

### 10. `get-uncompleted-todo-items` – невыполненные задачи

**Параметры:**

| Поле | Тип | Описание |
|------|-----|----------|
| `dueFrom` | string (YYYY-MM-DD) | Начало срока |
| `dueTo` | string (YYYY-MM-DD) | Конец срока |

**Ответ:** массив задач (структура аналогична событиям, но с `type: "task"`).

### 11. `get-status` – получение статуса календаря и фич

**Параметры:** нет.

**Ответ:** содержит `readOnly`, `features`, `bannerInfo`, `b2bOuterContactsEnabled`, `notifications` и др.

## WebSocket для push-уведомлений

URL: `wss://push.yandex.ru/v2/subscribe/websocket?client=maya&service=calendar&session=<MAYA-CID>&user=<uid>`

Подключается после загрузки страницы календаря. Сообщения приходят в JSON-формате.

**Типы сообщений от сервера:**

- `user-events-changed` – уведомление об изменении событий.
  ```json
  {
    "version": "1",
    "uid": "1089215201",
    "service": "calendar",
    "operation": "user-events-changed",
    "lcn": "",
    "session_key": "",
    "server_notify_id": "2Vi5IT4PX4Y1:TViXdV9PZSw1:maya:calendar",
    "bright": true,
    "message": "{\"connectionId\":\"MAYA-83187978-1777746645292\"}",
    "tags": ["calendar"],
    "position": 31
  }
  ```

- `ping` – keep-alive пакет.
  ```json
  {"operation":"ping","server-interval-sec":60,"message":""}
  ```

Клиент должен отвечать на `ping` (вероятно, pong-ом; точный формат из HAR неясен, но обычно нужно отправлять `{"operation":"pong"}` или подобное. В логах ответа нет, но, вероятно, он обязателен для поддержания соединения).

## Безопасность: генерация x-yandex-maya-ckey

Ключ `ckey` служит для проверки целостности запроса и предотвращения CSRF. Он содержит закодированные данные сессии и подпись. Точный алгоритм не документирован, но можно предположить, что он вычисляется на основе:

- `Session_id` или другой сессионной куки
- `cid`
- `uid`
- Возможно, временной метки

Так как в течение сессии ключ не меняется (во всех HAR один и тот же `ckey`), его можно **однократно** перехватить при запуске и далее использовать для всех запросов. Для этого подходит сценарий:

1. Запустить Playwright, открыть `https://calendar.yandex.ru/`.
2. Дождаться авторизации пользователя (или использовать уже сохранённые куки).
3. Перехватить первый исходящий запрос к `/api/models` и извлечь заголовки `x-yandex-maya-ckey`, `x-yandex-maya-cid`, `x-yandex-maya-uid`.
4. Сохранить их в конфигурационный файл.

Этот подход реализован в скриптах проекта.

## Советы по реализации

- Всегда передавайте `Cookie` полностью – отсутствие критичных кук приведёт к `401`.
- Внешний ID (`externalId`) должен быть глобально уникальным. Рекомендуется использовать формат `localid@yandex.ru` или UUID.
- При обновлении/удалении важно указывать актуальный `sequence` (версию), иначе сервер вернёт ошибку конфликта.
- Для повторяющихся событий обязательно поле `instanceStartTs` – оно определяет, к какому экземпляру применяется операция.
- Временные метки передаются в формате ISO-8601 с таймзоной или без (обычно в UTC).