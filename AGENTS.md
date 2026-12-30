# Instructions for coding agents

Yadam is a self-hosted library for fonts, presets and other creative assets. A Next.js app (`app/`, TypeScript) talks to a Python service (`server/`, standard library only) that owns the library on disk.

Read `docs/architecture.md` before you change behavior, and `docs/development.md` for common changes.

## Commands

```sh
npm ci                 # install
npm run test:server    # Python tests, under a second
npm run test:app       # Node tests
npm run typecheck      # types only, fast
npm test               # both
npm run build          # must pass before you finish
YADAM_PORT=8799 YADAM_ARCHIVE=/tmp/yadam YADAM_INPUT=/tmp/yadam-input npm run dev
```

## Protect people's files

- `library/` and `input/` hold a person's real files. Never read them for test data, change them or delete them. Set `YADAM_ARCHIVE` and `YADAM_INPUT` to temporary folders, as above.
- Port 8765 may be in use by the person's own instance. Use another port, and only stop processes that you started.
- Never commit fonts, presets, photos or `.env` files.

## Rules that must stay true

- The content of originals in `<Type>/raw/` never changes. People can move and rename them. Everything in `<Type>/unpacked/` can be created again.
- The folders for each type, `raw` and `unpacked` always stay. The rules are in `server/folders.py`.
- Nothing is deleted unless the user asks for it. Before a duplicate is removed, the archived content is checked again.
- An existing file is never overwritten by different content. Use `write_json` and `free_path` in `server/files.py`.
- Paths from uploads and archives are untrusted. Use `import_path` and `safe_part`, and check that the result is inside the library.
- Records from earlier versions must still open. Treat new fields as optional.
- Change `library.packs` only while holding `library.lock`. The lock is not reentrant.
- A detected license is a suggestion. Never set usage rights automatically.
- Every route in `app/api/` calls `refuse()` from `app/access.ts`, because `proxy.ts` skips API paths. The health check is the only exception.

## Style

- `app/types.ts` describes the API. When you change an answer of the server, change it there too. Do not use `any` or `@ts-ignore`.
- Modules that tests import use the `.ts` extension in their own imports, because Node runs them directly. Avoid TypeScript syntax that needs compiling, such as `enum`.
- Do not add dependencies without asking. The server has none.
- Prefer a small function in the module that owns the subject. See the table in `docs/architecture.md`.
- Comments explain why, not what.
- Interface text is plain, short English: say what happens and what to do next. Use the terms from `docs/architecture.md`.
- The design is quiet and typographic. Use the variables at the top of `app/globals.css`, and add no new colors, shadows or icon sets.

## Before you finish

1. Add or update a test for changed behavior. Server tests are named after their module, such as `tests/test_fonts.py`.
2. Run `npm test` and `npm run build`.
3. For visible changes, open the page and check the browser console.
4. Update `README.md` or `docs/` if users or developers need to know.
