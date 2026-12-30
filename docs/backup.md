# Back up your library

Yadam keeps everything in one folder: `library/`, or the folder in `YADAM_ARCHIVE`. In Docker it is `/data/library`.

| Folder | Content | Back it up? |
|---|---|---|
| `Fonts/raw/`, `Presets/raw/` and the other `raw` folders | Your originals | Yes |
| `.yadam/` | Rights, tags, collections, saved searches and versions | Yes |
| `Fonts/unpacked/` and the other `unpacked` folders | Extracted copies | No, Yadam can make them again |

Earlier versions used `Files/` for originals and `Assets/` for copies. Back up `Files/` too if you have it.

Hidden folders are easy to miss. Check that your backup contains `.yadam`, because without it only the files are left.

## Copy it to another disk

This keeps the copy up to date and never deletes anything from it:

```sh
rsync -a --exclude '/*/unpacked/' --exclude /Assets/ library/ /Volumes/Backup/yadam/
```

You can run it while Yadam is running, but not during an import. Snapshots of your NAS are useful too. They do not replace a copy on another device.

## Restore

1. Stop Yadam.
2. Copy the backup, including `.yadam/`, back into an empty library folder.
3. Start Yadam, then choose **Check now** under **Originals** on the home page.

To repair a single file, copy it back to the same place in its `raw` folder and choose **Check now**.

The library remembers which copies it made in the `unpacked` folders. If they are missing, rename a source or move it to the trash and restore it to create its copies again.
