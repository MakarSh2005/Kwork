"""Evaluate Kwork projects and optionally send the eligible offers."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

from draft_offer import evaluate
from journal import Journal
from kwork_cli import PROFILE
from kwork_form import submit_kwork_offer
from shortlist_kwork import shortlist


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=5, help="Maximum cards to evaluate")
    parser.add_argument("--send", action="store_true", help="Send real offers")
    args = parser.parse_args()
    if not 1 <= args.limit <= 20:
        parser.error("--limit must be between 1 and 20.")

    journal = Journal(Path(__file__).resolve().with_name("kwork.sqlite3"))
    try:
        with sync_playwright() as playwright, playwright.chromium.launch_persistent_context(
            PROFILE, channel="chrome", headless=True
        ) as context:
            page = context.pages[0] if context.pages else context.new_page()
            page.set_default_timeout(8_000)
            for project_id, card in list(shortlist(page, journal, args.limit)):
                result = {"project_id": project_id, "title": card["title"]}
                try:
                    draft = evaluate(card, None)
                    result.update(draft)
                    if args.send and draft["decision"] == "offer":
                        page.goto(f"https://kwork.ru/new_offer?project={project_id}",
                                  wait_until="domcontentloaded")
                        result["submit_status"] = submit_kwork_offer(
                            page, journal, project_id, draft, card["title"][:70]
                        )
                except (Error, AssertionError, OSError, ValueError, KeyError, TypeError) as error:
                    result["error"] = str(error).splitlines()[0]
                print(json.dumps(result, ensure_ascii=False), flush=True)
    except Error as error:
        parser.exit(1, f"Kwork run failed: {error}\n")


if __name__ == "__main__":
    main()
