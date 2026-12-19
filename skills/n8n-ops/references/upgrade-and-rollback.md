# Upgrade and rollback

## What `n8n_upgrade.py upgrade --apply` does

1. **Exports while n8n runs:** `n8n export:workflow --backup` and `n8n export:credentials --backup` inside the container (credentials stay encrypted with the instance key, they are not decrypted). Files are copied to `<backup>/export/`.
2. **Stops the container** so the SQLite file is consistent, tars the data mount (`/home/node/.n8n`) with a helper container that uses the same n8n image (no extra image to pull), writes `volume.tar.gz.sha256`, saves the container settings to `container.json` (mode 600) and `manifest.json`, and tags the old image `n8nops-rollback:<stamp>` so it survives a later image prune.
3. **Pulls the target image.** If the pull fails, the old container is started again and nothing else changed.
4. **Renames the old container** to `<name>-before-<stamp>` (stopped, restart policy off) and **creates a new container** with the same name, volume, published ports, network, restart policy and environment, on the new image. Extra variables come from `--env KEY=VALUE`.
5. **Waits** for `/healthz`, then for the log line "Editor is now accessible", and prints `version_in_log` and `log_problems` (lines such as "Unrecognized node type").

If the new container cannot be created, the old one is renamed back and started.

## Rollback

`n8n_upgrade.py rollback <container> --backup <folder> [--apply]`:

1. Checks the tarball against its sha256.
2. Stops the new container, empties the data volume and extracts the tarball.
3. Removes the new container, renames the kept old container back and starts it on the old image.

Database migrations only go forward, so a rollback always restores the volume. Everything written after the backup is lost, including executions and workflow edits. That is the price of a clean way back.

## Order of versions

- n8n documents the 3.0 migration report for 2.x instances only, and removes it from the interface from 3.5.0. From 1.x, upgrade to the newest 2.x first, open Settings > Migration Report, fix what it lists, then go to 3.x.
- One jump from 1.100.1 straight to 3.5.4 worked in our throwaway test with a small SQLite instance. That is one data point, not a recommendation for a production instance.
- Pin the image tag. Do not use `latest` for a production instance.

## Things the script does not do

- Compose-managed containers: `upgrade` and `rollback` refuse. Use `backup` here, change the image tag in the compose file, run `docker compose up -d --no-deps <service>`. To roll back, stop the service, restore the tarball into the volume, set the old tag.
- Postgres: the volume does not contain the database. Run `pg_dump` yourself and restore with `pg_restore` on rollback. The script warns when `DB_TYPE` starts with `postgres`.
- Queue mode with workers, external binary data stores and other containers that mount the same volume.
- It never touches a container you did not name.

## Checks before and after

Before: `df -h` (backup and image need space), `docker ps` (right container), `python3 n8n_ops.py readiness --text`, `python3 n8n_ops.py errors --hours 24 --text` (know the failures that exist before you start, so you do not blame the upgrade for them).

After: `healthy`, `version_in_log`, `log_problems`, `errors --hours 1`, one real workflow run.

## Keep the backup private

`container.json` contains the environment of the container, which can include the encryption key and database passwords. The folder is mode 700. Copy it off the host only to storage the user controls, and never into a chat or a repository.
