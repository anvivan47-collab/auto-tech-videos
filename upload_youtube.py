import glob, json, os, sys
from pathlib import Path
import requests

def latest_video():
    files = sorted(glob.glob("output/*.mp4"))
    if not files:
        sys.exit("Khong tim thay file MP4 trong thu muc output/")
    return Path(files[-1])

def load_meta(video_path):
    script_path = Path("scripts") / f"{video_path.stem}.json"
    data = json.loads(script_path.read_text(encoding="utf-8")) if script_path.exists() else {}
    raw_title = data.get("youtube_title") or data.get("title") or f"Meo cong nghe ngay {video_path.stem}"
    title = str(raw_title).replace("<", "").replace(">", "").strip()
    if "#shorts" not in title.lower() and len(title) <= 92:
        title = f"{title} #Shorts"
    title = title[:100]
    desc = str(data.get("youtube_description") or data.get("caption") or data.get("description") or title)
    desc = desc.replace("<", "").replace(">", "").strip()[:4500]
    return title, desc

def get_access_token():
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["YOUTUBE_CLIENT_ID"],
        "client_secret": os.environ["YOUTUBE_CLIENT_SECRET"],
        "refresh_token": os.environ["YOUTUBE_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    }, timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]

def upload(video_path, title, desc, token):
    size = video_path.stat().st_size
    init = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": "video/mp4",
            "X-Upload-Content-Length": str(size),
        },
        json={
            "snippet": {"title": title, "description": desc, "categoryId": "28"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
        },
        timeout=30,
    )
    init.raise_for_status()
    upload_url = init.headers["Location"]
    with video_path.open("rb") as f:
        put = requests.put(upload_url, data=f, headers={
            "Content-Type": "video/mp4",
            "Content-Length": str(size),
        }, timeout=300)
    put.raise_for_status()
    vid = put.json()["id"]
    print(f"DA DANG THANH CONG: https://www.youtube.com/shorts/{vid}")

if __name__ == "__main__":
    vp = latest_video()
    t, d = load_meta(vp)
    upload(vp, t, d, get_access_token())
