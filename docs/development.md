# Develop Yadam

Read [How Yadam works](architecture.md) first. It explains the two processes, the library on disk and the modules.

## Set up

You need Node.js 22.18 or later, Python 3.10 or later, and `bsdtar` for RAR and 7z. macOS includes `bsdtar`. On Debian and Ubuntu, install `libarchive-tools`. There are no Python packages to install.

```sh
git clone https://github.com/niklaskappler/yadam.git
cd yadam
npm ci
YADAM_ARCHIVE=/tmp/yadam YADAM_INPUT=/tmp/yadam-input npm run dev
```

Always develop with a separate library, as above. The page reloads when you change `app/`. Restart after changes in `server/`.

The repository uses Git's SHA-256 object format. Git 2.42 or later is recommended, and some older Git tools cannot open it.

## Test

| Command | Checks |
|---|---|
| `npm test` | Both test suites below |
| `npm run test:server` | The archive service, with Python's `unittest` |
| `npm run test:app` | Preset conversion, access rules and the API types, with Node's test runner |
| `npm run typecheck` | The types of the app and its tests |
| `npm run build` | The types, and that the app compiles |

Run one file or one test:

```sh
python3 -m unittest tests/test_fonts.py
python3 -m unittest discover -s tests -k folders_line_up
node --test tests/lrtemplate.test.ts
```

Server tests use a temporary library. `LibraryCase` in `tests/support.py` provides one, with helpers to add files and archives. Build test files in code instead of adding real fonts or presets to the repository.

To work on the service alone:

```sh
python3 -m server --archive /tmp/yadam --input /tmp/yadam-input --port 8900
curl http://127.0.0.1:8900/api/overview
```

## Common changes

**Support another file type.** Add its extension to `FORMATS` in `server/formats.py`. If browsers can show it, add it to `PREVIEWS` too. A new app belongs in `APPS`, and in `app/areas.ts`, so that it appears in the menu. For something that another app loads, such as brushes, add its kind to `ADD_ONS`. If it is a ZIP with a picture inside, add it to `COVERS` in `server/designs.py`. For a design file, add its app to `APPS`, so it can be filtered. Files already in a library keep the type they were imported with, unless `regroup` in `server/formats.py` changes it.

**Recognize another license.** Add a name and a pattern to `LICENSES` in `server/sources.py`. The first match wins, so put specific patterns first.

**Add a field to records.** Old records do not have it. Read it with `.get()`, or fill it in `Library.prepare()`. Add a test that opens a record without the field.

**Change what the API answers.** Update `app/types.ts` as well. `tests/contract.test.ts` starts the service and fails if a field is missing, unknown or has another type. Add new kinds of answers there.

**Add an API route.** Add it to `dispatch` in `server/api.py`, a test to `tests/test_api.py`, and its answer to `app/types.ts`. The app passes all `/api/` paths on.

**Improve a preset preview.** Settings are read in `app/xmp-settings.ts` and applied in `app/preset-render.ts`. Compare the result with Lightroom.

## Branches

`main` always works and is the only long-lived branch.

1. Create a short branch from `main`, such as `feature/video-preview` or `fix/font-names`.
2. Open a pull request. Its title becomes a line in the release notes, so describe the change for users.
3. Add a label: `enhancement`, `bug` or `documentation`. `skip-changelog` leaves it out of the notes.
4. Squash and merge once the checks pass.

Every merge into `main` publishes the Docker image `edge`, for trying out what comes next.

## Release

Releases are created automatically when the version changes:

```sh
git switch -c release/0.2.0 main
npm version minor --no-git-tag-version    # or patch, or major
git commit -am "Release 0.2.0"
```

Merge this branch with a pull request. GitHub then runs the tests, publishes the images `0.2.0`, `0.2` and `latest`, and creates the tag `v0.2.0` with release notes. Do not create tags by hand.

Versions follow [Semantic Versioning](https://semver.org). Before 1.0, a new minor version may need changes to your setup. Say so at the top of the release notes. A library must always open in the next version.
