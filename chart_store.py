"""The reader's own drawings on the technical chart, and the chart's settings.

The owner chose to keep them on this laptop rather than in the browser
(2026-12-06): a cleared browser history must not erase a month of trend
lines, and a phone on the same panel sees the same drawings. One JSON file,
data/chart_drawings.json, git-ignored like every other piece of the reader's
own data.

Drawings are keyed per symbol AND per price series: an adjusted chart and an
as-printed one put the same past date at different prices, so a line drawn
on one would float off the candles of the other.

What the page sends is cleaned field by field before it is kept: only the
keys the chart library reads, bounded sizes, finite numbers. The page is the
panel's own, but the file outlives any one version of it.
"""

import json
import math
import os
import re
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(ROOT, "data", "chart_drawings.json")

MAX_DRAWINGS = 400          # per symbol and series
MAX_POINTS = 12             # the most any tool needs is 7
MAX_TEXT = 500              # an annotation's text
MAX_STYLE_BYTES = 4000
MAX_INDICATORS = 40
MAX_PARAMS = 8

NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,39}$")
ID = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")
KEY = re.compile(r"^\d{1,25}:(adj|raw)$")

CHART_TYPES = ("candle_solid", "candle_stroke", "ohlc", "line", "area", "heikin_ashi")
PERIODS = ("D", "W", "M")
MAGNETS = ("normal", "weak_magnet", "strong_magnet")
LAYERS = ("levels", "targets", "fib", "trend")

_LOCK = threading.Lock()


def key_for(ins_code, adjusted):
    return "%s:%s" % (ins_code, "adj" if adjusted else "raw")


def _empty():
    return {"drawings": {}, "settings": {}}


def _read():
    try:
        with open(PATH, encoding="utf-8") as fh:
            doc = json.load(fh)
    except FileNotFoundError:
        return _empty()
    except ValueError:
        # Never overwrite a file we could not read: set it aside first, so a
        # damaged save costs nothing that a look at the copy cannot recover.
        os.replace(PATH, "%s.unreadable-%d" % (PATH, int(time.time())))
        return _empty()
    if not isinstance(doc, dict):
        return _empty()
    doc.setdefault("drawings", {})
    doc.setdefault("settings", {})
    return doc


def _write(doc):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, PATH)


def _finite(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _small_json(value, limit):
    """`value` if it is plain JSON no larger than `limit` bytes, else None."""

    try:
        text = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return None
    return value if len(text.encode("utf-8")) <= limit else None


def clean_drawing(raw):
    """One drawing as the page may keep it, or None."""

    if not isinstance(raw, dict):
        return None
    name = raw.get("name")
    if not isinstance(name, str) or not NAME.match(name):
        return None

    points = []
    for point in (raw.get("points") or [])[:MAX_POINTS]:
        if not isinstance(point, dict):
            return None
        stamp = _finite(point.get("timestamp"))
        value = _finite(point.get("value"))
        if stamp is None or value is None:
            return None
        points.append({"timestamp": int(stamp), "value": value})
    if not points:
        return None

    out = {"name": name, "points": points,
           "lock": bool(raw.get("lock")),
           "visible": raw.get("visible") is not False}

    if isinstance(raw.get("id"), str) and ID.match(raw["id"]):
        out["id"] = raw["id"]

    styles = raw.get("styles")
    if isinstance(styles, dict):
        styles = _small_json(styles, MAX_STYLE_BYTES)
        if styles is not None:
            out["styles"] = styles

    extend = raw.get("extendData")
    if isinstance(extend, str):
        out["extendData"] = extend[:MAX_TEXT]
    elif isinstance(extend, dict):
        extend = _small_json(extend, MAX_TEXT * 4)
        if extend is not None:
            out["extendData"] = extend

    return out


def get_drawings(key):
    with _LOCK:
        return list(_read()["drawings"].get(key) or [])


def put_drawings(key, drawings):
    """Replace one symbol's drawings. Returns how many were kept."""

    if not KEY.match(key or ""):
        raise ValueError("bad chart key %r" % (key,))
    if not isinstance(drawings, list):
        raise ValueError("drawings must be a list")

    kept = [d for d in (clean_drawing(x) for x in drawings[:MAX_DRAWINGS]) if d]

    with _LOCK:
        doc = _read()
        if kept:
            doc["drawings"][key] = kept
        else:
            doc["drawings"].pop(key, None)
        _write(doc)
    return len(kept)


def clean_settings(raw):
    """The chart's own settings, as the page may keep them."""

    if not isinstance(raw, dict):
        return {}
    out = {}
    if raw.get("type") in CHART_TYPES:
        out["type"] = raw["type"]
    if raw.get("period") in PERIODS:
        out["period"] = raw["period"]
    if raw.get("magnet") in MAGNETS:
        out["magnet"] = raw["magnet"]
    for flag in ("adjusted", "log"):
        if isinstance(raw.get(flag), bool):
            out[flag] = raw[flag]

    layers = raw.get("layers")
    if isinstance(layers, dict):
        out["layers"] = {k: bool(layers[k]) for k in LAYERS if k in layers}

    indicators = []
    for item in (raw.get("indicators") or [])[:MAX_INDICATORS]:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if not isinstance(name, str) or not NAME.match(name):
            continue
        params = [p for p in (_finite(x) for x in (item.get("params") or [])[:MAX_PARAMS])
                  if p is not None]
        indicators.append({"name": name, "params": params})
    if isinstance(raw.get("indicators"), list):
        out["indicators"] = indicators
    return out


def get_settings():
    with _LOCK:
        return dict(_read()["settings"] or {})


def put_settings(raw):
    settings = clean_settings(raw)
    with _LOCK:
        doc = _read()
        doc["settings"] = settings
        _write(doc)
    return settings
