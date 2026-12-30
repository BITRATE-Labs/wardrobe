# Contributing

Use the disposable demo and fictional data when developing. Please leave real receipts, order details, project paths, purchased artwork, customer files, database backups and catalog exports out of commits, screenshots and issue reports.

Run these checks from the repository root with Python 3.11 or newer.

~~~sh
python -m unittest discover -v
python -m wardrobe demo
~~~

For a visible change, check the demo on a narrow screen too. Try finding a previous edit, adding a set and restoring details. For an import change, cover a repeated import, a conflicting key and a failed write. Keep the default editor usable without a network connection.

The Python package owns validation, the SQLite journal and the local HTTP interface. The browser files in `wardrobe/web` are served directly. There is no JavaScript build step.
