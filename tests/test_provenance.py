"""Provenance on reads (v0.4): content hashes, owners and review status.

The hash vectors in hash_vectors.json are shared with grounded-brain, which
refuses a write whose base_hash no longer matches. If either repo's hashing
drifts, a hash read here stops being usable as a base_hash there, so both repos
test against the same file.
"""
import datetime as dt
import json
from pathlib import Path

import pytest

from grounded_mcp.config import Config
from grounded_mcp.provenance import (
    HASH_SPEC, content_hash, normalise, parse_date, review_status)
from grounded_mcp.server import build_server
from grounded_mcp.vault import parse_note

HERE = Path(__file__).parent
VAULT = HERE.parent / "demo_vault"
VECTORS = json.loads((HERE / "hash_vectors.json").read_text(encoding="utf-8"))
TODAY = dt.date(2026, 12, 18)


@pytest.mark.parametrize("v", VECTORS["text_vectors"], ids=lambda v: v["name"])
def test_text_vectors(v):
    assert normalise(v["input"]) == v["normalised"]
    assert content_hash(v["input"]) == v["hash"]


def test_document_vector(tmp_path):
    doc = VECTORS["document_vector"]
    (tmp_path / doc["path"]).write_text(doc["input"], encoding="utf-8")
    note = parse_note(tmp_path, tmp_path / doc["path"])
    assert VECTORS["spec"] == HASH_SPEC
    assert note.content_hash == doc["note_hash"]
    assert [(s.citation_id, s.hash) for s in note.sections] == [
        (s["citation_id"], s["hash"]) for s in doc["sections"]]


def test_cosmetic_changes_do_not_change_the_hash():
    base = "# Title\n\nBody text.\n"
    assert content_hash(base) == content_hash("# Title  \r\n\r\nBody text.\r\n\r\n")


def test_real_edits_change_the_hash():
    assert content_hash("Rollback takes 90 seconds.") != content_hash("Rollback takes 60 seconds.")


def test_frontmatter_edit_changes_note_hash_not_section_hash(tmp_path):
    a = "---\nowner: A\n---\n# Doc\n\nSame body.\n"
    b = "---\nowner: B\n---\n# Doc\n\nSame body.\n"
    (tmp_path / "a.md").write_text(a)
    (tmp_path / "b.md").write_text(b)
    na, nb = parse_note(tmp_path, tmp_path / "a.md"), parse_note(tmp_path, tmp_path / "b.md")
    assert na.content_hash != nb.content_hash
    assert na.sections[0].hash == nb.sections[0].hash


@pytest.mark.parametrize("value,expected", [
    (dt.date(2026, 1, 2), dt.date(2026, 1, 2)),
    ("2026-01-02", dt.date(2026, 1, 2)),
    ("next week", None),
    (None, None),
    (20260102, None),
])
def test_parse_date(value, expected):
    assert parse_date(value) == expected


@pytest.mark.parametrize("verified,status", [
    (dt.date(2026, 12, 18), "current"),
    (TODAY - dt.timedelta(days=180), "current"),   # boundary is inclusive
    (TODAY - dt.timedelta(days=181), "due"),
    (None, "unknown"),
    (dt.date(2027, 1, 1), "unknown"),              # a future date is not a review
])
def test_review_status(verified, status):
    assert review_status(verified, TODAY, 180)["status"] == status


def _tools(monkeypatch):
    # Calls the registered tool functions directly (the same functions the
    # transport dispatches to); test_http.py covers the wire.
    monkeypatch.setenv("GROUNDED_VAULT", str(VAULT))
    monkeypatch.setenv("GROUNDED_PROFILE", "staff")
    monkeypatch.setenv("GROUNDED_TODAY", TODAY.isoformat())
    server = build_server(Config.from_env())
    return {t.name: t.fn for t in server._tool_manager.list_tools()}


def test_read_note_carries_provenance(monkeypatch):
    tools = _tools(monkeypatch)
    out = tools["read_note"]("internal/engineering/incident-runbook.md")
    raw = (VAULT / "internal/engineering/incident-runbook.md").read_text(encoding="utf-8")
    assert out["hash"] == content_hash(raw)
    assert out["hash_spec"] == HASH_SPEC
    assert out["owner"] == "Tom Okafor"
    assert out["last_verified"] == "2026-03-02"
    assert out["review"]["status"] == "due"
    assert all(s["hash"].startswith("sha256:") for s in out["sections"])
    json.dumps(out)  # tool output must stay JSON, dates included


def test_search_hits_carry_review_status(monkeypatch):
    tools = _tools(monkeypatch)
    out = tools["search"]("how do I roll back a deploy")
    assert not out["abstained"]
    assert {h["review"] for h in out["hits"]} <= {"current", "due", "unknown"}


def test_bad_review_days_refuses_to_start(monkeypatch):
    monkeypatch.setenv("GROUNDED_VAULT", str(VAULT))
    monkeypatch.setenv("GROUNDED_PROFILE", "staff")
    monkeypatch.setenv("GROUNDED_REVIEW_DAYS", "soon")
    with pytest.raises(ValueError):
        Config.from_env()



@pytest.mark.parametrize("v", VECTORS["split_vectors"], ids=lambda v: v["name"])
def test_split_vectors(v, tmp_path):
    # Section-splitting edge cases, shared with grounded-brain.
    (tmp_path / v["path"]).write_text(v["input"], encoding="utf-8", newline="")
    note = parse_note(tmp_path, tmp_path / v["path"])
    assert [(s.citation_id, s.hash) for s in note.sections] == [
        (s["citation_id"], s["hash"]) for s in v["sections"]]
