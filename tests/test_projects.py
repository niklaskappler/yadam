import json

from server.library import Library
from support import LibraryCase

PAGE = {"index.html": "<h1>Home</h1>", "about.html": "<h1>About</h1>", "css/style.css": "h1 {}", "js/app.js": "1", "img/hero.svg": "<svg/>"}


def site(folder, **more):
    return {folder + path: content + folder for path, content in {**PAGE, **more}.items()}


class ProjectsTest(LibraryCase):
    def entries(self, **query):
        return self.library.browse({name: [value] for name, value in query.items()})

    def test_a_template_is_one_entry(self):
        packed, _ = self.add_zip("Agency.zip", {**site("agency-v2/html/"), "agency-v2/html/preview.svg": "<svg>1</svg>", "agency-v2/html/fonts/icons.ttf": "font",
                                                "agency-v2/documentation/index.html": "<p>Help</p>", "agency-v2/documentation/help.css": "p {}", "agency-v2/logo.psd": "logo"})
        found = self.entries()
        [entry] = [item for item in found["items"] if item["group"] == "Templates"]
        self.assertEqual((entry["name"], entry["project"]["files"], entry["project"]["pages"]), ("agency-v2", 9, 3))
        self.assertEqual(self.library.get(entry["project"]["cover"])[2]["name"], "preview.svg")
        # Fonts and design files are also useful on their own.
        self.assertEqual(found["groups"], {"Templates": 1, "Fonts": 1, "Design": 1})
        self.assertEqual(self.library.overview()["groups"], found["groups"])
        self.assertEqual(self.entries(group="Images")["matches"], 0)
        self.assertEqual(self.entries(q="hero")["items"][0]["id"], entry["id"])
        inside = self.entries(project=entry["project"]["id"])
        self.assertEqual((inside["matches"], inside["project"]["name"]), (9, "agency-v2"))
        self.assertEqual({item["name"] for item in self.entries(project=entry["project"]["id"], group="Vectors")["items"]}, {"hero.svg", "preview.svg"})
        self.assertEqual(inside["project"]["source"]["id"], packed)

    def test_every_template_of_a_pack_counts(self):
        self.add_zip("Bundle.zip", {**site("Bundle/One/"), **site("Bundle/Two/html/"), **site("Bundle/Two/html/blog/")})
        self.assertEqual([item["name"] for item in self.entries()["items"]], ["One", "Two"])

    def test_loose_folders_and_node_projects(self):
        for path, content in {**site("Html/Shop/"), "Html/App/package.json": "{}", "Html/App/src/main.ts": "1", "Html/App/node_modules/x/package.json": "{ }"}.items():
            self.add(content.encode(), path)
        self.assertEqual([(item["name"], item["project"]["files"]) for item in self.entries()["items"]], [("App", 3), ("Shop", 5)])

    def test_pages_that_show_fonts_icons_or_nothing_are_no_templates(self):
        self.add_zip("Webfont.zip", {"index.html": "a", "style.css": "b", "A.woff": "1", "B.woff": "2", "C.woff": "3"})
        self.add_zip("Icons.zip", {"index.html": "c", "style.css": "d", **{f"svg/{number}.svg": str(number) for number in range(60)}})
        self.add_zip("Page.zip", {"index.html": "only a page"})
        self.assertFalse([item for item in self.entries()["items"] if item.get("project")])
        self.assertEqual(self.entries(group="Vectors")["matches"], 60)

    def test_a_template_stays_together_on_disk(self):
        packed, data = self.add_zip("Agency.zip", {**site("agency/"), "agency/fonts/icons.ttf": "font"})
        self.assertTrue((self.library.archive / "Templates/raw/Agency.zip").read_bytes() == data)
        folder = self.library.archive / "Templates/unpacked/Agency"
        self.assertEqual(sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()), sorted([*PAGE, "fonts/icons.ttf"]))

    def test_templates_from_earlier_versions_are_unpacked_at_start(self):
        packed, _ = self.add_zip("Agency.zip", site("agency/"))
        path = self.library.directory(packed) / "metadata.json"
        pack = json.loads(path.read_text())
        old = self.library.archive / "Vectors/unpacked/Agency/hero.svg"
        old.parent.mkdir(parents=True, exist_ok=True)
        hero = next(item for item in pack["members"] if item["name"] == "hero.svg")["id"]
        (self.library.archive / pack["extracted"][hero]).rename(old)
        pack["extracted"] = {hero: "Vectors/unpacked/Agency/hero.svg"}
        path.write_text(json.dumps(pack))
        library = Library(self.library.archive, self.library.inbox)
        library.prepare()
        self.assertFalse(old.exists())
        self.assertEqual(library.packs[packed]["extracted"][hero], "Templates/unpacked/Agency/img/hero.svg")
        self.assertEqual(len(library.packs[packed]["extracted"]), len(PAGE))

    def test_templates_can_be_collected_and_put_in_the_trash(self):
        packed, _ = self.add_zip("Bundle.zip", {**site("One/"), **site("Two/")})
        one, two = self.entries()["items"]
        collection = self.library.add_collection({"name": "Client", "add": [one["id"]]})
        self.assertEqual([item["id"] for item in self.entries(collection=collection)["items"]], [one["id"]])
        hero = next(item for item in self.entries(project=two["project"]["id"], group="Vectors")["items"])["id"]
        self.library.edit_collection(collection, {"add": [hero]})
        self.assertEqual({item["id"] for item in self.entries(collection=collection)["items"]}, {one["id"], hero})
        self.library.trash.move({"items": [one["id"]]})
        self.assertEqual([item["id"] for item in self.entries()["items"]], [two["id"]])

    def test_after_effects_files_show_a_preview_that_lies_next_to_them(self):
        packed, _ = self.add_zip("Intro.zip", {"Intro/Project/intro.aep": "a", "Intro/Preview.mp4": "video", "Intro/Other/title.prproj": "b", "Intro/Other/title.jpg": "jpg"})
        by_name = {item["name"]: item["id"] for item in self.library.packs[packed]["members"]}
        self.assertEqual(self.library.detail(by_name["intro.aep"])["companion"], {"id": by_name["Preview.mp4"], "preview": "video"})
        self.assertEqual(self.library.detail(by_name["title.prproj"])["companion"], {"id": by_name["title.jpg"], "preview": "image"})
        self.assertIsNone(self.library.detail(by_name["title.jpg"])["companion"])
