"""Internet and JSON functions for ANAKIN programs."""

import json
import urllib.request

from values import MAX_SIZE, type_name


def fetch(address: object) -> str:
    """The text at a web address."""
    if not isinstance(address, str) or not address.lower().startswith(("http://", "https://")):
        raise ValueError("fetch() needs an address starting with http:// or https://")
    try:
        request = urllib.request.Request(address, headers={"User-Agent": "ANAKIN/0.1"})
        with urllib.request.urlopen(request, timeout=10) as reply:
            data = reply.read(MAX_SIZE + 1)
            encoding = reply.headers.get_content_charset() or "utf-8"
    except Exception as problem:  # many kinds of network failure
        raise ValueError(f"Cannot fetch {address}: {problem}") from None
    if len(data) > MAX_SIZE:
        raise ValueError("That page is too large")
    return data.decode(encoding, "replace")


def from_json(text: object) -> object:
    if not isinstance(text, str):
        raise ValueError(f"Expected a string, got a {type_name(text)}")
    try:
        return json.loads(text)
    except (json.JSONDecodeError, RecursionError):
        raise ValueError("That is not valid JSON") from None


def to_json(value: object) -> str:
    try:
        return json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError, RecursionError):
        raise ValueError("Only lists, dictionaries and simple values can become JSON") from None
