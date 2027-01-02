# changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- A loading screen: while the app loads, the instance's name writes itself in Lobster over a loading bar, in the look of the last visit. On the sign-in page the name then moves into the sign-in card, which opens around it, and the backdrop fades in behind it.
- Without a background photo, the sign-in page shows ingredients and kitchen tools drawn in bold lines behind the card, in a new arrangement on every visit. They unfold from the middle of the screen as the page comes in and then sway gently, unless the device asks for reduced motion.
- The Host tab shows beside the Cuisine version whether it is the latest or which newer release is available. The backend asks GitHub for the latest release when an administrator opens the tab, at most every few hours; without internet access no tag is shown.

### Changed

- The sign-in card grows and shrinks smoothly with its content, its steps slide in and out, and its button shows a sheen on hover.
- The steam behind the sign-in card is off by default. An instance where an administrator saved the General settings keeps its choice, and the switch in the General tab turns it on.
- The Cloudflare Tunnel runs cloudflared 2026.12.2.

### Fixed

- A sub-recipe used by weight or volume no longer counts that amount as servings, which put far too much on the shopping list and into the nutrition. Units of one kind convert to the sub-recipe's yield (400 g of a 0.8 kg yield is half a batch). Without a yield to measure it by, the amount counts as one batch, and the editor says so. Amounts already on a shopping list stay as they are.

## [0.5.1] - 2026-12-19

- Ark is updated to 0.1.1.

## [0.5.0] - 2026-12-15

### Added

- The Storage and backup tab switches the file store: new uploads go to the chosen store at once and every other file moves there in the background, with progress, a list of files that could not be moved, and a check of every file against its checksum.
- Backups through Ark, the backup sidecar shared by the DELOARTS web apps: the database and the files of every store every night, a dump before every migration, a weekly restore test, optional encryption and a cloud copy. The Storage and backup tab shows Ark's state, runs and backups, starts a backup, restore test or verification, and edits the schedule and retention. Ark's problems are mailed to the alert recipients. A restore runs Ark's one-shot `ark-restore` service (docs/OPERATIONS.md section 3).

### Changed

- **`ARK_TOKEN`, `ARK_SECRET_KEY` and `ARK_DB_PASSWORD` are required in the env file** (docs/OPERATIONS.md section 2.5). The backend's entrypoint takes a dump through Ark before it migrates a database that holds data, and refuses to migrate without Ark unless `CUISINE_SKIP_PRE_MIGRATION_DUMP=true`.
- The privacy statement draft and the deletion dialogs name Ark's schedule and retention, and say that the files are backed up with the database.
- The storage switch pauses the backups while files move, and is refused while Ark cannot pause.
- The active file store is kept in the database. `STORAGE__PROVIDER` only picks the store of a new database; an existing instance keeps the store it uses now.
- The backend serves every file itself, also from SeaweedFS, which now stays on the internal network.
- **`LOCAL_STORAGE__BASE_DIR` is now `STORAGE__LOCAL_DIR`.** The compose file sets it; an installation that set the old name in its env file must rename it.
- The S3 store is called `s3`; `STORAGE__PROVIDER=seaweedfs` still works.

### Fixed

- A new `files` volume belonged to root, so the backend could not write the `local` store on a fresh installation. The image now creates `/app/files` for its own user.

### Removed

- The `backup` sidecar with its `backups` and `backup_control` volumes, **Back up now**, the restore guidance, the `BACKUP__*`, `BACKUP_DIR`, `BACKUP_KEEP_DAYS` and `BACKUP_HOUR` keys, and the backup warnings of the Storage and backup tab. Existing dumps stay in the old volume or directory until removed by hand.
- The storage command line (`storage copy`, `verify`, `remove-source`), the presigned file URLs, `STORAGE__PUBLIC_ENDPOINT_URL`, `STORAGE__USE_SSL`, `STORAGE__PRESIGNED_URL_SECONDS` and the `/objects/` location of the frontend's nginx.

## [0.4.0] - 2026-12-13

### Added

- Nutrition for more base ingredients: Austrian and Italian flour types (W700, W1600, Tipo 00 and 0, Manitoba), spelt and rye flours, durum semolina and squid ink.

### Changed

- Cuisine runs on Postgres 18 instead of 16, on a new database volume. **An instance on 0.3 or earlier must move its data by hand before it updates**: a dump with the old stack and a restore into the new one, described in docs/OPERATIONS.md section 4.1. Without it the new stack starts on an empty database, while the old data stays in the old volume.
- On phones, dialogs show as rounded cards.

### Removed

- The Postgres client tools and the build-time compiler from the backend image, which never used them.

## [0.3.0] - 2026-12-04

### Added

- The Kipferl logo as favicon and app icon, with a cream launch screen on Android.
- Amounts on a shopping list can be changed in place.
- Three base ingredients: spekulatius, lebkuchen and rice starch.

### Changed

- Household members are preselected as dinner guests only when the household switches it on; it is off by default, also for existing households.
- On a phone, the ⋮ button on the recipe page opens a panel with every action and its label.
- An open or installed app moves to a new release on its own, at the next navigation or when it comes back to the foreground.

### Fixed

- Mentions in a translation offer and insert names in the language being translated into, and take the plural from the amount.
- A sub-recipe used in several steps appears once in "you'll need", with the summed amount.

## [0.2.0] - 2026-11-29

### Added

- A second cook mode layout with every step in one scrolling column, saved per account.
- Eight base ingredients and seven pieces of equipment.

### Changed

- "Finish" in cook mode logs the meal directly, at most once a day per person; existing duplicates are merged.
- Ingredients and equipment that already exist on an instance, also as drafts, become the base catalogue's entry when an update brings them.

### Fixed

- The first start no longer fails on slower hosts such as a Raspberry Pi.
- Amounts take the unit's plural ("2 Zehen").
- Dark mode in the sticky editor header, the recipe page layout at laptop width, and the card width on the AI agents tab.

## [0.1.0] - 2026-11-27

The first release.

### Added

- Recipes with steps that name their ingredients and equipment, sub-recipes, variations, revisions and co-editors; ingredient lists, nutrition, allergens and diets derived from the steps and scaled with the servings.
- German and English throughout, for the interface and for recipe and catalogue text.
- An ingredient catalogue with nutrition, unit conversions and the 14 EU allergens, seeded with about 670 base ingredients from USDA FoodData Central.
- Favourites, ratings, private notes, allergies, intolerances and diets with warnings, and dinner guests.
- Households with a shared meal plan, a cooking calendar, meal plan suggestions and live shared shopping lists.
- Recipe visibility from private to public, set per recipe with an admin default.
- Recipe exchange as `.cui` files and a catalogue file for moving data between instances.
- Peering: pair two Cuisine instances to share recipes as read-only mirrors.
- An MCP surface for AI agents, with tokens or OAuth, to search recipes and import them from websites and PDFs as drafts.
- Accounts managed by administrators, groups as permission bundles, mandatory two-factor authentication, passkeys, access tokens and a security log.
- An admin area with branding, mail, webhooks, banners and notices, legal pages with consents, feature switches, retention, maintenance mode and readings of the host, storage and backups.
- File storage in Postgres, on a local volume or in SeaweedFS.
- Installs as an app on Android and iOS.
- A Docker Compose stack of prebuilt images for linux/amd64 and linux/arm64 (Raspberry Pi), with Postgres, Redis, nightly database dumps and an optional Cloudflare Tunnel.
