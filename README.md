# Yadam

Yadam is a local web library for creative assets. It uses a Next.js App Router frontend and a Python archive service. Node.js 20.9+ and Python 3.10+ are required.

## Run locally

```sh
npm install
npm run dev
```

For a production build, run `npm run build` and then `npm start`. Both launch commands start the local archive service automatically.

Open [Yadam](http://127.0.0.1:8765). Drop ZIPs, files or folders anywhere on the page, or click **Add**. You can also place them in `input/` and import that folder from the same dialog. Yadam leaves the input files in place after archiving them.

## Use a NAS for the archive

Mount the NAS on your Mac first. Pass a dedicated archive folder and, optionally, a separate input folder. Keep these two directories separate.

```sh
YADAM_ARCHIVE="/Volumes/MyNAS/Yadam Library" \
YADAM_INPUT="/Volumes/MyNAS/Yadam Inbox" npm run dev
```

The default archive is `library/` in this project. Back up the entire archive, including its `metadata.json` files. Run one Yadam instance per archive. If you have already imported assets locally, stop Yadam, copy the entire archive to the NAS, and restart using the new archive path.

## How the library is organized

Three layers sit on top of each other:

1. **Sources** record where assets came from. Each ZIP is one source, and so is each imported folder. A ZIP downloaded from GitHub is named after its repository, for example `hstockeb/film-simulations-and-presets`, when its files link to that repository. Other ZIPs use their filename. Rename a source at any time.
2. **Folders** come from the structure inside the source. Wrapper folders are left out, so presets read as `Leica/Color`. Fonts are grouped by family.
3. **Collections** are your own groups. They can mix fonts, presets and any other asset from any source. Removing something from a collection never removes it from the library.

On disk, the archive looks like this:

```text
Files/                                     originals, read-only
  film-simulations-and-presets-main.zip
Assets/                                    extracted copies, ready to use
  Presets/hstockeb/film-simulations-and-presets/Leica/Color/…
  Fonts/ABC Repro/…
.yadam/                                    rights, tags and collections
```

Yadam always previews and downloads from the original. The extracted copies are for other apps, such as Lightroom. Renaming a source rebuilds its folders, so keep your own edits outside `Assets/`. Documents stay in the ZIP. Archives from earlier versions are extracted on the first start.

## Rights

Open **Review rights** on a source to record its usage, license, rights holder, expiry date, license link and where you used it. Attach receipts or license files as proof. Yadam points out known licenses it finds in the bundled documents, but a source stays **Not reviewed** until you decide. Filter any type by its rights status.

## Browse and preview

- Every view has its own address, so back, forward and bookmarks work. Press `/` to search.
- **Fonts:** type directly on a specimen, or type once to preview all fonts. Switch between large specimens and a list. A family page shows every style and its characters.
- **Presets:** each XMP is rendered on one shared photo. Hover to compare it with the original, or use your own photo. Open a preset to adjust it and export an edited copy. The rendering is an approximation in sRGB. Camera profiles, masks and unsupported settings stay in the XMP.
- **Images, vectors and video** appear as a visual grid. Audio plays in the list. Text and license files open in place.
- Select assets with **+**, then add them to a collection.
- RAR and 7z files, encrypted ZIP members and proprietary formats are listed without a preview.

The server listens on this Mac only. Set `YADAM_PORT` to change the default port (8765). Font activation and placing presets in Lightroom are planned for a separate Mac app.

## Live Unsplash photos

Set `UNSPLASH_ACCESS_KEY` in the environment or in `.env.local` and restart Yadam to draw from the live Unsplash catalog. The key stays on the server. If the key is absent or the service is unavailable, the bundled deck is used.

See the [Unsplash API documentation](https://unsplash.com/documentation) for access keys.

## Test

```sh
npm test
```
