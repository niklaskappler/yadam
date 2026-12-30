import io
import json
import unittest

from server.library import Library
from server.presets import MAX_COVERS, chapters, covers, describe_preset, group_flat_presets, lightroom_group, natural, undescribed
from support import LibraryCase


def group_of(name):
    return f"<x><crs:Group><rdf:Alt><rdf:li xml:lang='x-default'>{name}</rdf:li></rdf:Alt></crs:Group></x>"


class PresetsTest(unittest.TestCase):
    def test_the_lightroom_group_is_read(self):
        self.assertEqual(lightroom_group(io.BytesIO(group_of("Film &amp; Grain / Warm").encode())), "Film & Grain - Warm")
        self.assertEqual(lightroom_group(io.BytesIO(group_of("Größe").encode("utf-16"))), "Größe")
        self.assertEqual(lightroom_group(io.BytesIO(b"<x/>")), "")

    def test_the_group_of_an_embedded_look_is_ignored(self):
        look = f"<crs:Look><y>{group_of('Profiles')}</y></crs:Look>"
        self.assertEqual(lightroom_group(io.BytesIO((look + group_of("Mine")).encode())), "Mine")
        self.assertEqual(lightroom_group(io.BytesIO(look.encode())), "")

    def test_templates_are_sorted_by_what_they_hold(self):
        for kind, expected in {"Develop": (True, "Presets"), "LocalizedAdjustmentPreset": (False, "Presets"), "Export": (False, "Other")}.items():
            item = {"ext": "lrtemplate", "group": "Presets"}
            describe_preset(item, io.BytesIO(f's = {{ type = "{kind}" }}'.encode()))
            self.assertEqual((item["develop"], item["group"]), expected)
        unreadable = {"ext": "lrtemplate", "group": "Presets"}
        self.assertTrue(undescribed(unreadable))
        describe_preset(unreadable, None)
        self.assertFalse(undescribed(unreadable))

    def test_numbers_sort_by_value(self):
        self.assertEqual(sorted(["Look 10", "look 2", "Look 1"], key=natural), ["Look 1", "look 2", "Look 10"])

    def test_folders_win_over_lightroom_groups(self):
        presets = [{"id": "a", "presetGroup": "Warm"}, {"id": "b", "presetGroup": "Cold"}]
        flat, nested = {"a": "", "b": ""}, {"a": "", "b": "Film"}
        group_flat_presets(presets, flat)
        group_flat_presets(presets, nested)
        self.assertEqual((flat, nested), ({"a": "Warm", "b": "Cold"}, {"a": "", "b": "Film"}))

    def test_covers_come_from_many_chapters_and_leave_resets_for_last(self):
        def preset(folder, name, **more):
            return {"id": folder + name, "name": name, "folder": folder, "ext": "xmp", "size": 9, **more}
        presets = [preset("Film", "Reset"), preset("Film", "Warm"), preset("Mono", "Dark"), preset("Mono", "Empty", size=0), preset("Mono", "Locked", locked=True)]
        parts = chapters([item["folder"] for item in presets])
        self.assertEqual([cover["name"] for cover in covers(presets, parts)], ["Warm", "Reset", "Dark"])
        many = [preset(f"Part {number}", "Look") for number in range(20)]
        chosen = covers(many, chapters([item["folder"] for item in many]))
        self.assertEqual(len({cover["id"] for cover in chosen}), MAX_COVERS)


class PresetsInTheLibraryTest(LibraryCase):
    def test_presets_of_a_zip_form_one_pack_with_its_folders_as_chapters(self):
        key, _ = self.github_pack()
        self.library.add(io.BytesIO(b"<x/>"), 4, "Single.xmp")
        view = self.library.browse({"group": ["Presets"]})
        self.assertEqual((view["matches"], view["sets"], view["found"], view["groups"]["Presets"]), (2, 1, 4, 4))
        pack, single = view["items"]
        self.assertEqual((pack["set"]["id"], pack["set"]["name"], pack["set"]["count"]), (key, "someone/looks", 3))
        self.assertEqual(pack["set"]["chapters"], [{"path": "Kodak", "count": 1}, {"path": "Leica", "count": 2}])
        self.assertEqual({cover["name"] for cover in pack["set"]["covers"]}, {"Gold.xmp", "M9.xmp", "Mono.xmp"})
        self.assertEqual(single["name"], "Single.xmp")
        # A search for the pack finds the pack. A search for a preset finds the preset.
        self.assertEqual(self.library.browse({"q": ["someone"], "group": ["Presets"]})["sets"], 1)
        found = self.library.browse({"q": ["m9"]})
        self.assertEqual((found["sets"], [item["name"] for item in found["items"]]), (0, ["M9.xmp"]))
        self.assertEqual(self.library.browse({"source": [key], "group": ["Presets"]})["matches"], 3)

    def test_whole_packs_and_single_presets_can_be_collected(self):
        key, _ = self.github_pack()
        preset = self.library.browse({"q": ["m9"]})["items"][0]["id"]
        collection = self.library.add_collection({"name": "Film", "add": ["set:" + key]})
        self.assertEqual(self.library.browse({"collection": [collection]})["sets"], 1)
        self.assertEqual(self.library.detail(preset)["collections"][0]["name"], "Film")
        self.library.edit_collection(collection, {"add": [preset], "remove": ["set:" + key]})
        view = self.library.browse({"collection": [collection]})
        self.assertEqual((view["sets"], view["items"][0]["id"]), (0, preset))

    def test_flat_packs_use_lightroom_groups_and_older_packs_are_upgraded(self):
        def preset(group):
            look = "<crs:Look><crs:Group><rdf:li>Profiles</rdf:li></crs:Group></crs:Look>"
            return look + (f'<crs:Group><rdf:Alt><rdf:li xml:lang="x-default">{group}</rdf:li></rdf:Alt></crs:Group>' if group else "")
        key, _ = self.add_zip("Flat.zip", {"Look 10.xmp": preset("Color"), "Look 2.xmp": preset("Color"),
                                           "a.xmp": preset("Black &amp; White"), "b.xmp": preset("")})
        self.add_zip("Folders.zip", {"One/a.xmp": preset("Color"), "Two/b.xmp": preset("Mono")})
        manifest = self.library.directory(key) / "metadata.json"
        pack = json.loads(manifest.read_text())
        for item in pack["members"]:
            del item["presetGroup"]
        manifest.write_text(json.dumps(pack))
        library = Library(self.library.archive, self.library.inbox)
        library.prepare()
        flat, folders = [item["set"] for item in library.browse({"group": ["Presets"]})["items"]]
        self.assertEqual([chapter["path"] for chapter in flat["chapters"]], ["Black & White", "Color"])
        self.assertEqual([chapter["path"] for chapter in folders["chapters"]], ["One", "Two"])
        view = library.browse({"source": [key], "folder": ["Color"]})
        self.assertEqual([item["name"] for item in view["items"]], ["Look 2.xmp", "Look 10.xmp"])

    def test_lightroom_templates_are_presets_only_when_they_hold_a_look(self):
        key, _ = self.add_zip("Old.zip", {"Looks/Warm.lrtemplate": 's = {\r\ttype = "Develop",\r}', "Export/Web.lrtemplate": 's = { type = "Export" }',
                                          "Local/Sky.lrtemplate": 's = { type = "LocalizedAdjustmentPreset" }'})
        items = {item["name"]: item["develop"] for item in self.library.browse({"source": [key]})["items"]}
        self.assertEqual(items, {"Warm.lrtemplate": True, "Web.lrtemplate": False, "Sky.lrtemplate": False})
        view = self.library.browse({"group": ["Presets"]})
        self.assertEqual((view["found"], view["groups"]), (2, {"Presets": 2, "Other": 1}))
        self.assertEqual([cover["name"] for cover in view["items"][0]["set"]["covers"]], ["Warm.lrtemplate"])

    def test_a_folder_holding_most_of_a_pack_is_opened_up(self):
        self.assertEqual(chapters(["Presets/Film"] * 5 + ["Presets/Mono"] * 4 + ["Extra/Old"]),
                         [{"path": "Extra", "count": 1}, {"path": "Presets/Film", "count": 5}, {"path": "Presets/Mono", "count": 4}])
        self.assertEqual(chapters(["Film"] * 9 + ["Mono", ""]), [{"path": "Film", "count": 9}, {"path": "Mono", "count": 1}])
