"""Submit a prepared offer through a verified browser form."""
from dataclasses import dataclass
from typing import Literal

from playwright.sync_api import Error, Locator, expect

from journal import Journal


@dataclass(frozen=True)
class OfferForm:
    price: Locator
    deadline: Locator
    message: Locator
    submit: Locator
    # Bind this to the success indicator for this specific project.
    confirmation: Locator


def submit_offer(
    journal: Journal, project_id: str, draft: dict, form: OfferForm
) -> Literal["sent", "duplicate_or_limit", "already_visible", "unconfirmed"]:
    if draft.get("decision") != "offer":
        raise ValueError("Only validated offer drafts can be submitted.")

    if form.confirmation.is_visible():
        return "already_visible"

    price = draft["price"]
    days = draft["deadline_days"]
    message = draft["draft"]
    if type(days) is not int or days < 1:
        raise ValueError("Deadline must be a positive number of days.")

    form.price.fill(str(price))
    form.deadline.fill(str(days))
    form.message.fill(message)

    return commit_offer(journal, project_id, draft, form.submit, form.confirmation)


def commit_offer(
    journal: Journal, project_id: str, draft: dict, submit: Locator, confirmation: Locator
) -> Literal["sent", "duplicate_or_limit", "already_visible", "unconfirmed"]:
    """Reserve before clicking and keep pending if the outcome is unknown."""
    if confirmation.is_visible():
        return "already_visible"
    if not journal.reserve(project_id, draft["price"], str(draft["deadline_days"]), draft["draft"]):
        return "duplicate_or_limit"

    try:
        submit.click(timeout=5_000)
        expect(confirmation).to_be_visible(timeout=5_000)
    except (Error, AssertionError):
        return "unconfirmed"

    journal.mark_sent(project_id)
    return "sent"
