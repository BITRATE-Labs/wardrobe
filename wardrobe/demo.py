"""All titles, makers, looks and edits here are fictional."""

from . import store

PIECES = [
    ("pilot", "Pilot jacket", "Layers", "Half Moon", "Shell"),
    ("stride", "Field sneakers", "Feet", "Form Studio", "Canvas"),
    ("mono", "Relay headphones", "Accessories", "Good Frequency", "Audio"),
    ("arc", "Arc pleats", "Bottoms", "Half Moon", "Pleated"),
    ("needle", "Needle cap", "Hats", "Form Studio", "Canvas"),
    ("lens", "Tint frames", "Glasses", "Good Frequency", "Acetate"),
    ("one", "High neck top", "Tops", "Half Moon", "Rib knit"),
    ("loop", "Loop earrings", "Jewelry", "Form Studio", "Chrome"),
    ("stage", "Signal booth", "Stage & DJ", "Good Frequency", "Stage"),
    ("tower", "Monitor stack", "Video & audio", "Good Frequency", "Audio"),
    ("leaf", "Broadleaf planter", "Nature", "Form Studio", "Interior"),
    ("light", "Task lamp", "Lighting", "Form Studio", "Interior"),
    ("foam", "Studio wall tiles", "Materials", "Good Frequency", "Interior"),
    ("ink", "Porcelain finish", "Shaders", "Half Moon", "Ceramic"),
    ("wave", "Soft waves", "Hair", "Form Studio", "Style"),
    ("ear", "Tufted ears", "Ears & tails", "Half Moon", "Style"),
]


def populate(path):
    items = []
    local = {}
    for key, title, category, maker, tag in PIECES:
        identity = "sample." + key
        row = dict(key=identity, title=title, category=category, creator=maker, stockVersion="1.0")
        if key in ("pilot", "arc", "stride", "lens", "one", "wave", "ear", "mono"):
            row["fits"] = [dict(base="Nova", status="fitted", revision="v2")]
        local[identity] = {"tags": [tag], "sources": ["Sample collection"]}
        items.append(row)
    groups = []
    for key, title, members, children in (
        ("look", "After hours", ("pilot", "arc", "one", "stride"), ("sound",)),
        ("day", "Day off", ("needle", "stride", "one", "lens", "arc"), ()),
        ("set", "Studio corner", ("stage", "tower", "leaf", "light", "foam"), ()),
        ("sound", "Finishing touches", ("mono", "loop"), ()),
    ):
        groups.append(dict(key="sample." + key, title=title, items=["sample." + m for m in members],
                           groups=["sample." + m for m in children]))
    with store.connect(path) as db:
        store.ingest(db, {"format": store.FORMAT, "items": items, "groups": groups, "local": local})
        store.capture(db, "sample.pilot", dict(summary="Raised the cuffs so they clear the gloves.",
                      version="v2", project="Night stage", test="Checked the elbows at full bend.",
                      next="Try the long gloves with the wrist strap."), base="Nova", state="tested")
