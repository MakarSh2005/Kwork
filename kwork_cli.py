"""Open Kwork in the agent's Chrome profile and preview a prepared offer."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

from draft_offer import evaluate
from journal import Journal
from kwork_form import fill_kwork_form, submit_kwork_offer

PROFILE = Path(__file__).resolve().parent.parent / "kwork-chrome"


def main():
    parser = argparse.ArgumentParser(description="Open Kwork or preview an offer.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("login", help="Open Chrome for manual sign-in")
    preview = commands.add_parser("preview", help="Fill the form without submitting")
    send = commands.add_parser("send", help="Submit one offer and check the history")
    for command in (preview, send):
        command.add_argument("project_id")
        command.add_argument("draft_file", type=Path)
        command.add_argument("title")
        command.add_argument("--free-hours", nargs="+", type=int, metavar="HOURS",
                             help="Evaluate the input as a card using these free hours per day")
    args = parser.parse_args()
    if args.command != "login":
        if not args.project_id.isascii() or not args.project_id.isdecimal():
            parser.error("project_id must contain only ASCII digits.")
        try:
            draft = json.loads(args.draft_file.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as error:
            parser.error(str(error))
        if not isinstance(draft, dict):
            parser.error("Input must be a JSON object.")
        if args.free_hours is not None:
            if any(not 0 <= hours <= 10 for hours in args.free_hours):
                parser.error("Free hours must be between 0 and 10 per day.")
            try:
                draft = evaluate(draft, args.free_hours)
            except (OSError, ValueError, KeyError, TypeError) as error:
                parser.exit(1, f"Card evaluation failed: {error}\n")
            print(json.dumps(draft, ensure_ascii=False, indent=2), flush=True)
            if draft.get("decision") != "offer":
                return
        if draft.get("decision") != "offer":
            parser.error("Draft must have decision set to offer.")
    try:
        with sync_playwright() as playwright:
            with playwright.chromium.launch_persistent_context(
                PROFILE, channel="chrome", headless=False
            ) as browser:
                page = browser.pages[0] if browser.pages else browser.new_page()
                page.set_default_timeout(8_000)
                if args.command == "login":
                    page.goto("https://kwork.ru/projects", wait_until="domcontentloaded")
                    input("Sign in to Kwork in Chrome, then press Enter here to save the session. ")
                else:
                    page.goto(
                        f"https://kwork.ru/new_offer?project={args.project_id}",
                        wait_until="domcontentloaded",
                    )
                    if args.command == "preview":
                        fill_kwork_form(page, args.project_id, draft, args.title)
                        input("Offer fields filled. Press Enter here to close Chrome. ")
                    else:
                        journal = Journal(Path(__file__).resolve().parent / "kwork.sqlite3")
                        status = submit_kwork_offer(page, journal, args.project_id, draft, args.title)
                        print(f"Offer status: {status}")
                        if status != "sent":
                            raise SystemExit(1)
    except (Error, AssertionError, ValueError, KeyError) as error:
        parser.exit(1, f"Kwork command failed: {error}\n")


if __name__ == "__main__":
    main()
