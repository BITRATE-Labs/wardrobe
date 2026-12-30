# Wardrobe

A private, searchable shelf for avatar outfits and world assets. Keep the original purchase, your fitted version and the notes from the last fix together.

![Wardrobe showing illustrated outfits, a studio set, and their individual pieces](docs/wardrobe.png)

## Try it

From this folder, run the demo with Python 3.11 or newer. No account or package install is required.

~~~sh
python -m wardrobe demo
~~~

Open **After hours**, then **Pilot jacket**. The jacket has a fit, a change to the cuffs and one thing left to try. Search for **elbows** to find it again. The sample collection disappears when you stop the demo.

## Start a library

~~~sh
python -m wardrobe
~~~

Your browser opens a local editor. Keep the terminal open while you work. Press **Ctrl+C** to stop.

1. **Add item** saves a piece, creator, product page, picture and optional fits. Put purchase details and file paths under **Private details**.
2. **New set** brings pieces together. A pair of boots can belong to several outfits. A lighting rig can be a set inside a stage.
3. **Log edit** records what changed, what you checked and where to pick up. Use **Link files** to paste a checkpoint path, then find it by filename. **Update a fit** advances one base without changing the original product version.
4. **History** can restore an earlier description, fit, picture or set membership. This adds a revision and leaves the files on disk untouched.

To check an existing folder for files you missed, run `python -m wardrobe scan "path/to/assets"`. This reads filenames and compares them with your library. It never imports a folder on its own.

## Connect to VRDex

Choose **Connect to VRDex** in the sidebar. Check the account in the window that opens, compare the six characters in both windows, then choose **Connect**. The demo stays offline.

Wardrobe combines your local catalog with your [private VRDex library](https://vrdex.net/account/library). It checks for changes when you open the editor, after an edit and every minute while open. The terminal also syncs after saving. If you change the same field in both places, choose **Review changes** to compare the two values.

Before connecting, check the notes, fit information and pictures you want to share with your account. To skip a card, edit it and select **Keep this card out of sync**. File links, purchase details under **Private details**, tags and your edit history always stay on the computer. [Sync controls and recovery](docs/workflows.md#sync-and-recovery) cover offline use, revocation and private fit exclusions.

### Where things live

The editor listens on this computer only. It stores one SQLite database in `~/.wardrobe` unless you choose a different folder with `--library` or `WARDROBE_LIBRARY`. Keep that folder outside source control. The database is **not encrypted**. Anyone who can read it can see the collection. Keep the terminal link private.

| Action | What it includes |
| --- | --- |
| Create backup | All cards, pictures, local evidence and edit history in a new database file |
| Export | Titles, creators, links, pictures, item notes, fits and sets. Review this file before sharing. |
| Import | Adds missing keys and flags differences. Optionally fills blank images on matching records. |

Linked meshes, projects and archives stay where you put them. Back them up separately. Wardrobe leaves your Unity and Blender projects untouched.

[Use the command line and import a collection](docs/workflows.md) · [Contributing](CONTRIBUTING.md)
