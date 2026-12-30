"""The desktop protocol is limited to a single HTTPS host and private catalog rows."""

from dataclasses import dataclass
import http.client
import json
import re

from . import model as m
from .merge import group, validate

HOST = "vrdex.net"
ENDPOINT = "/api/wardrobe/sync"


class SyncError(Exception):
    """Safe to display. Never include a server reply or a credential."""

    def __init__(self, message, retry=60):
        super().__init__(message)
        self.retry = retry


def check_token(value):
    m.require(isinstance(value, str) and re.fullmatch(r"vrdx_[0-9a-f]{24}\.[0-9a-f]{64}", value),
              "Connect Wardrobe again to continue.")
    return value


def failure(status):
    if status in (401, 403):
        return SyncError("Reconnect to the same VRDex account.", 0)
    if status == 409:
        return SyncError("The library changed. Checking both copies again.", 3)
    if status == 429:
        return SyncError("VRDex is busy. Sync will retry in a minute.", 65)
    if status == 413:
        return SyncError("Check the VRDex library size limits.", 300)
    if status == 400:
        return SyncError("VRDex could not accept these item details.", 300)
    return SyncError("VRDex is unavailable. Changes stay on this computer until sync resumes.")


class Client:
    def __init__(self, token):
        self.token = check_token(token)

    def request(self, body, write=False):
        raw = m.encode(body).encode()
        client = http.client.HTTPSConnection(HOST, timeout=20)
        try:
            client.request("PUT" if write else "POST", ENDPOINT, raw, {
                "Authorization": "Bearer " + self.token,
                "Content-Type": "application/json",
                "User-Agent": "WardrobeDesktop/1",
            })
            response = client.getresponse()
            if response.status != 200:
                raise failure(response.status)
            payload = response.read(2_400_001)
            if len(payload) > 2_400_000 or response.headers.get_content_type() != "application/json":
                raise SyncError("Unexpected reply from VRDex.")
            return json.loads(payload)
        except (http.client.HTTPException, ValueError, OSError):
            raise SyncError("Offline. Changes will sync when VRDex is reachable.") from None
        finally:
            client.close()


@dataclass
class Snapshot:
    account: str
    version: int
    layout: int
    records: dict


def batches(rows, count):
    rows = list(rows)
    for first in range(0, len(rows), count):
        yield rows[first:first + count]


def pages(client, version, kind, keys):
    for batch in batches(keys, 40):
        result = client.request(dict(version=version, kind=kind, keys=batch))
        m.require(result.get("version") == version and [r["key"] for r in result["rows"]] == batch,
                  "VRDex changed during download. Retry sync.")
        yield from result["rows"]


def account_head(client, account, since):
    result = client.request(dict(since=since))
    if result.get("account") != account:
        raise SyncError("Wrong VRDex account. Reconnect to the original account.", 0)
    m.require(type(result.get("version")) is int and result["version"] >= 0, "Invalid catalog version")
    return result


def fetch(client, previous):
    data = account_head(client, previous.account, previous.version)
    version = data["version"]
    if version == previous.version:
        return previous
    keys = [m.key(k) for k in m.array(data["keys"], 1024)]
    records = {k: previous.records[k] for k in keys if k in previous.records}
    changed = set(m.array(data["changed"], 1024))
    missing = [k for k in keys if k in changed or k not in records]
    for entry in pages(client, version, "items", missing):
        records[entry["key"]] = m.item(entry)
    groups = [m.group(g) for g in m.array(data["groups"], 120)]
    covers = {k: row["cover"] for k, row in previous.records.items() if group(row)}
    if data["layout"] != previous.layout or version < previous.version:
        pictures = pages(client, version, "covers", [g["key"] for g in groups])
        covers = {photo["key"]: m.photo(photo["cover"], 48000) for photo in pictures}
    for g in groups:
        records[g["key"]] = dict(g, cover=covers[g["key"]])
    m.require(len(records) == len(keys) + len(groups), "Duplicate keys in the VRDex library")
    validate(records)
    return Snapshot(previous.account, version, data["layout"], records)


def layouts(groups, previous):
    links = [{k: v for k, v in g.items() if k != "cover"} for g in groups]
    covers = [g for g in groups if g["cover"] != previous.get(g["key"], {}).get("cover", "")]
    if not covers:
        yield links
        return
    for batch in batches(covers, 16):
        updates = {g["key"]: g for g in batch}
        yield [updates.get(g["key"], g) for g in links]


def uploads(previous, records):
    entries = [entry for k, entry in records.items() if previous.get(k) != entry]
    groups = [row for row in records.values() if group(row)]
    m.require(len(groups) <= 120 and len(records) - len(groups) <= 1024, "VRDex library capacity reached")
    m.require(sum(len(x["groups"]) + len(x["items"]) for x in groups) <= 3000, "Too many VRDex outfit links")
    for batch in batches([item for item in entries if not group(item)], 42):
        yield {"items": batch}
    if any(group(row) for row in entries):
        for update in layouts(groups, previous):
            yield dict(groups=update, items=[])


def push(client, snapshot, records):
    version = snapshot.version
    layout = snapshot.layout
    for data in uploads(snapshot.records, records):
        response = client.request(dict(account=snapshot.account, version=version, **data), write=True)
        m.require(type(response.get("version")) is int and response["version"] > version,
                  "VRDex did not acknowledge the update")
        version = response["version"]
        if "groups" in data:
            layout += 1
    return Snapshot(snapshot.account, version, layout, records)
