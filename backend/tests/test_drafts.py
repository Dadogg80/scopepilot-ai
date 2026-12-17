import pytest

from scopepilot import drafts


def test_saving_and_reopening_sends_nothing(tmp_path):
    sent = []
    drafts.save_version(tmp_path, "run-1", "offer", "Offer text v1")
    drafts.reopen(tmp_path, "run-1", "offer")
    assert sent == []
    assert drafts.reopen(tmp_path, "run-1", "offer")["body"] == "Offer text v1"


def test_each_save_appends_a_version_and_keeps_history(tmp_path):
    drafts.save_version(tmp_path, "run-2", "offer", "v1 text")
    drafts.save_version(tmp_path, "run-2", "offer", "v2 text")
    latest = drafts.reopen(tmp_path, "run-2", "offer")
    assert latest["version"] == 2 and latest["body"] == "v2 text"
    assert (tmp_path / "run-2" / "drafts" / "offer" / "v0001.json").exists()


def test_explicit_send_sends_the_stored_version_exactly_once(tmp_path):
    sent = []
    drafts.save_version(tmp_path, "run-3", "clarification", "Question?")
    record = drafts.send(tmp_path, "run-3", "clarification", 1, sent.append)
    assert sent == ["Question?"] and record["sent"] is True
    with pytest.raises(drafts.DraftError):
        drafts.send(tmp_path, "run-3", "clarification", 1, sent.append)
    assert sent == ["Question?"]


def test_a_later_revision_does_not_change_a_sent_version(tmp_path):
    drafts.save_version(tmp_path, "run-4", "offer", "sent text")
    drafts.send(tmp_path, "run-4", "offer", 1, lambda body: None)
    drafts.save_version(tmp_path, "run-4", "offer", "new text")
    first = drafts._versions(tmp_path / "run-4" / "drafts" / "offer")[0]
    assert first["body"] == "sent text" and first["sent"] is True


def test_unknown_kind_and_missing_version_are_rejected(tmp_path):
    with pytest.raises(drafts.DraftError):
        drafts.save_version(tmp_path, "run-5", "invoice", "x")
    with pytest.raises(drafts.DraftError):
        drafts.send(tmp_path, "run-5", "offer", 3, lambda body: None)
