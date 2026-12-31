# How Yadam works

Yadam is two processes that start together:

```text
Browser ──► Next.js app (port 8765) ──► Python archive service (random local port) ──► library folder
            pages, previews, access      imports, search, records, extraction            plain files
```

- The **app** in `app/` shows the interface and draws preset previews in the browser. Its API route checks who may use Yadam and passes requests on.
- The **archive service** in `server/` is the only part that touches the library. It listens on `127.0.0.1` only and uses nothing but the Python standard library.
- `scripts/run-local.mjs` starts the service, waits for its port, and then starts the app.

## The library on disk

There is no database. All state is in the library folder, and is read into memory at start.

```text
<Type>/raw/…                    originals as they were imported, read-only
<Type>/unpacked/<Source>/…      copies of archive contents for other apps
Fonts/unpacked/<Family>/…       fonts are grouped by family instead
.yadam/
  collections.json              your collections
  <xx>/<sha256>/metadata.json   one record for each imported file
  <xx>/<sha256>/contents.zip    a readable copy, only for RAR and 7z
  pictures.json                 colors and layout of pictures, can be made again
  sounds.json                   measurements of sounds, can be made again
  models.json                   facts about 3D models, can be made again
  <xx>/<sha256>/small/          small previews, can be made again
  <xx>/<sha256>/covers/         pictures from inside design files and sounds, created when first shown
```

The `raw/` folders and `.yadam/` are the source of truth. The `unpacked/` folders are created from them.

An archive is filed under the type it mostly contains. Fonts and presets count more, because packs often bring many sample images. Its contents can still be unpacked under several types. A loose document stays with the files it was added with.

Earlier versions stored originals in `Files/` and copies in `Assets/<Type>/`. Both still work, because every record names the exact path. `POST /api/layout` moves them.

### Terms

| Term | Meaning |
|---|---|
| Pack | One imported file and its record. The key is the SHA-256 of the file. |
| Member | A file inside an archive. Its ID is `<sha256>~<index>`, the position in the archive. |
| Source | Where assets came from: an archive, or `folder:<name>` for loose files from one folder. |
| Pack of presets | All presets of one source, shown as one entry. Collections refer to it as `set:<source>`. |
| Pack of models | All 3D models of one archive, shown as one entry. Collections refer to it as `source:<source>`. |
| Template | A website template: the topmost folder with a start page, and everything below it. Collections refer to it as `project:<ID of the start page>`. |
| Family | Fonts with the same family name from any source. Collections refer to it as `family:<key>`. |

### A record

`metadata.json` holds these fields:

| Field | Content |
|---|---|
| `root` | The imported file: ID, name, type, size and preview |
| `members` | The files inside, for archives |
| `origins`, `placements` | Import paths, and where each is stored in a `raw/` folder. A copy made on the Files page is one more placement. |
| `extracted` | Member ID to its copy in an `unpacked/` folder |
| `name`, `source`, `notes`, `tags`, `rights`, `usedIn`, `documents` | What people can edit about a source |
| `edits` | Tags of single members |
| `sounds` | What people set for single sounds: categories, tempo and key |
| `detected` | A license found in bundled documents. It is a suggestion, never a decision. |

Records from earlier versions stay readable. `Library.prepare()` adds missing fields at start.

## What happens on import

`Library.add()` in `server/library.py`:

1. Copies the upload to a temporary folder inside the library and computes its checksums.
2. Stops if a loose file is already known, also as part of an archive (`server/duplicates.py`).
3. Reads the contents. RAR and 7z are first converted to a ZIP copy (`server/archives.py`).
4. Names the source, finds a license and tidies the folders (`server/sources.py`), and reads fonts and presets (`server/fonts.py`, `server/presets.py`).
5. Moves the original to `<Type>/raw/` and writes the record.
6. Extracts copies to `<Type>/unpacked/`.

Files are written under a temporary name and then renamed, so an interruption leaves no half-written file.

## The server modules

| Module | Job |
|---|---|
| `__main__.py` | Command line and start |
| `api.py` | HTTP routes, errors, downloads and range requests |
| `library.py` | The library: import, extract, search, edit, collections |
| `pictures.py` | Small previews, colors and similar pictures. The worker fills it. |
| `background.py` | Hands out work that others do for the service, and keeps the results |
| `audio.py` | Title, artist, tempo, key and cover noted inside sound files |
| `sounds.py` | Categories, tempo and key of sounds, and what they can be found by. An open window of the app measures them. |
| `photos.py` | Size, camera, date and keywords inside images |
| `searches.py` | Saved searches |
| `reminders.py` | Licenses that end soon, and restricted files in collections |
| `layout.py` | Which folder a file belongs in, and moving files out of the old folders |
| `versions.py` | Versions of the same file, found by name or chosen by people |
| `integrity.py` | Checks once a month that the originals are undamaged |
| `selection.py` | Changes to many assets at once: tags and rights |
| `trash.py` | Moves to the trash, restores, and deletes for good on request |
| `duplicates.py` | Finds loose copies of archived files and removes them on request |
| `archives.py` | Checksums, and RAR and 7z through `bsdtar` |
| `fonts.py` | Font names, tags and families |
| `presets.py` | Preset packs, chapters and covers |
| `folders.py` | The library as it is on disk, and what people may do in each folder |
| `operations.py` | New folders, move, copy, rename and delete on the Files page |
| `designs.py` | The pictures inside design files |
| `photoshop.py` | Reads Photoshop documents, brushes, patterns, gradients and swatches |
| `raster.py` | Writes PNG files and draws overviews |
| `models.py` | 3D models: their parts and textures, facts and pictures. An open window of the app draws them. |
| `extras.py` | Tells what only came along with fonts, presets and the like |
| `projects.py` | Finds website templates |
| `sources.py` | Source names, licenses and safe folder names |
| `formats.py` | Known file types and how a file is described |
| `fields.py` | Checks for values from the browser |
| `files.py` | Safe writing |

## The app

The app is written in TypeScript. Pages follow the Next.js App Router: `app/page.tsx` is the home page, `app/browse/` lists assets by type, `app/files/` shows them in their folders, `app/fonts/[family]/` shows a font family, `app/presets/[asset]/` edits a preset, `app/duplicates/` cleans up copies, and `app/trash/` restores or deletes.

| File | Job |
|---|---|
| `browser.tsx` | The browse view. All filters are in the address. |
| `file-browser.tsx`, `file-picture.tsx`, `file-dialogs.tsx`, `folder-tree.tsx` | The Files page: views, selection, keys, and drag and drop |
| `player.tsx` | The one player for all pages, and the small player at the bottom |
| `sound-page.tsx`, `sound-line.tsx`, `sound-dialog.tsx`, `waveform.tsx` | Sounds: their page, their line in a list, editing, and the waveform |
| `model-viewer.tsx`, `model-scene.ts`, `model-parts.ts`, `model-drawing.tsx` | 3D models: the viewer, loading with three.js, finding textures, and drawing pictures in the background |
| `background-work.ts` | Work that an open window does for the service |
| `project-card.tsx` | A website template in a list |
| `sound-measuring.tsx`, `sound-worker.ts`, `sound-analysis.ts` | Measuring new sounds in the background |
| `areas.ts` | The five areas of the menu and the kinds in them |
| `paged.ts` | Lists that load page by page |
| `zoom-image.tsx`, `zoom.ts` | Zooming into pictures and previews |
| `bulk-edit.tsx`, `trash-list.tsx` | Dialogs for a selection, and the trash |
| `workspace-state.tsx` | Shared state, such as the selection and the preview photo |
| `types.ts` | What the archive service answers. A test compares it with real responses. |
| `api.ts` | Requests to the API, and labels |
| `access.ts`, `../proxy.ts` | Password, allowed host names and protection from other websites |
| `xmp-settings.ts`, `lrtemplate.ts` | Read presets. Older templates are converted to XMP. |
| `lut.ts`, `lut-page.tsx`, `lut-video.tsx` | Reads LUTs and applies them to a photo or a playing video |
| `preset-render.ts` | Applies settings to a photo. It is an approximation in sRGB. |

## Picture worker

`scripts/pictures.ts` is a separate process, started by `scripts/run-local.mjs`. It asks the service which pictures are new (`GET /pictures`), describes each with `sharp` in `scripts/look.ts`, and sends back the main colors, the picture reduced to 8 × 8 fields, and a small WebP (`PUT /pictures/<id>`). What someone is looking at comes first. The app does not pass these two paths on.

If the worker stops, everything else goes on and it is started again. A picture that stops it twice is skipped. Similar pictures are those with a small distance between their 8 × 8 fields, so it finds similar colors in similar places, not the same subject.

## Measuring sounds

The service cannot decode sounds without another program, but every browser can. While the app is open on a computer, `sound-measuring.tsx` asks for one new sound at a time (`GET /api/sounds`), decodes it at 22,050 Hz, and measures it in a web worker. Length, loudness, tempo, key and the waveform go back to the service (`PUT /api/sounds/<id>`). A window has three minutes for a sound before another window gets it. Phones do not measure, and files over 40 MB, or 200 MB for WAV and FLAC, are left out.

- **Loudness** follows ITU-R BS.1770.
- **Tempo** looks for a regular distance between the starts of notes. A short loop is expected to hold whole bars.
- **Key** compares how often each note sounds with the profiles of Krumhansl and Kessler.

Both can be wrong. With 169 loops of a few seconds and known values, the tempo was right for two of three, and half or double for one of ten. The key was right for four of ten, and a fifth away for two of ten. So values from people, from the file and from its name come first, and the interface marks measured ones with ≈. Use such a comparison when you change the analysis.

Genre, mood, instrument and theme are not heard. `sounds.py` looks for known words in names, folders and notes inside the file.

## HTTP API

The API is made for the app and can change between versions. Paths are the same in the browser, except that files are under `/api/download`, `/api/preview` and `/api/thumbnail`.

| Request | Purpose |
|---|---|
| `GET /api/overview` | Types, sources, tags and collections with counts |
| `GET /api/assets?q=&area=&group=&source=&folder=&tag=&usage=&collection=&project=&app=&camera=&year=&color=&similar=&genre=&mood=&instrument=&theme=&tempo=&key=&length=&extras=&page=` | Search and browse |
| `GET`, `POST /api/assets/<id>` | Details of an asset, change its tags |
| `GET`, `POST /api/sources/<id>` | A source, change its name, rights and notes |
| `GET /api/fonts/<family>` | All styles of a family |
| `PUT /api/upload?path=<path>` | Import a file. `&keep` also stores a duplicate. |
| `GET /api/files?path=&deep=&only=folders&q=&group=&sort=&page=` | A folder of the library, or everything below it |
| `POST /api/files/folder`, `/move`, `/copy`, `/rename`, `/trash` | Organize files and folders by path |
| `POST /api/links` | Store a web link |
| `GET`, `POST /api/inbox` | Status of the folder import, start it |
| `POST /api/selection`, `/api/selection/change` | What a selection contains, and new tags and rights for it |
| `GET`, `POST`, `DELETE /api/trash` | What is in the trash, move a selection there, delete it for good |
| `POST /api/trash/restore` | Take entries out of the trash |
| `GET`, `POST /api/duplicates` | Loose copies of archived files, remove them for one source |
| `POST /api/collections`, `POST`, `DELETE /api/collections/<id>` | Create, change and delete collections |
| `POST /api/versions`, `/api/versions/separate` | Group files as versions, or separate them |
| `GET`, `POST /api/layout` | What is still in the folders of earlier versions, move it |
| `GET`, `POST /api/integrity` | Whether the originals are undamaged, check them now |
| `GET /api/sounds`, `PUT`, `POST /api/sounds/<id>` | The next sound to measure, store its measurements, change its details |
| `GET /api/models`, `GET`, `PUT /api/models/<id>` | The next 3D model to draw, its parts and textures, store its picture and facts |
| `POST /api/searches`, `DELETE /api/searches/<id>` | Save and remove searches |
| `GET /download/<id>`, `GET /preview/<id>` | File contents, with range requests |
| `GET /thumbnail/<id>` | A small WebP, or the original until there is one. For sounds, the cover. |
| `GET /api/health` | Whether the storage is available |
