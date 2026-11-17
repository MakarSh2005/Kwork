"""Fill the Kwork proposal form in an authenticated Playwright page."""
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Error, Page, expect

from journal import Journal

DEADLINES = {
    1: "1 день", 2: "2 дня", 3: "3 дня", 4: "4 дня", 5: "5 дней",
    6: "6 дней", 7: "7 дней", 10: "10 дней", 14: "2 недели", 21: "3 недели",
}


def fill_kwork_form(page: Page, project_id: str, draft: dict, title: str) -> None:
    """Fill and verify the visible fields. The caller controls final submission."""
    url = urlsplit(page.url)
    if (
        url.scheme != "https" or url.netloc != "kwork.ru" or url.path != "/new_offer"
        or parse_qs(url.query).get("project") != [project_id]
    ):
        raise ValueError("Open the offer form for the specified Kwork project.")
    if draft.get("decision") != "offer":
        raise ValueError("Expected an offer draft.")
    message, price, days = (draft[key] for key in ("draft", "price", "deadline_days"))
    title = title.strip()
    if not 150 <= len(message.strip()) <= 2000 or not 1 <= len(title) <= 70:
        raise ValueError("Description must be 150–2000 characters and title 1–70.")
    if type(price) is not int or price <= 0 or type(days) is not int or days not in DEADLINES:
        raise ValueError("The price or deadline is invalid for this form.")

    editors = page.locator(".trumbowyg-editor[contenteditable]:visible")
    expect(editors).to_have_count(2)
    description, order_title = editors.nth(0), editors.nth(1)
    price_field = page.locator("#offer-custom-price")
    bounds = (price_field.get_attribute("placeholder") or "").split("-")
    amounts = [part.replace(" ", "").replace("\u00a0", "").replace("\u202f", "") for part in bounds]
    if len(amounts) != 2 or not all(amount.isdecimal() for amount in amounts):
        raise ValueError("Could not read the permitted price range.")
    lower, upper = map(int, amounts)
    if not lower <= price <= upper:
        raise ValueError(f"Kwork requires a price between {lower} and {upper}.")

    description.fill(message)
    order_title.fill(title)
    price_field.fill(str(price))
    deadline = page.locator('[role="combobox"]:visible').filter(
        has=page.locator(".duration-select__icon")
    )
    expect(deadline).to_have_count(1)
    if deadline.get_attribute("aria-expanded") != "true":
        deadline.locator(".vs__actions").click()
    expect(deadline).to_have_attribute("aria-expanded", "true")
    page.get_by_role("option", name=DEADLINES[days], exact=True).click()
    expect(description).to_have_text(message)
    expect(order_title).to_have_text(title)
    expect(price_field).to_have_value(str(price))
    expect(deadline.locator(".duration-select__selected-option")).to_have_value(
        DEADLINES[days]
    )


def submit_kwork_offer(page: Page, journal: Journal, project_id: str, draft: dict, title: str):
    """Send once and reconcile against the authenticated offer history."""
    if journal.contains(project_id):
        return "sent" if _reconcile_in_browser(page, journal, project_id) else "already_recorded"

    history = page.context.new_page()
    try:
        history.goto("https://kwork.ru/offers", wait_until="domcontentloaded", timeout=10_000)
        expect(history.locator('a[href="/offers"]:visible').first).to_be_visible(timeout=8_000)
        if _project_in_history(history, project_id):
            return "already_visible"
    finally:
        history.close()

    fill_kwork_form(page, project_id, draft, title)
    submit = page.get_by_role("button", name='Предложить', exact=True)
    expect(submit).to_be_enabled(timeout=5_000)
    if not journal.reserve(project_id, draft["price"], str(draft["deadline_days"]), draft["draft"]):
        return "duplicate_or_limit"
    try:
        submit.click(timeout=5_000)
    except Error:
        pass  # The click may have reached the server.
    return "sent" if _reconcile_in_browser(page, journal, project_id) else "unconfirmed"


def _reconcile_in_browser(page: Page, journal: Journal, project_id: str) -> bool:
    history = None
    try:
        history = page.context.new_page()
        history.goto("https://kwork.ru/offers", wait_until="domcontentloaded", timeout=10_000)
        for attempt in range(3):
            if reconcile_kwork_offer(history, journal, project_id):
                return True
            if attempt < 2:
                history.reload(wait_until="domcontentloaded", timeout=10_000)
        return False
    except (Error, ValueError):
        return False
    finally:
        if history is not None:
            history.close()


def reconcile_kwork_offer(page: Page, journal: Journal, project_id: str) -> bool:
    """Mark a pending offer sent if its project appears in the offer history."""
    return _project_in_history(page, project_id) and journal.mark_sent(project_id)


def _project_in_history(page: Page, project_id: str) -> bool:
    url = urlsplit(page.url)
    if (url.scheme, url.netloc, url.path) != ("https", "kwork.ru", "/offers"):
        raise ValueError("Open the Kwork offer history.")
    if not project_id.isascii() or not project_id.isdecimal():
        raise ValueError("Expected a numeric project ID.")

    hrefs = [f"/projects/{project_id}", f"/projects/{project_id}/view"]
    selectors = [
        f'h1 a[href="{prefix}{href}"]:visible, '
        f'h2 a[href="{prefix}{href}"]:visible, '
        f'h3 a[href="{prefix}{href}"]:visible'
        for href in hrefs
        for prefix in ("", "https://kwork.ru")
    ]
    match = page.locator(", ".join(selectors)).first
    try:
        match.wait_for(state="visible", timeout=3_000)
    except Error:
        return False
    return True


