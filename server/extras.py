"""Pictures, clips and sounds that only came along with something else, such as a sample photo in a font archive."""

from .formats import LISTED

# What usually comes together. An icon pack holds vectors and images of the same icons.
KINDS = ({"Images", "Vectors"}, {"Video", "Audio"})
# One font or model says more about an archive than its many samples or textures.
WEIGHT = dict.fromkeys(("Fonts", "Presets", "3D", "Design", "Adobe", "Add-ons"), 10)


def main_kinds(pack):
    """The types an archive is about."""
    counts = {}
    for item in pack["members"]:
        if item["group"] in LISTED:
            counts[item["group"]] = counts.get(item["group"], 0) + WEIGHT.get(item["group"], 1)
    if not counts:
        return set()
    main = max(counts, key=lambda kind: counts[kind])
    return next((kinds for kinds in KINDS if main in kinds), {main})


class Extras:
    """Answers for one request, so that every archive is only looked at once."""

    def __init__(self, collections):
        # Whatever someone collected or marked with a star was chosen on purpose.
        self.chosen = {ref for entry in collections.values() for ref in entry["items"]}
        self.kinds = {}

    def has(self, key, pack, item):
        if not pack["members"] or not any(item["group"] in kinds for kinds in KINDS) or item["id"] in self.chosen:
            return False
        if key not in self.kinds:
            self.kinds[key] = main_kinds(pack)
        return item["group"] not in self.kinds[key]
