# 0007 backups run in Ark, the shared backup sidecar

- Status: accepted
- Date: 2026-12-13

## context

Cuisine backed itself up with a sidecar of its own: a nightly `pg_dump` into a volume, a control file the backend wrote to request a dump, and a directory listing the admin area read. It never backed up the files of the `local` or `s3` stores, it could not restore without a shell and a written guide, and it knew nothing of a running storage move. The DELOARTS web apps now share one backup service, Ark, which backs up a database and file sources, keeps versions with a retention, tests restores, encrypts, copies to a cloud bucket and restores in a one-shot container.

## decision

The `backup` sidecar goes, and Cuisine runs Ark next to it as described in Ark's interface. The backend tells Ark its sources (the database and every store that holds files), sends the schedule and retention kept in the admin area, pauses Ark around a storage switch and move, and reads Ark's state for the Storage and backup tab. A copy of the configuration stays in the settings table, so the privacy draft and the deletion texts read the retention without asking Ark, and a new Ark receives it. The entrypoint asks Ark for a dump before it migrates a database that holds data. Ark's problems become backup alerts, mailed at most once per problem and reminded daily.

## consequences

Files are backed up with the database, a restore needs no guide beyond starting `ark-restore`, and the three apps are backed up and restored the same way. Cuisine depends on Ark being reachable: the tab shows that it is not, a switch is refused while Ark cannot pause, and a migration is refused without a dump unless an operator skips it explicitly. The env file needs Ark's token, secret key and database password. Old dumps stay in the old volume until removed by hand.
