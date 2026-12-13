# 0006 the active file store lives in the database and is switched in the admin area

- Status: accepted
- Date: 2026-12-13

## context

ADR 0002 picked the store from `STORAGE__PROVIDER` and left moving files to a command line run on the server: copy, change the env file, restart, copy again, verify, remove the source. Every step needed a shell, files uploaded between the steps were easy to miss, and browsers loaded files from SeaweedFS through presigned URLs and an nginx location of their own. The DELOARTS web apps now share one storage design and one backup service (Ark), which needs to know which stores hold files and to pause while they move.

## decision

The three stores stay (`postgres`, `local`, `s3`; `s3` is any S3 service, the bundled SeaweedFS by default). Each `stored_files` row names the store that holds its bytes, and reads and deletes go there. The active store is a settings row, seeded once from `STORAGE__PROVIDER` and afterwards changed only by the storage switch in the admin area, which starts a background move in the same transaction. Every backend process runs a mover; a lease on the database clock lets one work at a time and lets another resume after a restart. A file changes store only after its copy was read back and matched its SHA-256. The connection settings stay in the environment and are shown read-only. The backend serves every file itself; presigned URLs, `STORAGE__PUBLIC_ENDPOINT_URL` and the `/objects/` location are gone, and the storage command line with them.

## consequences

An administrator moves files with one action and sees the progress and the failures; nothing needs a shell. Files are always readable during a move, since each row names where its bytes are. Every file passes through the backend, which costs some bandwidth on large photos but keeps one set of access rules and headers, and keeps SeaweedFS off the network browsers reach. The env value no longer decides anything on an existing database, which the startup log says when they differ. A backup service hooks into the switch and the move through two ports, so it pauses before files change place.
