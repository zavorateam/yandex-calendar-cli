#!/bin/env python
import asyncio, json, os
from playwright.async_api import async_playwright

CONFIG_FILE = ".calendar_config"

async def main():
    async with async_playwright() as p:
        print("Открываю браузер для авторизации в Календаре...")
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()
        captured = {}
        async def capture(request):
            if "/api/models" in request.url:
                h = request.headers
                if "x-yandex-maya-ckey" in h:
                    captured["ckey"] = h["x-yandex-maya-ckey"]
                    captured["cid"] = h["x-yandex-maya-cid"]
                    captured["uid"] = h["x-yandex-maya-uid"]
        page.on("request", capture)
        await page.goto("https://calendar.yandex.ru/", wait_until="domcontentloaded")
        input(">>> Войдите в аккаунт и нажмите Enter здесь...")
        for _ in range(60):
            if captured:
                break
            await asyncio.sleep(0.5)
        else:
            raise RuntimeError("Не удалось перехватить заголовки Maya")
        cookies = await context.cookies()
        cookie_str = "; ".join(f"{c['name']}={c['value']}" for c in cookies if ".yandex.ru" in c["domain"])
        config = {"uid": captured["uid"], "cid": captured["cid"], "ckey": captured["ckey"], "cookies": cookie_str}
        with open(CONFIG_FILE, "w") as f:
            json.dump(config, f)
        print(f"Конфиг сохранён в {CONFIG_FILE}")
        await browser.close()

if __name__ == "__main__":
    if os.path.exists(CONFIG_FILE):
        if input("Конфиг уже существует. Перезаписать? (y/n) ").lower() == "y":
            asyncio.run(main())
    else:
        asyncio.run(main())