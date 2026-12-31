<div align="center">

# Yadam

**The self-hosted home for your fonts, Lightroom presets and creative assets.**

See every preset on a photo. Type with every font. Know what you may use.

<sub><b>Y</b>et <b>a</b>nother (creative) <b>d</b>igital <b>a</b>sset <b>m</b>anager</sub>

[![CI](https://github.com/niklaskappler/yadam/actions/workflows/ci.yml/badge.svg)](https://github.com/niklaskappler/yadam/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-131416)](LICENSE)
[![Pull requests welcome](https://img.shields.io/badge/pull_requests-welcome-131416)](CONTRIBUTING.md)

[Install](#install) · [Guide](docs/guide.md) · [Server and NAS](docs/deploy.md) · [Develop](docs/development.md)

</div>

![A film preset compared with the original photo, next to its settings](docs/editor.jpg)

| [![Preset packs, with a cover that shows several presets on one photo](docs/packs.jpg)](docs/packs.jpg) | [![The same words set in several fonts](docs/fonts.jpg)](docs/fonts.jpg) | [![A form to record the license and permitted use of a source](docs/rights.jpg)](docs/rights.jpg) |
|:---:|:---:|:---:|
| **See a whole pack at once** | **Try your words in every font** | **Know what you may use** |

## Why Yadam

You bought the font bundle, downloaded forty preset packs and saved the license somewhere. Two years later they are ZIPs in five folders, and nobody knows what is inside or whether it may be used for a client.

Yadam keeps every download as an untouched original, organizes what is inside, and remembers where it came from and how you may use it.

- **Presets by pack.** See every `.xmp` and `.lrtemplate` on one photo, or on your own. Adjust a preset and export a copy.
- **Fonts by family.** Type directly on any font, installed or not.
- **Originals stay original.** ZIP, RAR and 7z archives are stored read-only. Their contents are extracted into tidy folders for other apps.
- **Rights in one place.** Record licenses, receipts, expiry dates and where an asset was used.
- **Duplicates found by content**, even when one copy is inside an archive.
- **A real file browser.** Lists, trees and previews of the library folder, with drag and drop, copy and paste, and folders of your own.
- **Versions.** `logo_v1` and `logo_v2` appear as one asset.
- **Damage check.** Yadam reads its originals once a month and tells you if one is missing or damaged.
- **Search by color** and find similar pictures.
- **Photo details, favorites and saved searches.** Filter by camera and year, and keep a search for later.
- **Trash and bulk editing.** Tag, license or remove many files at once, and undo it.
- **Collections** group assets from any source.
- **Design files** from Figma, XD, Sketch, InDesign, Illustrator, Photoshop and PowerPoint show the preview saved inside them. Filter them by app.
- **3D models** in a viewer you can turn, with their textures.
- **LUTs** on a photo, and **Photoshop add-ons**: brushes, patterns, gradients and swatches.
- **Website templates** as one entry each, instead of hundreds of loose files.
- **Audio** with waveforms, a player that goes on from page to page, tempo, key and loudness, and filters by genre, mood, instrument and theme.
- **Images, vectors and video** are in the same library, with previews.
- **No database, no lock-in.** The library is a folder you can back up, move and read without Yadam.
- **Your server, your files.** No account and no tracking.

## Install

### Docker

```sh
git clone https://github.com/niklaskappler/yadam.git
cd yadam
cp .env.example .env    # set a password
docker compose up -d --build
```

Open `http://<server>:8765`. To store the library on a NAS, or to use Dokploy, see [Run Yadam on a server](docs/deploy.md).

### On your computer

You need Node.js 22.18 or later and Python 3.10 or later. RAR and 7z also need `bsdtar`, which macOS includes. On Debian and Ubuntu, install `libarchive-tools`.

```sh
npm ci
npm run build
npm start
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765), and drop an archive onto the page. The [guide](docs/guide.md) explains the rest.

`npm start` is only reachable from this computer. `npm run dev` starts the development server, which other devices on your network can open too.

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

## Planned

- Import fonts from public providers such as Google Fonts
- A Mac app that activates fonts and places presets in Lightroom
- Scrubbing for video
- Reading archives inside other archives

The [roadmap](docs/roadmap.md) has the details. Is something missing? [Suggest a feature](https://github.com/niklaskappler/yadam/issues/new/choose).

## Contribute

Bug reports, ideas and pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md). [How Yadam works](docs/architecture.md) explains the code, and coding agents find their instructions in [AGENTS.md](AGENTS.md). Please report vulnerabilities [privately](SECURITY.md).

If Yadam is useful to you, a star helps others find it.

## License

[MIT](LICENSE). The bundled photos and the assets in the screenshots have their own licenses, listed below.

## Credits

The preview photos in `public/specimens/` come from [Unsplash](https://unsplash.com/license). Each photographer is credited in the app and in `app/specimen-photos.ts`. The screenshots show presets from [hstockeb/film-simulations-and-presets](https://github.com/hstockeb/film-simulations-and-presets) (CC BY 4.0) and [EmulsionPresets](https://github.com/peva3/EmulsionPresets), and the fonts Bricolage Grotesque, Fraunces and Instrument Serif from [Google Fonts](https://github.com/google/fonts) (SIL Open Font License).

Adobe and Lightroom are trademarks of Adobe Inc. Yadam is not affiliated with Adobe.
