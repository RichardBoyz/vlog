# /// script
# requires-python = ">=3.12"
# dependencies = ["google-api-python-client", "google-auth-oauthlib"]
# ///
"""YouTube long-form Vlog uploader via Data API v3 (with thumbnail + multi-language SRT captions).

Usage:
  python upload.py auth
  python upload.py upload episodes/<ep> [--privacy private|unlisted|public] [--publish-at RFC3339]
  python upload.py captions episodes/<ep> [--replace]
  python upload.py details episodes/<ep>
  python upload.py thumbnail episodes/<ep>
"""
import argparse
import json
import sys
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SECRETS = Path(__file__).resolve().parents[4] / ".secrets"
CLIENT = SECRETS / "client_secret.json"
TOKEN = SECRETS / "token.json"
CHANNEL = SECRETS / "channel.json"

# youtube.force-ssl is required by YouTube Data API v3 for captions.insert/list/delete
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]

LANG_NAMES = {
    "zh-TW": "繁體中文",
    "zh-Hant": "繁體中文",
    "zh-CN": "简体中文",
    "en": "English",
    "ja": "日本語",
    "ko": "한국어",
    "es": "Español",
    "fr": "Français",
    "de": "Deutsch",
    "th": "ไทย",
    "vi": "Tiếng Việt",
}

CHUNK_SIZE = 10 * 1024 * 1024  # 10 MB resumable chunks for 10-20 min Vlogs


def credentials(interactive: bool):
    creds = Credentials.from_authorized_user_file(TOKEN, SCOPES) if TOKEN.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    elif not (creds and creds.valid):
        if not interactive:
            sys.exit("not logged in — run: python .claude/skills/youtube-upload/scripts/upload.py auth")
        if not CLIENT.exists():
            sys.exit(f"missing {CLIENT} — download OAuth Desktop client JSON from Google Cloud Console")
        creds = InstalledAppFlow.from_client_secrets_file(CLIENT, SCOPES).run_local_server(port=0)
    TOKEN.write_text(creds.to_json(), encoding="utf-8")
    return creds


def my_channel(yt) -> dict:
    items = yt.channels().list(part="snippet", mine=True).execute().get("items", [])
    if not items:
        sys.exit("this Google account has no YouTube channel")
    return {"id": items[0]["id"], "title": items[0]["snippet"]["title"]}


def verified_client():
    if not CHANNEL.exists():
        sys.exit(f"missing {CHANNEL} — run auth first to pin your Vlog channel")
    yt = build("youtube", "v3", credentials=credentials(False))
    pinned = json.loads(CHANNEL.read_text(encoding="utf-8-sig"))
    actual = my_channel(yt)
    if pinned["id"] != actual["id"]:
        sys.exit(
            f"channel mismatch: token is for {actual['title']} ({actual['id']}), "
            f"expected {pinned['title']} ({pinned['id']}) — re-run auth"
        )
    return yt, pinned


def cmd_auth() -> None:
    SECRETS.mkdir(exist_ok=True)
    yt = build("youtube", "v3", credentials=credentials(True))
    ch = my_channel(yt)
    CHANNEL.write_text(json.dumps(ch, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Pinned Vlog channel: {ch['title']} ({ch['id']})")
    print("Remember to record this channel URL/ID in channel.md.")


def find_thumbnail(ep: Path) -> Path | None:
    for name in ("thumbnail.jpg", "thumbnail.jpeg", "thumbnail.png", "thumbnail.webp"):
        p = ep / name
        if p.exists():
            return p
    return None


def upload_thumbnail_for(yt, video_id: str, ep: Path) -> str | None:
    thumb = find_thumbnail(ep)
    if not thumb:
        return None
    yt.thumbnails().set(
        videoId=video_id,
        media_body=MediaFileUpload(str(thumb)),
    ).execute()
    print(f"Thumbnail uploaded: {thumb.name}")
    return thumb.name


def upload_captions_for(yt, video_id: str, ep: Path, replace: bool = False) -> list[dict]:
    sub_dir = ep / "subtitles"
    if not sub_dir.is_dir():
        return []
    srt_files = sorted(sub_dir.glob("*.srt"), key=lambda p: (0 if p.stem == "zh-TW" else 1, p.stem))
    if not srt_files:
        return []

    existing = {}
    if replace:
        res = yt.captions().list(part="snippet", videoId=video_id).execute()
        for item in res.get("items", []):
            existing[item["snippet"]["language"]] = item["id"]

    uploaded = []
    for srt in srt_files:
        lang = srt.stem
        if replace and lang in existing:
            yt.captions().delete(id=existing[lang]).execute()
            print(f"Removed existing caption track: {lang} ({existing[lang]})")
        body = {
            "snippet": {
                "videoId": video_id,
                "language": lang,
                "name": LANG_NAMES.get(lang, lang),
                "isDraft": False,
            }
        }
        resp = yt.captions().insert(
            part="snippet",
            body=body,
            media_body=MediaFileUpload(str(srt), mimetype="application/x-subrip"),
            sync=False,
        ).execute()
        uploaded.append({"language": lang, "id": resp["id"], "file": srt.name})
        print(f"Caption uploaded: {srt.name} ({lang}) -> {resp['id']}")
    return uploaded


def listing(meta: dict) -> dict:
    """The title, description and tags, with a version for every subtitle language."""
    default = meta.get("defaultLanguage", "zh-TW")
    others = meta.get("localizations", {})
    missing = [
        lang for lang in meta.get("subtitleLanguages", [])
        if lang != default and not all(others.get(lang, {}).get(k) for k in ("title", "description"))
    ]
    if missing:
        sys.exit(f"metadata.json has no title and description for {', '.join(missing)} — add them under localizations")
    return {
        "snippet": {
            "title": meta["title"][:100],
            "description": meta["description"],
            "tags": meta.get("tags", []),
            "categoryId": str(meta.get("categoryId", 22)),
            "defaultLanguage": default,
            "defaultAudioLanguage": meta.get("defaultAudioLanguage", "zh-TW"),
        },
        "localizations": {
            lang: {"title": x["title"][:100], "description": x["description"]} for lang, x in others.items()
        },
    }


def cmd_upload(ep: Path, privacy: str, publish_at: str | None, skip_captions: bool, skip_thumbnail: bool) -> None:
    upload_json = ep / "upload.json"
    if upload_json.exists():
        sys.exit(
            f"{upload_json} already exists — refusing to upload a duplicate video. "
            "Use 'captions' or 'thumbnail' subcommand to update assets."
        )
    meta_path = ep / "metadata.json"
    video_path = ep / "final.mp4"
    if not meta_path.exists():
        sys.exit(f"missing {meta_path}")
    if not video_path.exists():
        sys.exit(f"missing {video_path}")

    meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
    texts = listing(meta)
    yt, channel = verified_client()

    status = {
        "privacyStatus": "private" if publish_at else privacy,
        "selfDeclaredMadeForKids": False,
    }
    if publish_at:
        status["publishAt"] = publish_at
    if "containsSyntheticMedia" in meta:
        status["containsSyntheticMedia"] = meta["containsSyntheticMedia"]

    media = MediaFileUpload(str(video_path), chunksize=CHUNK_SIZE, resumable=True)
    req = yt.videos().insert(part="snippet,status,localizations", body={**texts, "status": status}, media_body=media)

    print(f"Uploading {video_path.name} ({video_path.stat().st_size / (1024 * 1024):.1f} MB) to {channel['title']}...")
    resp = None
    last_pct = -1
    while resp is None:
        prog, resp = req.next_chunk()
        if prog:
            pct = int(prog.progress() * 100)
            if pct >= last_pct + 5:
                print(f"  progress: {pct}%", flush=True)
                last_pct = pct

    video_id = resp["id"]
    url = f"https://www.youtube.com/watch?v={video_id}"
    record = {
        "id": video_id,
        "url": url,
        "channel": channel,
        "status": resp["status"],
        "thumbnail": None,
        "captions": [],
    }
    upload_json.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Video uploaded: {url} ({resp['status'].get('privacyStatus')} {resp['status'].get('publishAt', '')})")

    if not skip_thumbnail:
        record["thumbnail"] = upload_thumbnail_for(yt, video_id, ep)
    if not skip_captions:
        record["captions"] = upload_captions_for(yt, video_id, ep, replace=False)

    upload_json.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")


def load_uploaded_video_id(ep: Path) -> tuple[dict, Path]:
    upload_json = ep / "upload.json"
    if not upload_json.exists():
        sys.exit(f"missing {upload_json} — upload the video first")
    record = json.loads(upload_json.read_text(encoding="utf-8-sig"))
    if not record.get("id"):
        sys.exit(f"no video id in {upload_json}")
    return record, upload_json


def cmd_captions(ep: Path, replace: bool) -> None:
    record, upload_json = load_uploaded_video_id(ep)
    yt, _ = verified_client()
    uploaded = upload_captions_for(yt, record["id"], ep, replace=replace)
    if not uploaded:
        sys.exit(f"no *.srt files found in {ep / 'subtitles'}")
    record["captions"] = uploaded
    upload_json.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")


def cmd_details(ep: Path) -> None:
    record, _ = load_uploaded_video_id(ep)
    texts = listing(json.loads((ep / "metadata.json").read_text(encoding="utf-8-sig")))
    yt, _ = verified_client()
    live = yt.videos().list(part="localizations", id=record["id"]).execute().get("items", [])
    if not live:
        sys.exit(f"video {record['id']} is not on the channel any more")
    # the update replaces every language, so keep the ones added in YouTube Studio
    main_text = {k: texts["snippet"][k] for k in ("title", "description")}
    texts["localizations"] = {
        **live[0].get("localizations", {}), **texts["localizations"], texts["snippet"]["defaultLanguage"]: main_text,
    }
    yt.videos().update(part="snippet,localizations", body={"id": record["id"], **texts}).execute()
    print(f"Title and description updated: {record['url']} ({', '.join(texts['localizations'])})")


def cmd_thumbnail(ep: Path) -> None:
    record, upload_json = load_uploaded_video_id(ep)
    yt, _ = verified_client()
    name = upload_thumbnail_for(yt, record["id"], ep)
    if not name:
        sys.exit(f"no thumbnail.(jpg|jpeg|png|webp) found in {ep}")
    record["thumbnail"] = name
    upload_json.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("auth")

    u = sub.add_parser("upload")
    u.add_argument("episode", type=Path)
    u.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
    u.add_argument("--publish-at", help="RFC3339 time (e.g. 2026-12-10T20:00:00+08:00); forces private until then")
    u.add_argument("--skip-captions", action="store_true")
    u.add_argument("--skip-thumbnail", action="store_true")

    c = sub.add_parser("captions")
    c.add_argument("episode", type=Path)
    c.add_argument("--replace", action="store_true", help="Replace existing caption tracks of the same language")

    d = sub.add_parser("details", help="Update the title, description and tags of an uploaded video")
    d.add_argument("episode", type=Path)

    t = sub.add_parser("thumbnail")
    t.add_argument("episode", type=Path)

    a = p.parse_args()
    if a.cmd == "auth":
        cmd_auth()
    elif a.cmd == "upload":
        cmd_upload(a.episode, a.privacy, a.publish_at, a.skip_captions, a.skip_thumbnail)
    elif a.cmd == "captions":
        cmd_captions(a.episode, a.replace)
    elif a.cmd == "details":
        cmd_details(a.episode)
    elif a.cmd == "thumbnail":
        cmd_thumbnail(a.episode)


if __name__ == "__main__":
    main()
