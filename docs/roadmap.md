# Roadmap

Ideas we want to build, in no fixed order. Open an issue before you start on one, so we can agree on the approach.

## Import fonts from public providers

Search a provider such as Google Fonts inside Yadam, preview a family, and add it to the library with one click.

- **Providers:** start with Google Fonts. Keep providers behind one small interface, so others such as Fontsource or Fontshare can follow. Check each provider's terms before adding it.
- **Import:** download the complete family with its license file and import it through `Library.add()`, like any other archive. Previews, families and duplicate checks then work without special cases.
- **Origin and rights:** store the provider's page as the source link, and the version if there is one. The license is suggested as usual. The user still confirms the usage rights.
- **Updates:** show when a provider has a newer version. Never replace the stored original. A new version is a new import.
- **Privacy:** contact a provider only when the user searches or imports. Send requests from the server, so that the provider does not see the visitor's browser. Yadam must keep working offline.

## Mac app

Activate fonts on demand and place presets in Lightroom's folder, straight from the library.

## Better previews

Scrubbing for video, playing AIFF files, 3D models with Draco compression, and Photoshop shapes and styles.

## Archives inside archives

Read bundles that contain further ZIP, RAR or 7z files.
