"""What needs attention about rights: licenses that end soon, and files in a collection that may not be used freely."""

from datetime import date, timedelta

NOTICE = timedelta(days=30)


def expiring(rows, today=None):
    """Sources whose license ended or ends soon, the most urgent first."""
    limit = ((today or date.today()) + NOTICE).isoformat()
    found = {}
    for source, _, pack, _, _ in rows:
        expires = pack.get("rights", {}).get("expires", "")
        # The files of a folder can have been added with different dates. The earliest counts.
        if expires and expires <= limit and expires < found.get(source["id"], {"expires": "9999"})["expires"]:
            found[source["id"]] = {"id": source["id"], "name": source["name"], "expires": expires}
    return sorted(found.values(), key=lambda entry: (entry["expires"], entry["name"].casefold()))


def restrictions(rights, today=None):
    """Why files are not free for commercial work, with the number of files for each reason."""
    today = (today or date.today()).isoformat()
    counts = {}
    for usage, expires in rights:
        reason = "expired" if expires and expires < today else "none" if not usage else "" if usage == "commercial" else usage
        if reason:
            counts[reason] = counts.get(reason, 0) + 1
    return counts
