"""Check values that arrive from the browser."""

from urllib.parse import urlsplit


def as_url(value):
    try:
        parts = urlsplit(value)
        return value if parts.scheme in {"http", "https"} and parts.hostname else ""
    except ValueError:
        return ""


def text(fields, name):
    value = fields.get(name, "")
    if not isinstance(value, str):
        raise ValueError(f"Invalid value for {name}.")
    return value.strip()


def strings(fields, name):
    value = fields.get(name, [])
    if not isinstance(value, list) or not all(isinstance(entry, str) for entry in value):
        raise ValueError(f"Invalid value for {name}.")
    return list(dict.fromkeys(entry.strip() for entry in value if entry.strip()))


def web_address(fields, name, label):
    value = text(fields, name)
    if value and not as_url(value):
        raise ValueError(f"Enter a complete {label} beginning with http:// or https://.")
    return value
