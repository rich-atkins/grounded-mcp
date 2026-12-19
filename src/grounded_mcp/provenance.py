"""Provenance on reads (v0.4): a content hash, a named owner and a review status.

An agent that relies on a note should know three things about it besides its
text: exactly which version it read (so a later write can prove nothing moved
underneath it), who answers for it, and how long since anyone checked it.

The hash follows ``grounded-hash/1`` (docs/hash-spec.md). The spec is shared
with grounded-brain, which refuses a write whose ``base_hash`` no longer matches,
so a hash read here can be handed to a write there. Both repos test against the
same vectors in ``tests/hash_vectors.json``.

This server stays read-only. A hash is not a lock: it lets a WRITER detect that
the document changed since it was read. The write path, and the lock that makes
that check atomic, live in grounded-brain.
"""

from __future__ import annotations

import datetime as dt
import hashlib

HASH_SPEC = "grounded-hash/1"
DEFAULT_REVIEW_DAYS = 180


def normalise(text: str) -> str:
    """Line endings to LF, trailing whitespace off every line, trailing blank
    lines dropped. Cosmetic differences must not look like edits."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    return "\n".join(lines).rstrip("\n")


def content_hash(text: str) -> str:
    """``sha256:<hex>`` of the normalised UTF-8 text."""
    digest = hashlib.sha256(normalise(text).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def parse_date(value) -> dt.date | None:
    """A frontmatter date: YAML already gives a ``date`` for unquoted ISO dates;
    a quoted ISO string is accepted too. Anything else is unknown, not today."""
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        try:
            return dt.date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def parse_owner(value) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def review_status(last_verified: dt.date | None, today: dt.date,
                  max_age_days: int = DEFAULT_REVIEW_DAYS) -> dict:
    """``current`` | ``due`` | ``unknown``.

    Unknown is not current. A note nobody has dated is reported as unknown,
    never silently treated as fresh. A date in the future is also unknown:
    it is a typo or a promise, and neither is evidence of a review.
    """
    if last_verified is None or last_verified > today:
        return {"status": "unknown", "age_days": None, "max_age_days": max_age_days}
    age = (today - last_verified).days
    status = "current" if age <= max_age_days else "due"
    return {"status": status, "age_days": age, "max_age_days": max_age_days}
