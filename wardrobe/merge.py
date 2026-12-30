"""Three-way reconciliation of portable fields. Private records never enter a write batch."""

from dataclasses import dataclass, field

from . import model as m

HELD = m.HELD


def group(entry):
    return "items" in entry


def normalized(entry):
    return m.group(entry) if group(entry) else m.item(entry)


def validate(records):
    items = [row for row in records.values() if not group(row)]
    groups = [row for row in records.values() if group(row)]
    m.check_links(items, groups)


class Privacy:
    """Exclusions belong to a local library, never to an incoming catalog."""

    def __init__(self, config, cards):
        m.only(config, ("exclude", "privateBases", "privateFits"))
        self.keys = {m.key(k) for k in m.array(config.get("exclude", []))}
        for key, card in cards.items():
            tags = {t.casefold() for t in card["local"]["tags"]}
            if tags & m.LOCAL_TAGS:
                self.keys.add(key)
        self.bases = {m.text(x, 120, needed=True).casefold() for x in m.array(config.get("privateBases", []))}
        self.fits = set()
        for row in m.array(config.get("privateFits", [])):
            m.only(row, ("key", "base"))
            self.fits.add((m.key(row.get("key")), m.text(row.get("base"), 120, needed=True).casefold()))

    def private(self, key, field, value):
        if field != "fits":
            return value in self.keys
        base = value["base"].casefold()
        return base in self.bases or (key, base) in self.fits

    def separate(self, entry, keep=None):
        """Strip private fields. Optionally put back only what that side already owned."""
        result = normalized(entry)
        key = result["key"]
        for name in (("items", "groups") if group(result) else ("fits",)):
            public = [v for v in result[name] if not self.private(key, name, v)]
            for i, value in enumerate((keep or {}).get(name, [])):
                if self.private(key, name, value):
                    public.insert(i, value)
            result[name] = public
        return normalized(result)


@dataclass
class Plan:
    local: dict = field(default_factory=dict)
    remote: dict = field(default_factory=dict)
    conflicts: dict = field(default_factory=dict)
    held: set = field(default_factory=set)


def compare(base, ours, theirs, key, conflicts):
    """Keep disjoint edits, even if another field on the same card needs a decision."""
    m.require(group(ours) == group(theirs), f"An item and a set share the key {key}. Resolve it before syncing.")
    original = base or {}
    result = {}
    clashes = []
    for name, local in ours.items():
        other = theirs[name]
        if local == other or other == original.get(name):
            result[name] = local
        elif local == original.get(name):
            result[name] = other
        elif not base and name in ("thumbnail", "cover") and (not local or not other):
            # A large initial upload can commit the layout before all covers arrive.
            result[name] = local or other
        else:
            clashes.append(name)
    if clashes:
        conflicts[key] = dict(fields=clashes, base=base, combined=result)
        return None
    return normalized(result)


def reconcile(cards, base, remote, config):
    policy = Privacy(config, cards)
    out = Plan(local={k: c["entry"] for k, c in cards.items()}, remote=remote.copy())
    # An online removal keeps the local source, history and file links. Never
    # recreate the remote item on the next automatic pass.
    out.held = ((set(base) - remote.keys()) & cards.keys()) - policy.keys
    policy.keys.update(out.held)
    for key in sorted((cards.keys() | remote.keys()) - policy.keys):
        local = out.local.get(key)
        cloud = remote.get(key)
        if not local:
            m.require(policy.separate(cloud) == cloud, "A remote record refers to excluded fields")
            out.local[key] = cloud
        elif not cloud:
            out.remote[key] = policy.separate(local)
        else:
            before = policy.separate(base[key]) if base.get(key) else None
            merged = compare(before, policy.separate(local), policy.separate(cloud), key, out.conflicts)
            if merged:
                out.local[key] = policy.separate(merged, local)
                out.remote[key] = policy.separate(merged, cloud)
    validate(out.local)
    validate(out.remote)
    return out
