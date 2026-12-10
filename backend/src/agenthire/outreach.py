"""Draft a three-step note and decide whether one step is allowed to send."""

from __future__ import annotations

from agenthire.config import Settings
from agenthire.models import Profile, RoleBrief

PLACEHOLDER_NAME = "[Your name]"
PLACEHOLDER_ADDRESS = "[Your mailing address]"


def draft_sequence(
    profile: Profile,
    brief: RoleBrief,
    settings: Settings,
    *,
    company: str = "",
) -> list[dict]:
    first = _greeting_name(profile.name)
    skill = profile.skills[0] if profile.skills else ""
    hook = _hook(profile)
    role_title = brief.title or "a role"
    team = company or brief.company or settings.sender_company or "the team"
    sender = settings.sender_name.strip() or PLACEHOLDER_NAME
    address = settings.physical_address.strip() or PLACEHOLDER_ADDRESS
    skill_phrase = f"your {skill} work" if skill else "your public profile"
    footer = (
        f"\n\n— {sender}\n{address}\n\n"
        'If you would rather I not email you again, reply "stop" and I will not follow up.'
    )
    initial = (
        f"Hi {first},\n\n"
        f"{hook}\n\n"
        f"I am hiring for a {role_title} role at {team}. "
        f"The work lines up with {skill_phrase}. "
        "If you are open to a short conversation, reply with a time that suits you. "
        "If the timing is wrong, no need to reply.\n"
        f"{footer}"
    )
    follow_one = (
        f"Hi {first},\n\n"
        f"I wrote last week about the {role_title} role at {team}. "
        "I will keep this short: the note was about a specific match with your public profile, "
        "not a bulk list. Happy to share the outline if it is useful.\n"
        f"{footer}"
    )
    follow_two = (
        f"Hi {first},\n\n"
        f"I will close the loop on the {role_title} role. "
        "I will not follow up again unless you want me to.\n"
        f"{footer}"
    )
    subject_skill = f" — {skill}" if skill else ""
    return [
        {"step": 1, "delay_days": 0, "subject": f"{role_title}{subject_skill}", "body": initial},
        {"step": 2, "delay_days": 4, "subject": f"Re: {role_title}", "body": follow_one},
        {"step": 3, "delay_days": 7, "subject": f"Closing the loop on {role_title}", "body": follow_two},
    ]


def send_block_reason(
    status: str,
    sequence: list[dict],
    *,
    gmail_connected: bool,
    recipient: str | None,
    sent_steps: list[int],
) -> str | None:
    """Return a reason to refuse, or None when this step may be sent."""
    if status not in {"approved", "sent"}:
        return "Approve the draft before anything can be sent."
    blob = "\n".join(f"{item.get('subject', '')}\n{item.get('body', '')}" for item in sequence)
    if PLACEHOLDER_NAME in blob or PLACEHOLDER_ADDRESS in blob:
        return "Replace the sender name and mailing address placeholders before sending."
    if not gmail_connected:
        return "Gmail is not connected. Set GMAIL_ACCESS_TOKEN. The approved draft is saved and nothing was sent."
    if not _usable_email(recipient):
        return "This profile has no public email. Nothing was sent."
    if next_unsent_step(sequence, sent_steps) is None:
        return "Every step in this sequence was already sent."
    return None


def next_unsent_step(sequence: list[dict], sent_steps: list[int]) -> dict | None:
    sent = {int(step) for step in sent_steps}
    for item in sequence:
        if int(item.get("step", 0)) not in sent:
            return item
    return None


def _usable_email(value: str | None) -> bool:
    if not value:
        return False
    text = value.strip()
    return "@" in text and " " not in text


def _greeting_name(name: str) -> str:
    cleaned = " ".join((name or "").split())
    if not cleaned:
        return "there"
    if " " not in cleaned:
        return cleaned
    return cleaned.split()[0]


def _hook(profile: Profile) -> str:
    for blob in profile.evidence_blobs:
        text = " ".join(blob.split())
        if not text:
            continue
        if len(text) > 180:
            text = text[:177].rstrip() + "..."
        return f'I was reading your public profile and this stood out: "{text}"'
    return "I found your public profile while looking for people whose work matches this role."
