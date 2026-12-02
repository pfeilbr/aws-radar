"""Event pages (config/events.yaml -> site/data/e/<id>.js)."""

import json
import re
from datetime import UTC, datetime

import radar.build as build
from radar.build import load_events, write_events

STATUSES = {"GA", "preview", "gated preview", "available", "announced"}
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def test_events_config():
    events = load_events()
    assert len({e["id"] for e in events}) == len(events)
    for e in events:
        assert re.fullmatch(r"[a-z0-9-]+", e["id"]) and e["name"]
        assert all(DAY.fullmatch(e[k]) for k in ("window_start", "start", "end", "curated_as_of"))
        assert e["window_start"] <= e["start"] <= e["end"]
        for link in e.get("links", []):
            assert link["label"] and link["url"].startswith("https://")
        for theme in e.get("themes", []):
            for h in theme["items"]:
                assert h["title"] and h["url"].startswith("https://"), h
                assert h.get("status", "GA") in STATUSES, h


def _d(id_, day, src="aws-whats-new", url=None, title="x", tags=("GA",)):
    return {"id": id_, "d": f"{day}T08:00:00Z", "t": title, "u": url or f"https://aws.amazon.com/{id_}/",
            "src": src, "svc": ["s3"], "tags": list(tags), "s": f"summary {id_}"}


def test_write_events_window_and_highlights(tmp_path, monkeypatch, cat):
    monkeypatch.setattr(build, "SITE_DIR", tmp_path)
    monkeypatch.setattr(build, "load_events", lambda: [{
        "id": "ev", "name": "Ev", "start": "2026-11-30", "end": "2026-12-04", "window_start": "2026-11-16",
        "curated_as_of": "2026-12-02", "summary": ["one"],
        "themes": [{"name": "T", "items": [{"title": "Hl", "status": "GA", "url": "https://aws.amazon.com/in/?utm_source=x"},
                                           {"title": "No item", "url": "https://example.com/"}]}]}])
    digests = [
        _d("in", "2026-12-01"),
        _d("late", "2026-12-05"),                                       # day after end: kept (UTC)
        _d("before", "2026-11-15"), _d("after", "2026-12-06"),          # outside the window
        _d("hn-on", "2026-12-02", src="hacker-news", title="My re:Invent notes"),
        _d("hn-off", "2026-12-02", src="hacker-news", title="Unrelated"),
    ]
    meta = write_events(digests, cat, {}, datetime(2026, 12, 2, tzinfo=UTC))
    assert meta[0]["launches"] == 2 and meta[0]["launches_week"] == 2
    text = (tmp_path / "data" / "e" / "ev.js").read_text()
    assert text.startswith('RADAR_LOAD("event:ev",')
    payload = json.loads(text[text.index(",") + 1:-3])
    assert {d["id"] for d in payload["items"]} == {"in", "late", "hn-on"}
    hl, missing = payload["themes"][0]["items"]
    assert hl["id"] == "in" and hl["s"] == "summary in" and hl["svc"] == ["s3"]
    assert "id" not in missing and missing["st"] == ""
