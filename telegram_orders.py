"""Notify the owner's private Telegram chat about confirmed Kwork orders."""
import argparse
from contextlib import closing
from getpass import getpass
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

CONFIG = Path(os.environ["LOCALAPPDATA"]) / "KworkAgent" / "telegram.json"
BOT = "makar_kwork_orders_bot"
ROOT = Path(__file__).resolve().parent


def telegram(token, method, data):
    request = Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=20) as response:
            result = json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"Telegram {method} returned HTTP {error.code}.") from None
    except (URLError, OSError, ValueError):
        raise RuntimeError(f"Telegram {method} did not return a usable response.") from None
    if not result.get("ok"):
        raise RuntimeError(f"Telegram rejected {method}.")
    return result["result"]


def setup():
    token = getpass("BotFather token (hidden): ").strip()
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise RuntimeError("Invalid bot token format.")
    if telegram(token, "getMe", {}).get("username", "").casefold() != BOT:
        raise RuntimeError(f"Expected @{BOT}.")
    code = secrets.token_hex(5)
    input(f"Send {code} in a private chat with @{BOT}, then press Enter here: ")
    updates = telegram(token, "getUpdates", {"timeout": 0, "limit": 100})
    for update in reversed(updates):
        message = update.get("message", {})
        chat = message.get("chat", {})
        if chat.get("type") == "private" and message.get("text") == code:
            CONFIG.parent.mkdir(parents=True, exist_ok=True)
            CONFIG.write_text(json.dumps({"token": token, "chat_id": chat["id"]}), encoding="utf-8")
            print("Telegram private chat linked.")
            return
    raise RuntimeError("Pairing message not found. Run setup and send the new code.")


def send_once(order, config, root=ROOT, send=telegram):
    folder = root / "\u0437\u0430\u043a\u0430\u0437\u044b \u0434\u043b\u044f \u0432\u044b\u043f\u043e\u043b\u043d\u0435\u043d\u0438\u044f"
    folder.mkdir(exist_ok=True)
    order_id = order["id"]
    if not re.fullmatch(r"[0-9]+", order_id):
        raise ValueError("Invalid Kwork order ID.")
    (folder / f"{order_id}.json").write_text(
        json.dumps(order, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with closing(sqlite3.connect(root / "kwork.sqlite3")) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS order_alerts (
            order_id TEXT PRIMARY KEY, telegram_message_id INTEGER
        )""")
        reserved = db.execute(
            "INSERT OR IGNORE INTO order_alerts (order_id) VALUES (?)", (order_id,)
        ).rowcount
    if not reserved:
        return False

    text = f"Заказ Kwork в работе\n{order['title']}\n{order['summary'][:600]}\n{order['url']}"
    result = send(config["token"], "sendMessage", {"chat_id": config["chat_id"], "text": text})
    with closing(sqlite3.connect(root / "kwork.sqlite3")) as db, db:
        db.execute("UPDATE order_alerts SET telegram_message_id = ? WHERE order_id = ?",
                   (result["message_id"], order_id))
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("setup", "test"))
    args = parser.parse_args()
    try:
        if args.command == "setup":
            setup()
        else:
            config = json.loads(CONFIG.read_text(encoding="utf-8"))
            telegram(config["token"], "sendMessage",
                     {"chat_id": config["chat_id"], "text": "Test: Kwork notifications are connected."})
            print("Telegram test sent.")
    except (RuntimeError, OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Telegram setup failed: {error}\n")


if __name__ == "__main__":
    main()
