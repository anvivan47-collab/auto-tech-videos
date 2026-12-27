import glob, json, os, re, sys, urllib.parse
from pathlib import Path
import requests
from moviepy.editor import AudioFileClip, ImageClip, concatenate_videoclips
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
TMP, OUT = Path("tmp_render"), Path("output")
TMP.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True)
COLORS = [((18,52,96),(34,139,198)), ((22,68,58),(38,152,118)), ((66,36,92),(124,58,186)), ((88,42,24),(194,88,36))]

def pick(d, keys):
    for k in keys:
        if d.get(k): return str(d[k]).strip()
    for v in d.values():
        if isinstance(v, str) and len(v.strip()) > 5: return v.strip()
    return ""

def main():
    files = sorted(glob.glob("scripts/*.json"))
    if not files: sys.exit("Khong co file JSON")
    sp = Path(files[-1]); data = json.loads(sp.read_text(encoding="utf-8"))
    title = pick(data, ["youtube_title","title","topic","heading"]) or f"Mẹo hay {sp.stem}"
    scenes = []
    if isinstance(data.get("scenes"), list):
        for s in data["scenes"]:
            if isinstance(s, dict):
                nar = pick(s, ["narration","voiceover","voice","text","content","script","line","body"])
                sub = pick(s, ["subtitle","caption","text","narration","voice"]) or nar
                if nar: scenes.append((nar, sub))
    if not scenes:
        raw = pick(data, ["script","narration","voiceover","voice","text","content","body","caption"]) or title
        scenes = [(c, c) for c in split_text(raw, 135)[:6]]
    clips = []
    for i, (nar, sub) in enumerate(scenes):
        ac = AudioFileClip(str(make_tts(nar, TMP / f"a_{i}.mp3")))
        vc = ImageClip(str(make_img(i, len(scenes), title, sub))).set_duration(max(2.0, ac.duration+0.2)).set_audio(ac)
        clips.append(vc.crossfadein(0.2) if i > 0 else vc)
    out_mp4 = OUT / f"{sp.stem}.mp4"
    concatenate_videoclips(clips, method="compose").write_videofile(str(out_mp4), fps=24, codec="libx264", audio_codec="aac", ffmpeg_params=["-pix_fmt","yuv420p","-movflags","+faststart"])
    print("OK:", out_mp4)

if __name__ == "__main__":
    main()
