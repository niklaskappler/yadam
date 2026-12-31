# Run Yadam on a server

Yadam runs as one container. Everything it stores is in `/data`:

```text
/data/library    the archive: originals, extracted copies, rights, tags and collections
/data/input      an optional folder to import from
```

Run only one instance per library. Two instances would overwrite each other's changes.

## Choose where the library is stored

| File | Storage |
|---|---|
| `compose.yml` | a Docker volume on the server |
| `compose.nfs.yml` | a NAS over NFS, recommended for a NAS |
| `compose.smb.yml` | a NAS over SMB |

With the NAS files, Docker mounts the share itself. If the NAS is offline, the container does not start. A folder that the server mounts, such as `/mnt/nas`, is riskier: if the mount is missing, Yadam would start with an empty library on the server's own disk.

### Prepare the NAS

1. Create a shared folder for Yadam only, for example `yadam`.
2. For NFS, allow the server's IP address to read and write it. The user and group from `PUID` and `PGID` need write access to the folder.
3. For SMB, create a user that can only access this folder.

## Docker Compose

```sh
cp .env.example .env    # then edit it
docker compose -f compose.nfs.yml up -d --build
```

## Dokploy

1. Create a project and add a service of the type **Compose**.
2. Select this repository and set the compose path to `./compose.nfs.yml`.
3. Copy the values from `.env.example` into **Environment** and adjust them. Set `YADAM_PASSWORD`, and set `YADAM_HOSTS` to the domain from the next step.
4. Under **Domains**, add your domain for the service `yadam` with container port `8765`. Turn on HTTPS.
5. Deploy.

If you only use the domain, remove the `ports` section from the compose file. Yadam is then not reachable around the proxy.

If uploads of large archives stop early, look for a size or time limit in the proxy in front of Yadam.

## Move an existing library

1. Stop Yadam on both sides.
2. Copy the whole library folder, including the hidden `.yadam` folder, to `library` in the shared folder.
3. Start the container.

```sh
rsync -a library/ /Volumes/yadam/library/
```

## Security

- Without `YADAM_PASSWORD`, everyone who can reach the server can view, change and delete assets.
- The browser sends the password with every request. Use HTTPS as soon as you leave a network you trust.
- Do not expose Yadam directly to the internet. Use a VPN such as WireGuard or Tailscale.

## Back up and update

Back up `/data/library` as a whole. The `raw/` folders and `.yadam/` cannot be recreated. The `unpacked/` folders are copies of the archive contents. [Back up your library](backup.md) shows how, and how to restore.

To update, pull the new version and run the same `docker compose` command again, or redeploy in Dokploy. `/api/health` reports whether Yadam can reach its storage and works without the password.
