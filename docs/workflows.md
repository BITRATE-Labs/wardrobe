# Working with an existing collection

Use the same library for the editor and your tools. The examples below run from the checkout. Put global options such as `--json` and `--library` before the command.

## One piece, several looks

~~~sh
python -m wardrobe add jacket "Pilot jacket" --category Layers --version 2.1
python -m wardrobe add headphones "Relay headphones" --category Accessories
python -m wardrobe add evening "After hours" --member jacket --member headphones
python -m wardrobe search jacket
python -m wardrobe --json show jacket
~~~

A key stays the same when the title changes. In the editor, click the key below the item title to copy it. Use `show` to get the latest revision, file paths, parent sets and the entire edit history. Use `stats` for category totals.

## After an edit

In the editor, open **Log edit**. Expand **Link files** to paste paths, one per line. You can paste quoted paths from a file manager. The browser stores these as private references and never opens the files. Search by filename or use **Sources** to copy a path.

For a scripted edit, read the item first and pass its current revision.

~~~sh
python -m wardrobe record jacket "Raised the cuffs to clear the gloves" --base Nova --version fit03 --status fitted --tested "Elbows clear at full bend" --next "Test the wrist strap" --if-revision 1
~~~

- A stale revision stops the write. Read the latest entry and reconcile before retrying.
- Add `--file path/to/jacket.blend` to fingerprint a saved file. Repeat the flag to include an export or a test report. Only paths, sizes and SHA-256 hashes are stored.
- Run `python -m wardrobe check jacket path/to/jacket.blend` to compare the current file with its last recorded fingerprint.
- For a world prop, use `--project` and skip the avatar base. The edit still appears in search.
- Search by an earlier finding with `python -m wardrobe --json search cuffs`. In the browser, closing an open detail panel and switching away and back refreshes the list.

Without `--base`, the work revision stays in the private history. With it, the revision also appears on the fit in catalog exports. Fit status can be `planned`, `fitted` or `tested`.

### Attach the latest render

If your render tool exports a small WebP, include `--picture preview.webp --if-revision 4` with `record`. Use the current revision from `show`. An item accepts up to 13,482 bytes of image data and a set accepts 35,982. Use a static file with no embedded metadata. The previous picture stays in History. To use a full-size picture, choose **Edit details** in the editor and replace the image there.

## Find files you missed

~~~sh
python -m wardrobe scan "path/to/assets"
python -m wardrobe --json scan "path/to/assets" --include-linked --extension png
~~~

The first command lists unlinked files and any paths it skipped. It checks models, Blender files, Unity packages and prefabs, archives and layered source files. Use `--extension` to add another type. The scan skips source control folders, avoids symbolic links and junctions, and never opens the assets. It reads the existing library without changing it.

Use `--include-linked` to see which keys a file belongs to. A direct link takes priority over a matching parent folder. A folder match can mean an item has an entire archive attached. Check the individual file before using it as a fit. An unlinked file might be another version of a piece you already own.

To find new versions inside linked folders, save a private index. Compare against it the next time you work in that folder.

~~~sh
python -m wardrobe scan "path/to/assets" --save-index ../before.json
python -m wardrobe scan "path/to/assets" --since ../before.json
~~~

The index contains filenames, sizes and modification times. Keep it outside the checkout. The second command lists new files and possible changes with the matching keys. Check the actual file before logging an edit. A new timestamp alone can trigger a match. Files removed since the scan are omitted. After review, save a new index under a fresh name with the same folder and extensions.

Importing new links or filling images leaves the last hands-on note in **Edit history**. The full history on a card still shows those imports. Restoring an older revision brings back the details and links it had at the time.

## Bring in a catalog

The transfer menu reads `vrdex.library/1` and `vrdex.library/2`. An import previews new records and differences before it writes. For bulk intake with private evidence, make a JSON file **outside this checkout**.

~~~json
{
  "format": "wardrobe.intake/1",
  "items": [
    {"key": "desk", "title": "Desk lamp", "category": "Lighting", "stockVersion": "1.2"}
  ],
  "groups": [
    {"key": "studio", "title": "Studio corner", "items": ["desk"], "groups": []}
  ],
  "local": {
    "desk": {
      "tags": ["Brass"],
      "sources": ["Receipt"],
      "context": "The box contains two shade sizes."
    }
  }
}
~~~

~~~sh
python -m wardrobe import ../intake.json --dry-run
python -m wardrobe import ../intake.json
~~~

Every set must refer to records inside the same file. Keys must be unique. A set can have several parents, but loops are rejected. For each existing key, private intake can append new tags, source labels and file paths and fill an empty acquisition date or working note. Review the `different` keys separately. Import leaves their descriptions and fits alone.

If an item or set needs a picture and every other field matches, **Fill missing images** can add it. In the terminal, include `--fill-images` with `--dry-run` to see the affected keys in `filled`. Remove `--dry-run` to apply. Without the option, eligible keys are listed under `fillable` and their images stay blank. A changed fit, a different member order or an existing picture prevents replacement.

An item can also have `creator`, `sourceUrl` (a public HTTPS listing), `notes`, `thumbnail` and up to twelve `fits`. Each fit has a `base`, `status`, optional `revision` and `notes`. A set can have a `cover`. The editor resizes images for transfer. In private intake, `local` also accepts `files` (a list of paths) and `acquired` (a date string). A source label containing “receipt” appears under Receipts. Use “Installed package” for an installed dependency. Neither label proves permission to redistribute an asset.

## Sync and recovery

Sync is optional. Start in the local editor, then sign in at [VRDex](https://vrdex.net/account/library) if prompted. Check the account and code before connecting. Windows protects the connection with the current user's credentials. On macOS and Linux, install the optional package with `python -m pip install ".[sync]"` and unlock the system keychain. The editor works offline without these packages.

| Task | Action |
| --- | --- |
| Check for changes | Open the sidebar's VRDex button and choose **Sync now**. The terminal commands are `python -m wardrobe sync` and `python -m wardrobe sync-status`. |
| Edit while offline | Save normally. The next successful check picks up pending changes. Closing the editor stops background checks. |
| Compare two versions | Open **Review changes**. Choose the local or VRDex values for the fields shown. Changes to separate fields are combined automatically. |
| Keep a card here | Select **Keep this card out of sync** before connecting or creating the card. This skips future updates. An existing online copy stays there. Excluding a set leaves its individual pieces eligible. |
| Recover an online removal | Wardrobe keeps the local card, its history and its file links. Open the editor and clear **Keep this card out of sync** to send it back. |
| Stop syncing | Use **Pause** or **Disconnect**. To remove the computer's access on VRDex, revoke **Wardrobe desktop** under [Tokens](https://vrdex.net/developers/tokens). |

### Keep selected fits private

For a library with shared source material, you can exclude keys or particular fits before pairing. Save `sync-policy.json` beside the database. Leave out fields you don't use. Use the item's stable key, not its title.

~~~json
{
  "exclude": ["set.study"],
  "privateBases": ["Prototype"],
  "privateFits": [{"key": "item.jacket", "base": "Sample"}]
}
~~~

Excluded fits stay attached to the local item when another field changes online. An existing connection pauses transfers if its saved exclusions no longer match this file. Restore the previous file before continuing. For a single item, the editor checkbox is easier to change. Exclusions apply to sync only. A manual export includes all catalog fields.

### Backups and accounts

A library stays paired to its original account even if you disconnect. To use a second account, open an empty folder with `--library`. Backups include the private sync history but omit the credential. Keep your exclusions file with your private backup. Reconnect a restored library to the same account.

## Back up and recover

Use **Library files → Create backup** or run `python -m wardrobe backup ../collection-backup.sqlite3`. Keep a separate copy of the database backup and the files it points to. To recover, copy a verified backup to a **new** empty folder as `wardrobe.sqlite3` and open it with `python -m wardrobe --library ../recovered`. Check your items and history there before retiring another copy.

A catalog export deliberately leaves out local sources and history. It can still contain private notes in visible fields, store links or images you cannot redistribute. Check the destination's size limits and review it before transfer.
