# Yadam

Yadam is a self-hosted library for creative assets: fonts, Lightroom presets, images, vectors, video and audio. It keeps every download as an untouched original, organizes what is inside, and remembers where it came from and how you may use it.

![Preset packs, each with a cover that shows several of its presets](docs/packs.jpg)

- **Originals stay original.** ZIP, RAR and 7z archives are stored read-only. Their contents are extracted into tidy folders for other apps.
- **Fonts by family, presets by pack.** Type on any font. See every `.xmp` and `.lrtemplate` preset on a photo before you use it.
- **Rights in one place.** Record licenses, receipts, expiry dates and where an asset was used.
- **Collections** group assets from any source.
- **Duplicates** are found by content, even inside archives.
- **Plain files.** There is no database. The library is a folder you can back up, move and read without Yadam.

![The presets of one pack, arranged by the folders of its archive](docs/pack.jpg)

## Install

### Docker

```sh
cp .env.example .env    # set a password
docker compose up -d --build
```

Open `http://<server>:8765`. To store the library on a NAS, or to use Dokploy, see [Run Yadam on a server](docs/deploy.md).

### On your computer

You need Node.js 20.9 or later and Python 3.10 or later. RAR and 7z also need `bsdtar`, which macOS includes. On Debian and Ubuntu, install `libarchive-tools`.

```sh
npm ci
npm run build
npm start
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). `npm start` is only reachable from this computer. `npm run dev` starts the development server, which other devices on your network can open too.

## Settings

Set these in the environment, or in `.env` for Docker Compose.

| Variable | Purpose | Default |
|---|---|---|
| `YADAM_PASSWORD` | Shared password. Any user name works. | none |
| `YADAM_HOSTS` | Domain names Yadam is opened under, separated by commas. IP addresses always work. | none |
| `YADAM_PORT` | Port | `8765` |
| `YADAM_ARCHIVE` | Library folder | `library/`, in Docker `/data/library` |
| `YADAM_INPUT` | Folder to import from | `input/`, in Docker `/data/input` |
| `YADAM_BIND` | Address to listen on | `127.0.0.1`, in Docker `0.0.0.0` |
| `UNSPLASH_ACCESS_KEY` | Live photos for previews from [Unsplash](https://unsplash.com/developers) | bundled photos |

Without a password, everyone who can reach Yadam can view, change and delete assets.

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
Files/                                     originals, read-only
  film-simulations-and-presets-main.zip
Assets/                                    extracted copies, ready to use
  Presets/hstockeb/film-simulations-and-presets/Leica/Color/…
  Fonts/Inter/…
.yadam/                                    rights, tags, collections and readable copies of RAR and 7z files
```

Yadam always previews and downloads from the original. The extracted copies are for other apps, such as Lightroom. Renaming a source rebuilds its folders, so keep your own edits outside `Assets/`. Documents stay in the archive. Archives from earlier versions are extracted on the first start.

## Rights

Open **Review rights** on a source to record its usage, license, rights holder, expiry date, license link and where you used it. Attach receipts or license files as proof. Yadam points out known licenses it finds in the bundled documents, but a source stays **Not reviewed** until you decide. Filter any type by its rights status.

## Browse and preview

- Every view has its own address, so back, forward and bookmarks work. Press `/` to search.
- **Fonts:** type directly on a specimen, or type once to preview all fonts. Switch between large specimens and a list. A family page shows every style and its characters.
- **Presets:** a pack's cover shows up to six of its presets as strips of one photo. Search finds single presets inside packs, and a whole pack can be added to a collection. Inside a pack, each XMP is rendered on one shared photo. Hover to compare it with the original, or use your own photo. Open a preset to adjust it and export an edited copy. Older `.lrtemplate` presets work the same way and can be converted to XMP. Controls from before Lightroom 4 are translated approximately, and local adjustments are not converted. The rendering is an approximation in sRGB. Camera profiles, masks and unsupported settings stay in the XMP.
- **Images, vectors and video** appear as a visual grid. Audio plays in the list. Text and license files open in place.
- Select assets with **+**, then add them to a collection.
- RAR and 7z archives work like ZIPs. Reading them needs `bsdtar`, which is part of macOS. Archives inside other archives, encrypted files and proprietary formats are listed without a preview.

## Development

A Next.js app shows the interface. It talks to a small Python service that owns the files and uses only the standard library. `scripts/run-local.mjs` starts both.

```sh
npm ci
npm run dev
npm test
```

See [CONTRIBUTING.md](CONTRIBUTING.md) to take part, and [SECURITY.md](SECURITY.md) to report a vulnerability.

## Planned

- A Mac app that activates fonts and places presets in Lightroom
- Waveforms for audio and scrubbing for video
- Reading archives inside other archives

## License

[MIT](LICENSE). The bundled photos and the presets in the screenshots have their own licenses, listed below.

## Credits

The preview photos in `public/specimens/` come from [Unsplash](https://unsplash.com/license). Each photographer is credited in the app and in `app/specimen-photos.js`. The screenshots show presets from [hstockeb/film-simulations-and-presets](https://github.com/hstockeb/film-simulations-and-presets) (CC BY 4.0) and [EmulsionPresets](https://github.com/peva3/EmulsionPresets).

Adobe and Lightroom are trademarks of Adobe Inc. Yadam is not affiliated with Adobe.
