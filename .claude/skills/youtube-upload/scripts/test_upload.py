# /// script
# requires-python = ">=3.12"
# dependencies = ["google-api-python-client", "google-auth-oauthlib"]
# ///
"""uv run test_upload.py (never connects to YouTube)"""
import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import upload

en = {"title": "Sea", "description": "By the sea"}
meta = {"title": "海", "description": "海邊", "subtitleLanguages": ["zh-TW", "en"], "localizations": {"en": en}}
assert upload.listing(meta)["localizations"] == {"en": en}

for broken in ({}, {"en": {"title": "Sea", "description": ""}}):
    try:
        upload.listing({**meta, "localizations": broken})
    except SystemExit as stop:
        assert "en" in str(stop)
    else:
        raise AssertionError("a subtitle language without its own title and description must stop the upload")

yt = MagicMock()
yt.videos().list().execute.return_value = {"items": [{"localizations": {
    "zh-TW": {"title": "old", "description": "old"}, "ja": {"title": "うみ", "description": "うみ"}}}]}
upload.verified_client = lambda: (yt, {})
with tempfile.TemporaryDirectory() as tmp:
    ep = Path(tmp)
    (ep / "upload.json").write_text(json.dumps({"id": "x", "url": "u"}), encoding="utf-8")
    (ep / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    upload.cmd_details(ep)
sent = yt.videos().update.call_args.kwargs["body"]
assert sent["id"] == "x" and sent["snippet"]["title"] == "海"
assert {k: v["title"] for k, v in sent["localizations"].items()} == {"zh-TW": "海", "ja": "うみ", "en": "Sea"}
print("OK")
