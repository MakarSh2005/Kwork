"""Read accepted Kwork orders from the authenticated seller account."""
import argparse
import json
import re
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Error, sync_playwright

from kwork_cli import PROFILE
from telegram_orders import CONFIG, send_once

EMPTY = "\u0423 \u0432\u0430\u0441 \u043f\u043e\u043a\u0430 \u043d\u0435\u0442 \u0437\u0430\u043a\u0430\u0437\u043e\u0432"
ACTIVE = "\u0412 \u0440\u0430\u0431\u043e\u0442\u0435"


def active_orders(page):
    page.goto("https://kwork.ru/manage_orders", wait_until="domcontentloaded")
    empty = page.get_by_text(EMPTY, exact=True)
    rows = page.locator('tr:visible, [role="row"]:visible').filter(
        has=page.get_by_text(ACTIVE, exact=True)
    )
    empty.or_(rows).first.wait_for(timeout=10_000)
    if empty.is_visible():
        return []
    orders = {}
    for row in rows.all():
        for link in row.locator("a[href]:visible").all():
            url = urlsplit(link.evaluate("link => link.href"))
            if (url.scheme, url.netloc, url.path.rstrip("/")) != ("https", "kwork.ru", "/track"):
                continue
            ids = parse_qs(url.query).get("id", [])
            title = link.inner_text().strip()
            if len(ids) == 1 and re.fullmatch(r"[0-9]+", ids[0]) and title:
                orders[ids[0]] = {
                    "id": ids[0], "title": title, "summary": row.inner_text().strip(),
                    "url": f"https://kwork.ru/track?id={ids[0]}",
                }
    if not orders:
        raise RuntimeError("Kwork shows active orders, but their links could not be verified.")
    return list(orders.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notify", action="store_true")
    args = parser.parse_args()
    try:
        config = json.loads(CONFIG.read_text(encoding="utf-8")) if args.notify else None
        with sync_playwright() as playwright, playwright.chromium.launch_persistent_context(
            PROFILE, channel="chrome", headless=True
        ) as context:
            orders = active_orders(context.pages[0] if context.pages else context.new_page())
        if config is None:
            print(json.dumps(orders, ensure_ascii=False, indent=2))
        else:
            sent = sum(send_once(order, config) for order in orders)
            print(f"Active orders: {len(orders)}. New notifications: {sent}.")
    except (Error, OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Order check failed: {str(error).splitlines()[0]}\n")


if __name__ == "__main__":
    main()
