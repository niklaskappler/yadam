from base64 import b64encode

from server.library import Library
from support import LibraryCase

PICTURE = b"RIFF\0\0\0\0WEBP"


def drawn(**changes):
    return {"triangles": 12, "vertices": 24, "materials": 1, "animations": 0, "size": [1, 2.5, 0], "thumbnail": b64encode(PICTURE).decode(), **changes}


class ModelsTest(LibraryCase):
    def setUp(self):
        super().setUp()
        self.models = self.library.models

    def test_a_browser_draws_what_it_can_read(self):
        chair, _ = self.add(b"chair", "chair.glb")
        self.add(b"scene", "scene.max")
        self.assertEqual(self.models.next(), [chair])
        self.assertIsNone(self.library.detail(chair)["model"])
        with self.assertRaises(KeyError):
            self.models.picture(chair)
        self.models.store(chair, drawn())
        self.models.save()
        library = Library(self.library.archive, self.library.inbox)
        self.assertEqual(library.models.picture(chair), PICTURE)
        self.assertEqual(library.detail(chair)["model"], {"triangles": 12, "vertices": 24, "materials": 1, "animations": 0, "size": [1, 2.5, 0]})
        items = library.browse({"group": ["3D"]})["items"]
        self.assertEqual([(item["name"], item["preview"], item.get("drawn")) for item in items], [("chair.glb", "model", True), ("scene.max", "", None)])

    def test_only_valid_descriptions_are_kept(self):
        chair, _ = self.add(b"chair", "chair.glb")
        for wrong in ({"triangles": -1}, {"vertices": "3"}, {"materials": True}, {"size": [1, 2]}, {"size": [1, 2, float("inf")]}, {"thumbnail": None},
                      {"thumbnail": b64encode(b"<svg/>").decode()}):
            with self.assertRaises(ValueError):
                self.models.store(chair, drawn(**wrong))
        self.models.store(chair, {"failed": True})
        self.assertIsNone(self.library.detail(chair)["model"])
        self.assertEqual(self.models.next(), [])
        image, _ = self.add(b"i", "a.png")
        with self.assertRaises(ValueError):
            self.models.store(image, drawn())

    def test_a_model_knows_the_files_it_came_with(self):
        packed, _ = self.add_zip("Chair.zip", {"Chair/chair.obj": "o", "Chair/chair.mtl": "m", "Chair/textures/wood.png": "w", "Chair/readme.txt": "r"})
        source = self.models.describe(packed + "~0")
        self.assertEqual((source["ext"], source["path"]), ("obj", "Chair/chair.obj"))
        self.assertEqual({part["path"]: part["preview"] for part in source["parts"]}, {"Chair/chair.mtl": "", "Chair/textures/wood.png": "image"})
        loose, _ = self.add(b"l", "Lamp/lamp.fbx")
        metal, _ = self.add(b"t", "Lamp/maps/metal.jpg")
        self.add(b"x", "Other/metal.jpg2")
        self.assertEqual(self.models.describe(loose)["parts"], [{"path": "Lamp/maps/metal.jpg", "id": metal, "preview": "image"}])
        alone, _ = self.add(b"a", "alone.stl")
        self.assertEqual(self.models.describe(alone)["parts"], [])
        with self.assertRaises(KeyError):
            self.models.describe(metal)
