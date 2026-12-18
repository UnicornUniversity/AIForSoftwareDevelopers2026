"""Mock mailbox adapter.

Reads the fixture inbox and appends approved outbound messages to a separate
``mock-sent/sent.json`` file. It never opens a mail client, SMTP connection or real inbox.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from .schemas import Draft, MailMessage

_SENT_NOTE = (
    "SYNTHETIC TRAINING DATA — NOT A REAL COMPANY. Mock sent folder only. "
    "No message was sent."
)


class MailboxError(ValueError):
    """The local mock mailbox fixture is missing or malformed."""


class MailboxAdapter:
    def __init__(self, inbox_path: Path, sent_dir: Path) -> None:
        self.inbox_path = inbox_path
        self.sent_dir = sent_dir

    def _read_inbox(self) -> list[MailMessage]:
        if not self.inbox_path.is_file():
            raise MailboxError(f"Mock inbox not found: {self.inbox_path.name}")
        try:
            raw = json.loads(self.inbox_path.read_text(encoding="utf-8"))
            return [MailMessage.model_validate(item) for item in raw.get("messages", [])]
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            raise MailboxError("Mock inbox is unreadable or has an invalid message") from exc

    def messages(self) -> tuple[MailMessage, ...]:
        return tuple(self._read_inbox())

    def sent_messages(self) -> tuple[dict, ...]:
        path = self.sent_dir / "sent.json"
        if not path.is_file():
            return ()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise MailboxError("Mock sent folder is unreadable") from exc
        return tuple(raw.get("messages", []))

    def find(
        self, *, message_id: str | None = None, thread_id: str | None = None
    ) -> MailMessage:
        messages = self._read_inbox()
        if message_id:
            for message in messages:
                if message.id == message_id:
                    if message.direction != "inbound":
                        raise MailboxError("Only inbound simulated messages can be processed")
                    return message
            raise MailboxError(f"Simulated inbound message not found: {message_id}")
        if thread_id:
            inbound = [
                message
                for message in messages
                if message.thread_id == thread_id and message.direction == "inbound"
            ]
            if not inbound:
                raise MailboxError(f"No inbound message in simulated thread: {thread_id}")
            return max(inbound, key=lambda message: message.date)
        raise MailboxError("Provide message_id or thread_id")

    def latest_inbound_for_domain(self, domain: str) -> MailMessage:
        domain = domain.casefold()
        inbound = [
            message
            for message in self._read_inbox()
            if message.direction == "inbound" and message.sender_domain == domain
        ]
        if not inbound:
            raise MailboxError(f"No simulated reply for sender domain: {domain}")
        return max(inbound, key=lambda message: message.date)

    def _next_ids(self) -> tuple[str, str]:
        highest = 100
        for message in self._read_inbox():
            match = re.fullmatch(r"M-(\d+)", message.id)
            if match:
                highest = max(highest, int(match.group(1)))
        for message in self.sent_messages():
            match = re.fullmatch(r"M-(\d+)", str(message.get("id", "")))
            if match:
                highest = max(highest, int(match.group(1)))
        number = highest + 1
        return f"M-{number}", f"T-{number}"

    def append_sent(
        self,
        *,
        lead_id: str,
        to: str,
        draft: Draft,
        demo_date: date,
    ) -> dict:
        if not to:
            raise MailboxError("Lead has no simulated contact address")
        message_id, thread_id = self._next_ids()
        record = {
            "id": message_id,
            "thread_id": thread_id,
            "date": f"{demo_date.isoformat()}T09:00:00Z",
            "from": "marek.novak@myparcel.test",
            "to": to,
            "subject": draft.subject_nl,
            "direction": "outbound",
            "simulated": True,
            "language": "nl",
            "approved_by": "owner",
            "lead_id": lead_id,
            "body": draft.dutch,
        }
        existing = list(self.sent_messages())
        existing.append(record)
        self.sent_dir.mkdir(parents=True, exist_ok=True)
        path = self.sent_dir / "sent.json"
        temp = self.sent_dir / "sent.json.tmp"
        payload = {"note": _SENT_NOTE, "messages": existing}
        temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(path)
        return record
