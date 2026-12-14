"""Shared helpers: a minimal valid study source directory built in tmp_path."""
import json

STUDY_UUID = "5f0e7c1e-3a7b-4c49-9a52-6f1d2b2c7a10"
COMP_UUID_A = "0b1f6c2d-1111-4c49-9a52-6f1d2b2c7a10"
COMP_UUID_B = "0b1f6c2d-2222-4c49-9a52-6f1d2b2c7a10"

WIRED_HTML = """<!DOCTYPE html><html><head><script src="jatos.js"></script></head>
<body><script>
jatos.onLoad(function () {
  var data = {rt: 412, build: jatos.studyInput.jatos_mcp_build_id};
  jatos.submitResultData(data).then(function () { jatos.endStudy(); });
});
</script></body></html>
"""


def make_source(root, *, data=None, files=None, jas_name="study.jas", dir_name=None):
    """A minimal valid study source directory; ``data`` keys override the JAS data."""
    root.mkdir(parents=True, exist_ok=True)
    d = {
        "uuid": STUDY_UUID,
        "title": "Minimal study",
        "description": "",
        "groupStudy": False,
        "dirName": "minimal",
        "comments": None,
        "studyInput": None,
        "componentList": [
            {"uuid": COMP_UUID_A, "title": "Task", "htmlFilePath": "index.html",
             "reloadable": False, "active": True, "componentInput": None},
        ],
        "batchList": [{"title": "Default", "active": True,
                       "allowedWorkerTypes": ["GeneralMultiple", "PersonalSingle"]}],
    }
    d.update(data or {})
    (root / jas_name).write_text(json.dumps({"version": "3", "data": d}), "utf-8")
    assets = root / (dir_name or d["dirName"])
    assets.mkdir(exist_ok=True)
    for rel, text in (files if files is not None else {"index.html": WIRED_HTML}).items():
        p = assets / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, "utf-8")
    return root
