"""Evaluate visible Kwork projects across board pages without submitting offers."""
import argparse
import json
from pathlib import Path
import re
import sys
from tempfile import mkdtemp

from playwright.sync_api import Error, sync_playwright

from draft_offer import evaluate
from journal import Journal
from kwork_cli import PROFILE

PROJECT = re.compile(r"(?:https://kwork\.ru)?/projects/([0-9]+)(?:/view)?")
PROJECT_LINKS = '.wants-card__header-title a[href*="/projects/"]:visible'


def shortlist(page, journal, limit):
    page.goto("https://kwork.ru/offers", wait_until="domcontentloaded")
    page.locator('a[href="/offers"]:visible').first.wait_for(timeout=8_000)
    applied = {
        match[1]
        for href in page.locator('h1 a, h2 a, h3 a').evaluate_all(
            "links => links.map(link => link.getAttribute('href'))"
        )
        if href and (match := PROJECT.fullmatch(href))
    }
    page.goto("https://kwork.ru/projects", wait_until="domcontentloaded")
    page.locator(PROJECT_LINKS).first.wait_for(timeout=8_000)

    count = 0
    while count < limit:
        for card in page.locator(".want-card--list:visible").all():
            link = card.locator(PROJECT_LINKS)
            if link.count() != 1:
                continue
            match = PROJECT.fullmatch(link.get_attribute("href") or "")
            if not match or match[1] in applied or journal.contains(match[1]):
                continue

            description = card.locator(".wants-card__description-text")
            expand = description.get_by_text("\u041f\u043e\u043a\u0430\u0437\u0430\u0442\u044c \u043f\u043e\u043b\u043d\u043e\u0441\u0442\u044c\u044e", exact=True)
            if expand.count() and expand.first.is_visible():
                expand.first.click(timeout=3_000)
            project = {"title": link.inner_text().strip(), "description": description.inner_text().strip()}
            applied.add(match[1])
            yield match[1], project
            count += 1
            if count >= limit:
                return

        next_page = page.locator(".pagination__arrow--next:visible")
        if not next_page.count():
            return
        first_href = page.locator(PROJECT_LINKS).first.get_attribute("href")
        next_page.click()
        page.wait_for_function(
            """previous => {
                const first = [...document.querySelectorAll(
                    '.wants-card__header-title a[href*="/projects/"]'
                )].find(link => link.getClientRects().length);
                return first && first.getAttribute('href') !== previous;
            }""",
            arg=first_href,
            timeout=8_000,
        )


def build_queue(results, free_hours):
    """Select drafts in board order using one shared daily capacity."""
    remaining = free_hours.copy()
    queue = []
    for result in results:
        if result["decision"] != "offer":
            continue
        days = result["deadline_days"]
        hours = result["hours"]
        if sum(remaining[:days]) < hours:
            result["queue_status"] = "insufficient_capacity"
            continue
        result["queue_status"] = "queued"
        queue.append(result)
        for day in range(days):
            used = min(hours, remaining[day])
            remaining[day] -= used
            hours -= used
            if hours == 0:
                break
    return queue


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path,
                        help="Save a report and ready-to-preview offers from this run")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--free-hours", type=int, nargs="+", required=True)
    args = parser.parse_args()
    if not 1 <= args.limit <= 20 or any(not 0 <= h <= 10 for h in args.free_hours):
        parser.error("Use a limit of 1 to 20 and 0 to 10 free hours per day.")
    journal = Journal(Path(__file__).resolve().with_name("kwork.sqlite3"))
    try:
        with sync_playwright() as playwright, playwright.chromium.launch_persistent_context(
            PROFILE, channel="chrome", headless=True
        ) as context:
            page = context.pages[0] if context.pages else context.new_page()
            page.set_default_timeout(8_000)
            cards = list(shortlist(page, journal, args.limit))
        results = []
        for project_id, project in cards:
            result = {"project_id": project_id, "url": f"https://kwork.ru/projects/{project_id}/view", **project}
            try:
                result.update(evaluate(project, args.free_hours))
            except (OSError, ValueError, KeyError, TypeError) as error:
                result.update(decision="error", reason=str(error))
            results.append(result)
        queue = build_queue(results, args.free_hours)
        report = json.dumps(results, ensure_ascii=False, indent=2)
        if args.output_dir is not None:
            args.output_dir.mkdir(parents=True, exist_ok=True)
            run_dir = Path(mkdtemp(prefix="shortlist-", dir=args.output_dir.resolve()))
            (run_dir / "report.json").write_text(report + "\n", encoding="utf-8")
            (run_dir / "queue.json").write_text(
                json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            for result in queue:
                path = run_dir / (result["project_id"] + ".json")
                path.write_text(
                    json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
            print(f"Saved report and drafts in {run_dir}", file=sys.stderr)
        print(report)
    except Error as error:
        parser.exit(1, f"Kwork shortlist failed: {error}\n")


if __name__ == "__main__":
    main()
