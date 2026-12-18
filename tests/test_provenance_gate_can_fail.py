"""The provenance eval slice must be able to fail (v0.4).

A gate you have never seen go red proves nothing. These tests sabotage the
server's hashing and its review logic and require the slice to catch each one.
"""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "evals"))

import run_evals  # noqa: E402

GOLDEN = yaml.safe_load(run_evals.GOLDEN.read_text())["provenance"]


def _fresh_indexes():
    run_evals._INDEXES.clear()


def test_hash_drift_is_caught(monkeypatch):
    import grounded_mcp.provenance as prov
    monkeypatch.setattr(prov, "normalise", lambda text: text)  # drop normalisation
    _fresh_indexes()
    try:
        res = run_evals.eval_provenance(GOLDEN)
    finally:
        _fresh_indexes()
    assert res["hash_mismatch"] > 0


def test_unknown_reported_as_current_is_caught(monkeypatch):
    real = run_evals.review_status

    def lenient(last, today, max_age=180):
        out = real(last, today, max_age)
        if out["status"] == "unknown":
            out["status"] = "current"
        return out

    monkeypatch.setattr(run_evals, "review_status", lenient)
    res = run_evals.eval_provenance(GOLDEN)
    assert res["review_wrong"] > 0


def test_untouched_server_passes():
    _fresh_indexes()
    res = run_evals.eval_provenance(GOLDEN)
    assert res["hash_mismatch"] == 0 and res["review_wrong"] == 0 and res["fail"] == 0
