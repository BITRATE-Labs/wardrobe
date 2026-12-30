"""Small in-memory VRDex with the same version and page boundaries as the API."""

from copy import deepcopy
from wardrobe import merge, remote


class Cloud:
    def __init__(self, account="user1"):
        self.account = account
        self.version = self.layout = 0
        self.rows = {}
        self.changed = {}
        self.calls = []
        self.after = None

    def request(self, body, write=False):
        body = deepcopy(body)
        self.calls.append(body)
        if "since" in body:
            return self.head(body["since"])
        if body["version"] != self.version:
            raise remote.failure(409)
        if not write:
            assert 0 < len(body["keys"]) <= 40
            rows = [self.rows[k] for k in body["keys"]]
            if body["kind"] == "covers":
                rows = [dict(key=r["key"], cover=r["cover"]) for r in rows]
            return dict(version=self.version, rows=deepcopy(rows))
        assert self.account == body["account"]
        assert len(body["items"]) <= 48
        self.version += 1
        for item in body["items"]:
            self.changed[item["key"]] = self.version
            self.rows[item["key"]] = item
        if "groups" in body:
            self.layout += 1
            assert set(k for k, v in self.rows.items() if merge.group(v)) <= {g["key"] for g in body["groups"]}
            for row in body["groups"]:
                key = row["key"]
                self.rows[key] = dict(cover=self.rows.get(key, {}).get("cover", "")) | row
        merge.validate(self.rows)
        if self.after:
            operation, self.after = self.after, None
            operation()
        return dict(version=self.version)

    def head(self, since):
        result = dict(version=self.version, account=self.account)
        if since == self.version:
            return result
        result["layout"] = self.layout
        result["keys"] = [k for k, v in self.rows.items() if not merge.group(v)]
        result["changed"] = [k for k in result["keys"] if self.changed[k] > since]
        result["groups"] = [{k: v for k, v in row.items() if k != "cover"}
                            for row in self.rows.values() if merge.group(row)]
        return deepcopy(result)

    def edit(self, entry):
        self.request(dict(version=self.version, account=self.account, items=[entry]), True)
