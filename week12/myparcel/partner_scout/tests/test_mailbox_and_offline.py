from __future__ import annotations

import json
import socket
from datetime import date
from pathlib import Path

import pytest
from partner_scout.classifier import ReplyClassifier
from partner_scout.corpus import CorpusAdapter
from partner_scout.drafter import Drafter
from partner_scout.mailbox import MailboxAdapter, MailboxError
from partner_scout.schemas import CampaignSpec, Draft
from partner_scout.scoring import ScoringRules


def test_inbox_is_read_only_and_has_all_messages(inbox_path: Path, sent_dir: Path) -> None:
    before = inbox_path.read_bytes()
    adapter = MailboxAdapter(inbox_path, sent_dir)
    assert len(adapter.messages()) == 13
    assert adapter.sent_messages() == ()
    assert inbox_path.read_bytes() == before


def test_find_requires_inbound(inbox_path: Path, sent_dir: Path) -> None:
    adapter = MailboxAdapter(inbox_path, sent_dir)
    assert adapter.find(message_id="M-002").direction == "inbound"
    assert adapter.find(thread_id="T-001").id == "M-002"
    with pytest.raises(MailboxError, match="inbound"):
        adapter.find(message_id="M-001")
    with pytest.raises(MailboxError, match="not found"):
        adapter.find(message_id="M-999")


def test_sent_folder_is_separate_and_labelled(inbox_path: Path, sent_dir: Path) -> None:
    before = inbox_path.read_bytes()
    adapter = MailboxAdapter(inbox_path, sent_dir)
    draft = Draft(
        subject_nl="[SIMULATIE] Test",
        subject_en="[SIMULATION] Test",
        dutch="[SIMULATIE — NIET VERZONDEN]\n\nTest",
        english="[SIMULATION — NOT SENT]\n\nTest",
    )
    record = adapter.append_sent(
        lead_id="L-1",
        to="planning@vandijktransport.test",
        draft=draft,
        demo_date=date(2026, 11, 20),
    )
    assert record["id"] == "M-101"
    assert record["thread_id"] == "T-101"
    assert record["simulated"] is True
    assert record["direction"] == "outbound"
    assert record["date"].startswith("2026-11-20")
    assert inbox_path.read_bytes() == before

    saved = json.loads((sent_dir / "sent.json").read_text(encoding="utf-8"))
    assert saved["messages"][0]["body"].startswith("[SIMULATIE")
    assert len(adapter.sent_messages()) == 1


def test_latest_reply_by_domain(inbox_path: Path, sent_dir: Path) -> None:
    adapter = MailboxAdapter(inbox_path, sent_dir)
    message = adapter.latest_inbound_for_domain("vandijktransport.test")
    assert message.id == "M-002"
    with pytest.raises(MailboxError, match="No simulated reply"):
        adapter.latest_inbound_for_domain("unknown.test")


def test_full_scout_rules_path_opens_no_socket(
    monkeypatch: pytest.MonkeyPatch,
    corpus_dir: Path,
    inbox_path: Path,
    sent_dir: Path,
    campaign_spec: CampaignSpec,
) -> None:
    def refuse_connect(self, address):  # type: ignore[no-untyped-def]
        raise AssertionError(f"unexpected network connection to {address!r}")

    monkeypatch.setattr(socket.socket, "connect", refuse_connect)
    monkeypatch.setattr(socket, "create_connection", refuse_connect)

    profiles = CorpusAdapter(corpus_dir).load()
    ranked = ScoringRules(campaign_spec).rank(profiles)
    assert ranked
    draft = Drafter().draft(ranked[0].profile, campaign_spec)
    assert draft.simulated
    mailbox = MailboxAdapter(inbox_path, sent_dir)
    result = ReplyClassifier().classify(
        mailbox.find(thread_id="T-001"), "simulated-emails/inbox.json#M-002"
    )
    assert result.classification == "INTERESTED"
