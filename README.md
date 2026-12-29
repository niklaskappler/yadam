# Yadam

Yadam is a local web library for creative assets. It uses a Next.js App Router frontend and a Python archive service. Node.js 20.9+ and Python 3.10+ are required.

## Run locally

```sh
npm install
npm run dev
```

For a production build, run `npm run build` and then `npm start`. Both launch commands start the local archive service automatically.

Open [Yadam](http://127.0.0.1:8765). Drop files or folders into `input/` and click **Import inbox**, or use **Add assets** to select or drop them in the browser. Folder imports include subfolders. Yadam leaves the input files in place after archiving them.

## Use a NAS for the archive

Mount the NAS on your Mac first. Pass a dedicated archive folder and, optionally, a separate input folder. Keep these two directories separate.

```sh
YADAM_ARCHIVE="/Volumes/MyNAS/Yadam Library" \
YADAM_INPUT="/Volumes/MyNAS/Yadam Inbox" npm run dev
```

The default archive is `library/` in this project. Back up the entire archive, including its `metadata.json` files. Run one Yadam instance per archive. If you have already imported assets locally, stop Yadam, copy the entire archive to the NAS, and restart using the new archive path.

New imports preserve relative paths under `Files/` in your archive. For example, `Fonts/Example.zip` and `Fonts/Example/Example.otf` land together under `Files/Fonts/`. Importing both the ZIP and the unpacked folder keeps both on disk. Yadam indexes ZIP contents without unpacking them onto the NAS. Matching content stays one catalog entry, and new versions with the same filename receive a suffix so the existing file is preserved.

Source information and tags are stored in the archive's hidden `.yadam/` directory. Older Yadam imports remain available in their existing locations. Reimport the source folder to add those files to the new `Files/` hierarchy. License and usage documents inside a ZIP are accessible from the asset detail view.

## Browse and preview

- Search file and pack names, import paths, source URLs, notes, tags, and asset types.
- Browse one card per font family and use the style selector to preview or download a specific file. Search also matches individual styles. Family grouping uses embedded names where available, including older imports, with a filename fallback. Automatic collections use names and available TrueType/OpenType classification metadata.
- Type directly on a font preview to edit that family's text. The name below the preview opens its dedicated page, where you can adjust size, line height, and tracking. The shared sample field applies text to all families.
- Each family starts with an Unsplash photo. A single button cycles White, Black, and Photo. The offline deck includes 14 attributed photos and uses every photo before repeating for that family. The credit sits inside the preview. You can also choose your own image on the family page, which stays in the current tab.
- Other files appear in a list with their folder or pack, format, and size. Select a folder in the sidebar to browse it and its subfolders.
- Preview browser-supported images and fonts. Open PDF previews in a separate tab and play supported video and audio in the detail view. Source files can link to matching image or PDF exports inside the same ZIP.
- Browse and download Adobe, Sketch, Figma, Lightroom, and other files. Adobe and other proprietary formats have file cards when there is no companion preview. Encrypted ZIP members require opening the original pack. RAR and 7z files are cataloged as whole archives.
- Add a source URL and purchase or usage notes to the archived pack. Tags assigned to the original apply to its members. Tags assigned to an individual member apply to that member.

The server listens on the Mac's loopback interface. Set `YADAM_PORT` to change the default port (8765). The NAS stores the archive, and the Mac runs the web app. Exact Adobe preset rendering, desktop font activation, and AI search are outside this release.

## XMP presets

Browse **Presets** to compare XMP presets on a shared reference photo. Each row has its own divider, and changing the photo updates the list. Open an XMP to inspect or edit it on a separate reference photo. Drag the divider or focus it and use the arrow keys. **Change photo** selects another image. The library automatically groups presets by their uploaded ZIP or source folder.

The inspector reads the original Camera Raw settings. Edit supported values and tone-curve points, then use **Export edited XMP** to save a separate file. The reference preview is an approximate sRGB rendering. Adobe camera profiles, masks, and unsupported adjustments are kept in the exported XMP and need Adobe's rendering engine for an accurate result.

## Live Unsplash photos

Set `UNSPLASH_ACCESS_KEY` in the environment or in `.env.local` and restart Yadam to draw from the live Unsplash catalog. The key stays on the server. If the key is absent or the service is unavailable, the bundled deck is used.

See the [Unsplash API documentation](https://unsplash.com/documentation) for access keys.

## Test

```sh
npm test
```
