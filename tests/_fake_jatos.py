"""測試用的假 JATOS 伺服器：以 monkeypatch 取代 httpx.get/post/patch/delete。

覆蓋語意依 JATOS 原始碼（3.9.5／3.10.2）與本機 3.11.2 實機結果建模
（見 openspec/changes/fix-jatos-inplace-update/design.md）：
- 同 uuid 匯入 → 就地覆蓋、保留 id、results、batches；
- study 屬性全部改寫為 jzip 值（jzip 未帶的欄位 → null／false）；
- component 以 uuid 配對：配對到者更新 comments／reloadable／componentInput；
  配對不到者新建（active），上傳中缺席的舊 component 轉 inactive；
- assets（orig.osexp、pool）整份替換。
"""
import io
import json
import zipfile
from urllib.parse import urlparse

import httpx

BASE = "http://127.0.0.1:9000"

STUDY_PROP_KEYS = ("endRedirectUrl", "studyEntryMsg", "studyInput", "comments",
                   "linearStudy", "allowPreview", "groupStudy")


class Resp:
    def __init__(self, status=200, body=None, text=None):
        self.status_code = status
        self._body = body
        self.text = text if text is not None else (json.dumps(body) if body is not None else "")
        self.content = self.text.encode("utf-8")
        self.headers = {"content-type": "application/json" if body is not None else "text/plain"}

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(f"HTTP {self.status_code}", request=None, response=self)


class FakeJatos:
    def __init__(self):
        self.studies = {}          # id -> study dict
        self.results = {}          # study uuid -> list of states
        self.log = []              # (method, path, params, json)
        self.next_id = 100
        self.fail = set()          # 'meta' | 'orig' | 'structure' | 'study_patch' | 'component_patch' | 'props'
        self.ignore_jas = set()    # 模擬 JATOS 不從 .jas 讀取的欄位（study 與 component 共用名稱集合）
        self.import_body = None    # 設定後，匯入成功時改回這個 body（模擬不帶 id 的回應）
        self.hide_from_list = False  # 模擬匯入後 studies/properties 查不到

    # ── 伺服器狀態建構 ─────────────────────────────────────
    def add_study(self, uuid, *, title="existing", components=None, orig=None, pool=(),
                  results=(), locked=False, **props):
        sid = self._nid()
        study = {"id": sid, "uuid": uuid, "title": title, "description": "",
                 "endRedirectUrl": None, "studyEntryMsg": None, "studyInput": None,
                 "comments": "OSWeb JZIP Format v1", "linearStudy": False,
                 "allowPreview": False, "groupStudy": False,
                 "locked": locked, "components": [], "orig": orig,
                 # pool：檔名清單（大小預設 100 bytes）或 {檔名: 大小}
                 "pool": dict(pool) if isinstance(pool, dict) else {n: 100 for n in pool},
                 # assets：{相對路徑: 大小}；有值時 assets/structure 回這份（任何腳本類型的 study）
                 "assets": None, "dirName": None, "batches": []}
        study.update(props)
        for c in (components or []):
            study["components"].append({"id": self._nid(), "uuid": c["uuid"],
                                        "title": c.get("title"),
                                        "active": c.get("active", True),
                                        "comments": c.get("comments"),
                                        "reloadable": c.get("reloadable", False),
                                        "componentInput": c.get("componentInput")})
        self.studies[sid] = study
        self.results[uuid] = list(results)
        return study

    def study_by_uuid(self, uuid):
        return next((s for s in self.studies.values() if s["uuid"] == uuid), None)

    def _nid(self):
        self.next_id += 1
        return self.next_id

    # ── httpx 替身 ─────────────────────────────────────────
    def install(self, monkeypatch):
        monkeypatch.setattr(httpx, "get", self.get)
        monkeypatch.setattr(httpx, "post", self.post)
        monkeypatch.setattr(httpx, "patch", self.patch)
        monkeypatch.setattr(httpx, "delete", self.delete)
        return self

    def methods(self):
        return [m for m, *_ in self.log]

    def get(self, url, params=None, **k):
        path = urlparse(url).path
        self.log.append(("GET", path, params, None))
        parts = path.strip("/").split("/")
        if path == "/jatos/api/v1/studies/properties":
            if "list" in self.fail:
                return Resp(500, body={"error": "boom"})
            return Resp(body={"apiVersion": "1.1.0",
                              "data": [] if self.hide_from_list else
                                      [{"id": s["id"], "uuid": s["uuid"], "title": s["title"],
                                        "locked": s["locked"], "dirName": s.get("dirName"),
                                        "components": [{"id": c["id"], "uuid": c["uuid"]}
                                                       for c in s["components"]],
                                        "batches": [dict(b) for b in s.get("batches", [])]}
                                       for s in self.studies.values()]})
        if path == "/jatos/api/v1/results/metadata":
            if "meta" in self.fail:
                return Resp(500, body={"error": "boom"})
            suuid = (params or {}).get("studyUuid")
            if "meta_shape" in self.fail:
                return Resp(body={"apiVersion": "1.1.0", "data": [{"studyUuid": suuid}]})
            # 一筆結果可寫成 state 字串，或 (state, [component id, ...])
            rows = []
            for st in self.results.get(suuid, []):
                state, cids = (st, []) if isinstance(st, str) else st
                rows.append({"studyState": state,
                             "componentResults": [{"id": 9000 + i, "componentId": c}
                                                  for i, c in enumerate(cids)]})
            return Resp(body={"apiVersion": "1.1.0", "data": [{"studyUuid": suuid, "studyResults": rows}]})
        if path == "/jatos/api/v1/admin/token":
            return Resp(body={"data": {"roles": ["USER"]}})
        if len(parts) >= 6 and parts[3] == "studies":
            sid = int(parts[4])
            s = self.studies.get(sid)
            if s is None:
                return Resp(404, body={"error": "not found"})
            tail = "/".join(parts[5:])
            if tail == "properties":
                if "props" in self.fail:
                    return Resp(500, body={"error": "boom"})
                body = {k: s[k] for k in ("id", "uuid", "title", "locked", *STUDY_PROP_KEYS)}
                body["dirName"] = s.get("dirName")
                body["components"] = [dict(c) for c in s["components"]]
                return Resp(body={"apiVersion": "1.1.0", "data": body})
            if tail == "assets/orig.osexp":
                if "orig" in self.fail or s["orig"] is None:
                    return Resp(404, text="not found")
                return Resp(text=s["orig"])
            if tail == "assets/structure":
                if "structure" in self.fail:
                    return Resp(500, body={"error": "boom"})
                if s.get("assets") is not None:
                    files = [{"path": n, "type": "file", "size": size} for n, size in s["assets"].items()]
                    return Resp(body={"apiVersion": "1.1.0", "data": files})
                files = [{"path": f"pool/{n}", "type": "file", "size": size} for n, size in s["pool"].items()]
                files.append({"path": "orig.osexp", "type": "file"})
                return Resp(body={"apiVersion": "1.1.0", "data": files})
            if tail == "studyCodes":
                return Resp(body={"apiVersion": "1.1.0", "data": ["CODE123"]})
        return Resp(404, body={"error": f"unrouted GET {path}"})

    def post(self, url, params=None, files=None, **k):
        path = urlparse(url).path
        self.log.append(("POST", path, params, None))
        if path != "/jatos/api/v1/study":
            return Resp(404, body={"error": f"unrouted POST {path}"})
        if "import" in self.fail:
            return Resp(500, body={"code": "IO_ERROR", "message": "cross-device rename failed"})
        if "import403" in self.fail:  # uuid owned by a study the token's user cannot see
            return Resp(403, body={"message": "An component of the imported study has the "
                                              "same UUID as an existing component."})
        data = files["study"][1].read()
        resp = self._import(data)
        if self.import_body is not None:
            resp._body = self.import_body
        return resp

    def patch(self, url, json=None, content=None, **k):
        path = urlparse(url).path
        payload = json if json is not None else __import__("json").loads(content)
        self.log.append(("PATCH", path, None, payload))
        parts = path.strip("/").split("/")
        if parts[3] == "studies" and parts[-1] == "properties":
            if "study_patch" in self.fail:
                return Resp(500, body={"error": "boom"})
            s = self.studies[int(parts[4])]
            s.update(payload)
            return Resp(body={"data": {k: s[k] for k in ("id", *STUDY_PROP_KEYS)}})
        if parts[3] == "components":
            if "component_patch" in self.fail:
                return Resp(500, body={"error": "boom"})
            cid = int(parts[4])
            for s in self.studies.values():
                for c in s["components"]:
                    if c["id"] == cid:
                        c.update(payload)
                        return Resp(body={"data": dict(c)})
        return Resp(404, body={"error": f"unrouted PATCH {path}"})

    def delete(self, url, **k):
        path = urlparse(url).path
        self.log.append(("DELETE", path, None, None))
        if "delete" in self.fail:
            return Resp(500, body={"error": "boom"})
        parts = path.strip("/").split("/")
        if parts[3] == "studies" and len(parts) == 5:
            if self.studies.pop(int(parts[4]), None) is None:
                return Resp(404, body={"error": "not found"})
        elif parts[3] == "components" and len(parts) == 5:
            cid = int(parts[4])
            for s in self.studies.values():
                s["components"] = [c for c in s["components"] if c["id"] != cid]
        return Resp(200, body={"data": "deleted"})

    # ── 匯入語意 ───────────────────────────────────────────
    def _import(self, data):
        zf = zipfile.ZipFile(io.BytesIO(data))
        names = zf.namelist()
        jas_name = next(n for n in names if n.endswith(".jas") and "/" not in n)
        info = json.loads(zf.read(jas_name))["data"]
        uuid = info["uuid"]
        base = info["dirName"]
        orig = zf.read(f"{base}/orig.osexp").decode("utf-8") if f"{base}/orig.osexp" in names else None
        pool = {n.split("/pool/", 1)[1]: len(zf.read(n)) for n in names if "/pool/" in n}
        s = self.study_by_uuid(uuid)
        created = s is None
        if created:
            # JATOS：component uuid 已屬於別的 study → 403（checkForExistingComponents）
            for uc in info["componentList"]:
                for other in self.studies.values():
                    if any(c["uuid"] == uc.get("uuid") for c in other["components"]):
                        return Resp(403, body={"message": "An component of the imported study has the "
                                                          "same UUID as an existing component."})
            s = self.add_study(uuid)
            # 資產目錄名稱已被使用 → 自動加後綴（findNonExistingStudyAssetsDirName）
            taken = {o.get("dirName") for o in self.studies.values() if o is not s}
            name, n = base, 2
            while name in taken:
                name, n = f"{base}_{n}", n + 1
            s["dirName"] = name
            s["batches"] = [{"id": self._nid(), "uuid": b.get("uuid")}
                            for b in info.get("batchList") or [] if isinstance(b, dict)]
        # study 屬性全部改寫為 jzip 值
        s["title"] = info.get("title")
        s["description"] = info.get("description")
        for key in STUDY_PROP_KEYS:
            default = False if key in ("linearStudy", "allowPreview", "groupStudy") else None
            s[key] = default if key in self.ignore_jas else info.get(key, default)
        # component 以 uuid 配對
        uploaded = info["componentList"]
        current = list(s["components"])
        new_list = []
        for uc in uploaded:
            match = next((c for c in current if uc.get("uuid") and c["uuid"] == uc.get("uuid")), None)
            if match is None:
                match = {"id": self._nid(), "uuid": uc.get("uuid") or f"random-{self.next_id}"}
            else:
                current.remove(match)
            match.update({"title": uc.get("title"), "active": uc.get("active", True),
                          "comments": None if "comments" in self.ignore_jas else uc.get("comments"),
                          "reloadable": False if "reloadable" in self.ignore_jas else uc.get("reloadable", False),
                          "componentInput": uc.get("componentInput")})
            new_list.append(match)
        for leftover in current:
            leftover["active"] = False
            new_list.append(leftover)
        s["components"] = new_list
        s["orig"] = orig
        s["pool"] = pool
        s["assets"] = {n[len(base) + 1:]: len(zf.read(n)) for n in names
                       if n.startswith(base + "/") and not n.endswith("/")}
        return Resp(201 if created else 200,
                    body={"apiVersion": "1.1.0", "data": {"id": s["id"], "uuid": uuid, "title": s["title"]}})
