# Use Yadam

## Add assets

Drop archives, files or folders anywhere on the page, or click **Add**. You can also place them in the input folder and import it from the same dialog. Yadam leaves the input files in place.

Loose files are checked for duplicates by content, also against the files inside your archives. A duplicate is not stored again, and the import shows where the existing one is. A license or readme only counts as a duplicate when its folder is an unpacked copy of the archive. Archives are always added whole.

If you add an archive after its unpacked folder, **Duplicates** on the home page shows which loose files it contains. **Keep only the archive** removes those copies from the library after checking the archived content again. Tags, notes, rights and collections move to the archived files. Files that exist only in the folder stay.

## How the library is organized

Three layers sit on top of each other:

1. **Sources** record where assets came from. Each archive is one source, and so is each imported folder. A ZIP downloaded from GitHub is named after its repository, for example `hstockeb/film-simulations-and-presets`, when its files link to that repository. Other archives use their filename. Rename a source at any time.
2. **Folders** come from the structure inside the source. Wrapper folders are left out, so presets read as `Leica/Color`. Fonts are grouped by family. Presets are grouped by pack: all presets of one archive or imported folder appear as one entry, with its folders as chapters. If a pack has no folders, Yadam uses the Lightroom groups stored in its presets.
3. **Collections** are your own groups. They can mix fonts, presets and any other asset from any source. Removing something from a collection never removes it from the library.

On disk, the archive looks like this:

```text
Fonts/
  raw/Inter.zip                            originals, read-only
  unpacked/Inter/…                         extracted copies, ready to use
Presets/
  raw/film-simulations-and-presets-main.zip
  unpacked/hstockeb/film-simulations-and-presets/Leica/Color/…
.yadam/                                    rights, tags, collections and readable copies of RAR and 7z files
```

Yadam always previews and downloads from the original. The extracted copies are for other apps, such as Lightroom. Renaming a source rebuilds its folders, so keep your own edits outside the `unpacked` folders. Documents stay in the archive. Archives from earlier versions are extracted on the first start.

Each type has its own folder. An archive is stored under the type it mostly contains, and its contents are unpacked by type. Earlier versions used the folders `Files` and `Assets`. They keep working, and **Sort into new folders** on the home page moves everything over.

## Delete

**Move to trash** is in the selection bar, in a file's preview and, for everything in it, on the page of a source. You can undo it right away, or later under **Trash** on the home page.

- Loose files and whole archives stay on disk until you delete them in the trash. Yadam never empties the trash by itself.
- A file inside an archive is only hidden, because originals never change. To free its space, move the whole archive to the trash.
- A document that is linked as proof of rights stays until you unlink it.
- Adding a file again takes it out of the trash.

## Damage

While it runs, Yadam reads every original once a month and compares it with the file you added. **Originals** on the home page shows the result, and **Check now** starts a check. If a file is missing or damaged, restore it from your [backup](backup.md) or add it again.

## Rights

Open **Review rights** on a source to record its usage, license, rights holder, expiry date, license link and where you used it. Attach receipts or license files as proof. Yadam points out known licenses it finds in the bundled documents, but a source stays **Not reviewed** until you decide. Filter any type by its rights status.

The home page lists licenses that ended or end within 30 days. A collection tells you if it contains files that are not free for commercial use.

## Files and folders

**Files** shows the library as it is on disk. Switch between a list, a tree that opens in place, and previews. **All files** lists everything below the open folder at once. Search looks inside the open folder, and the column titles sort.

Click to select, and double-click to open. Hold Shift or Command (Ctrl on Windows) to select more. Drag files and folders onto another folder to move them, with Alt to copy them. On a touchscreen, a tap opens, and **Select** starts a selection.

| Key | Action |
|---|---|
| Arrows, with Shift | Go through the files, select a range |
| Enter, Command ↑ | Open, go to the folder above. The entry `..` does the same. |
| Command C, X, V | Copy, cut and paste |
| F2 | Rename |
| Delete | Move to trash |
| Command A, Escape | Select all, clear the selection |

A few rules keep the library in order:

- The folders for each type, and `raw` and `unpacked` inside them, always stay. `raw` and `unpacked` are marked with a lock.
- In `raw`, you can create folders, and move, copy, rename and delete whatever you like. Files stay with their type, so a font cannot go into `Images`. Documents can go anywhere.
- Import website templates as ZIP. They are then unpacked in one piece, in `Templates/unpacked`. The files of a loose folder are sorted by type instead, so its pages do not find their images any more.
- `unpacked` belongs to your archives. You can move files there to the trash, but not rename or rearrange them. Use collections to group them.
- Nothing is overwritten. If a name is taken, the new file gets a number.
- Deleted files go to the trash. If the same file is also in another folder, only the copy is deleted, after Yadam has checked the other one.
- Moving a file does not change its source, rights, tags or collections.
- Files that you put into the folders without Yadam are not shown, and never deleted.

## Browse and preview

- Every view has its own address, so back, forward and bookmarks work. Press `/` to search.
- **Five areas** lead to everything: Fonts, Looks (presets, LUTs), Graphics (vectors, 3D, brushes, patterns and more), Templates (design files by app, websites, After Effects, Premiere) and Media (images, video, audio). The home page lists the kinds you have below each area, and each area lets you switch between them at the top. Folders on disk are still named after the types.
- **Pictures, clips and sounds from other packs**, such as a sample photo in a font ZIP or the textures of a 3D model, are hidden under Media and Graphics. **Show them** at the side brings them back. Your own files, and packs that are about pictures or sounds, always show. So does everything you mark with ☆ or put in a collection. Search, collections, **Files** and the page of a source show all of it.
- **Names of downloads** such as `235_Icons_telegram_@shop` are shown without underscores, shop numbers and channel names. The name itself stays, and you can change it with **Review rights** or **Edit** on the page of the source.
- **Files** is a file browser for the library folder. See [Files and folders](#files-and-folders).
- **Fonts:** type directly on a specimen, or type once to preview all fonts. Switch between large specimens and a list. A family page shows every style and its characters.
- **Presets:** a pack's cover shows up to six of its presets as strips of one photo. Search finds single presets inside packs, and a whole pack can be added to a collection. Inside a pack, each XMP is rendered on one shared photo. Hover to compare it with the original, or use your own photo. Open a preset to adjust it and export an edited copy. Older `.lrtemplate` presets work the same way and can be converted to XMP. Controls from before Lightroom 4 are translated approximately, and local adjustments are not converted. The rendering is an approximation in sRGB. Camera profiles, masks and unsupported settings stay in the XMP.
- **Design files** show the preview their app saved inside. This works for Figma (`.fig`, `.jam`, `.deck`), Adobe XD, Sketch, InDesign and Illustrator. It also works for Photoshop, PowerPoint, Keynote and Procreate. Photoshop files need **Maximize Compatibility**, or only show their small thumbnail. Files without a saved preview are listed by name. Filter by app at the side.
- **InDesign** files show each page that InDesign saved a preview of. That is often only the first two. For more, open **Preferences > File Handling** in InDesign, turn on **Always Save Preview Images with Documents**, choose all pages and save the file again.
- **Illustrator** files usually contain a PDF. **Open as PDF** shows all artboards.
- **Figma** saves only a small one, about 400 pixels in size. For a closer look, export the design as PDF or PNG and add that too.
- **3D models** open in a viewer: drag to turn, scroll to zoom. This works for glTF, OBJ, FBX, STL, PLY, 3MF, Collada, USDZ and 3DS, with their textures if they were imported together. GLB files with Draco compression cannot be shown. Blender files show the picture that older versions of Blender saved inside. Cinema 4D, 3ds Max and Maya files are listed by name. Pictures of the models are made while Yadam is open in a browser. A ZIP with several models is one entry. Open it to see the models, and find their textures under **Type**.
- **LUTs** (`.cube`, `.3dl`) are shown on the same photo as presets. On the page of a LUT, choose **Video** to see it on a playing video from your library, or on one from your computer, which is not uploaded. A LUT for log footage looks too strong on a normal photo or video. `.look` files are listed by name.
- **Add-ons** are things for other apps. Brushes (`.abr`), patterns, gradients and swatches (`.ase`, `.aco`) show an overview and then each one, up to 60. Actions, shapes and styles are listed by name.
- **Templates:** a website template is one entry, with all of its pages, styles and images. Yadam recognizes it by its `index.html` or `package.json`. Open it to see its files. Fonts, videos and design files inside also appear under their own type. A picture named `preview` or `screenshot` becomes the cover. Yadam does not run the pages, because they can contain foreign scripts.
- **After Effects and Premiere** files show a picture or video with the same name, or one named `preview` in the same folder or above.
- **Images, vectors and video** appear as a visual grid. Text and license files open in place.
- **Photo details:** Yadam reads size, camera, lens, settings, date and keywords from JPEG, PNG, WebP, TIFF and most raw files. Filter images by camera and year, search by camera or lens, and find keywords under **Tag**. The location is not read.
- **Audio** plays in the list, on the page of a sound and in Files. It goes on while you look at other pages: a small player appears at the bottom when the sound is not on the screen. Click the waveform to jump, and press the space bar to pause. After a song, the next one in the list follows. Browsers cannot play AIFF and WMA files.
- **Details of sounds:** Yadam reads title, artist, album, cover, tempo and key from the file or its name. While it is open in a browser on a computer, it also measures length, loudness, tempo and key. Measured values are marked with ≈ and are estimates. Correct them with **Edit details**.
- **Genre, mood, instrument and theme** are suggested from names, folders and notes in the file, and work as filters. Yadam does not listen for them. Change them with **Edit details**, or for many sounds at once: select them and choose **Categorize**.
- **Colors and similar pictures:** filter images, vectors and design files by **Color**. In a preview, **Show similar pictures** finds others with similar colors in similar places. It compares how pictures look, not what they show.
- **Small previews** are made in the background after an import, so large photos load quickly. Until then you see the original.
- **Favorites:** mark an asset with ☆, or several with **Favorite** in the selection bar. They are a collection on the home page.
- **Saved searches:** choose filters, for example favorites that are fonts for commercial use, then **Save this search**. It is always up to date.
- **Versions:** files such as `logo_v1` and `logo_v2` in the same folder appear once, with the newest in front. Open it to see the others. Select files with different names and choose **Keep as versions** to group them, or **These are not versions** to separate them. **Files** always shows every file.
- **Zoom:** open an image or design preview and click it to see it at actual size. Drag to move around, and click again to fit it. You can also pinch, scroll while holding Command or Ctrl, or press `+`, `-` and `0`.
- Select assets with **+**, then add them to a collection, tag them, set their rights or move them to the trash. Rights belong to a source, so setting them changes every file of that source.
- RAR and 7z archives work like ZIPs. Reading them needs `bsdtar`, which is part of macOS. Archives inside other archives, encrypted files and other proprietary formats are listed without a preview.
