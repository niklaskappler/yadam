# Contribute to Yadam

Bug reports and pull requests are welcome. For a larger change, open an issue first, so we can agree on the approach.

1. Install the requirements from the [README](README.md) and run `npm ci`.
2. Start the app with `npm run dev`. To protect your own library, use a separate one: `YADAM_ARCHIVE=/tmp/yadam YADAM_INPUT=/tmp/yadam-input npm run dev`
3. Run `npm test` and `npm run build` before you open a pull request.

[How Yadam works](docs/architecture.md) explains the parts, and [Develop Yadam](docs/development.md) covers setup, tests and common changes. If you work with a coding agent, it finds its instructions in [AGENTS.md](AGENTS.md). You are responsible for what it writes.

What matters most in this project:

- Originals are never changed. Nothing is deleted unless the user asks for it.
- The Python service only uses the standard library.
- New behavior in the archive service comes with a test.

Do not attach fonts, presets or other assets to issues or tests unless their license allows it.

Everyone who takes part follows the [Code of Conduct](CODE_OF_CONDUCT.md).
