"""Which file types Yadam knows, and how a single file is described."""

from pathlib import Path, PurePosixPath
import re

from .fonts import font_tags

FORMATS = {
    "Fonts": "ttf otf woff woff2 ttc otc dfont pfb pfa",
    "Images": "jpg jpeg png gif webp avif heic heif tiff tif bmp ico raw dng cr2 cr3 nef arw raf orf rw2 jxl",
    "Vectors": "svg eps",
    "Adobe": "aep aepx aet prproj mogrt fla swf xfl ancp captivate cptx chproj ppj sesx aup audx 3d pdfx",
    "Design": "fig jam deck xd sketch ai ait indd indt idml inx psd psb pptx ppt potx ppsx key procreate",
    "3D": "glb gltf obj fbx stl ply 3mf dae usdz 3ds blend c4d max ma mb usd usda usdc abc lwo skp step stp iges igs",
    "Add-ons": "abr pat grd asl csh aco ase atn brushset",
    "Presets": "xmp lrtemplate dcp lrt presets cube 3dl look",
    "Video": "mp4 mov m4v webm mkv avi mpg mpeg mts m2ts wmv flv",
    "Audio": "mp3 wav aif aiff m4a aac flac ogg opus wma",
    "Documents": "pdf txt md rtf doc docx pages csv",
    "Links": "webloc xdlink",
    "Templates": "html htm css js ts theme liquid",
    "Archives": "zip rar 7z tar gz bz2 xz",
}
APPS = {
    "After Effects": "aep aepx aet",
    "Animate": "fla swf xfl",
    "Audition": "sesx aup audx",
    "Captivate": "ancp captivate cptx",
    "Figma": "fig jam deck",
    "Illustrator": "ai ait",
    "InDesign": "indd indt idml inx",
    "Keynote": "key",
    "LUTs": "cube 3dl look",
    "Other projects": "chproj 3d pdfx",
    "Photoshop": "psd psb",
    "PowerPoint": "pptx ppt potx ppsx",
    "Premiere": "prproj mogrt ppj",
    "Presets": "xmp lrtemplate dcp lrt presets",
    "Procreate": "procreate",
    "Sketch": "sketch",
    "XD": "xd",
}
# Things that other apps load, sorted by what they are.
ADD_ONS = {
    "Actions": "atn",
    "Brushes": "abr brushset",
    "Gradients": "grd",
    "Patterns": "pat",
    "Shapes": "csh",
    "Styles": "asl",
    "Swatches": "aco ase",
}
APP_OF = {ext: app for app, extensions in {**APPS, **ADD_ONS}.items() for ext in extensions.split()}
MAIN_GROUPS = ("Fonts", "Presets", "Images", "Vectors", "Design", "3D", "Video", "Audio", "Add-ons", "Templates")
# How people find the types in the app. app/areas.ts knows the same areas. Folders on disk are only named after types.
AREAS = {
    "Fonts": ("Fonts",),
    "Looks": ("Presets",),
    "Graphics": ("Vectors", "3D", "Add-ons"),
    "Templates": ("Design", "Templates", "Adobe"),
    "Media": ("Images", "Video", "Audio"),
}
LISTED = {group for groups in AREAS.values() for group in groups}
GROUP_ORDER = {group: index for index, group in enumerate([*MAIN_GROUPS, *(group for group in FORMATS if group not in MAIN_GROUPS)])}
TYPES = {ext: group for group, extensions in FORMATS.items() for ext in extensions.split()}
PREVIEWS = {
    **dict.fromkeys("jpg jpeg png gif webp avif bmp ico svg".split(), "image"),
    **dict.fromkeys("mp4 mov m4v webm".split(), "video"),
    **dict.fromkeys("mp3 wav m4a aac flac ogg opus".split(), "audio"),
    **dict.fromkeys("otf ttf woff woff2".split(), "font"),
    **dict.fromkeys("glb gltf obj fbx stl ply 3mf dae usdz usd usda usdc 3ds".split(), "model"),
    "pdf": "pdf",
}
MIME = {"svg": "image/svg+xml", "woff": "font/woff", "woff2": "font/woff2",
        "ttf": "font/ttf", "otf": "font/otf", "m4a": "audio/mp4", "ico": "image/x-icon"}
ID = re.compile(r"[0-9a-f]{64}(?:~[0-9]+)?\Z")
RIGHTS = re.compile(r"\b(licen[cs]e|eula|copyright|readme|terms|receipt|invoice|ofl)\b", re.I)


def name_only(value):
    return PurePosixPath(value.replace("\\", "/")).name


def import_path(value):
    parts = value.replace("\\", "/").split("/")
    if any(not part or part in {".", ".."} or any(ord(char) < 32 for char in part) for part in parts):
        raise ValueError("Invalid import path.")
    return "/".join(parts)


def regroup(item):
    """Earlier versions did not know every type, or filed it elsewhere, such as XD files under Adobe."""
    if TYPES.get(item["ext"]) in {"Design", "Links", "3D", "Add-ons"}:
        item["group"] = TYPES[item["ext"]]
        if PREVIEWS.get(item["ext"]) == "model" and not item.get("locked"):
            item["preview"] = "model"


def asset(asset_id, path, size, pack, context=""):
    name = name_only(path)
    ext = Path(name).suffix.lower()[1:]
    group = TYPES.get(ext, "Other")
    return {"id": asset_id, "name": name, "path": path, "ext": ext, "group": group,
            "size": size, "pack": pack, "preview": PREVIEWS.get(ext, ""),
            "inferred": font_tags(f"{context} {Path(path).with_suffix('')}") if group == "Fonts" else [],
            "rights": bool(RIGHTS.search(re.sub(r"[_-]", " ", Path(name).stem)))}
