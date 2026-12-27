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

def fnt(s): return ImageFont.truetype(FONT, s) if os.path.exists(FONT) else ImageFont.load_default()

def split_text(t, n=140):
    res, cur = [], ""
    for s in [x.strip() for x in re.split(r"(?<=[.!?…])\s+", t.strip()) if x.strip()]:
        if cur and len(cur)+len(s)+1 > n: res.append(cur); cur = s
        else: cur = f"{cur} {s}".strip()
    if cur: res.append(cur)
    return res or [t.strip()]

def wrap(d, t, f, mw):
    lines, cur = [], ""
    for w in t.split():
        z = f"{cur} {w}".strip()
        if d.textbbox((0,0), z, font=f)[2] <= mw: cur = z
        else:
            if cur: lines.append(cur)
            cur = w
    if cur: lines.append(cur)
    return lines

def pick(d, keys):
    for k in keys:
        if d.get(k): return str(d[k]).strip()
    for v in d.values():
        if isinstance(v, str) and len(v.strip()) > 5: return v.strip()
    return ""

def make_tts(text, out_mp3):
    with out_mp3.open("wb") as fp:
        for ch in split_text(text, 150):
            url = f"https://translate.google.com/translate_tts?ie=UTF-8&tl=vi&client=tw-ob&q={urllib.parse.quote(ch)}"
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=25)
            r.raise_for_status()
            fp.write(r.content)
    return out_mp3

def make_img(i, total, title, sub):
    c1, c2 = COLORS[i % len(COLORS)]
    img = Image.new("RGB", (W, H), c1); d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0,y),(W,y)], fill=tuple(int(c1[k]*(1-t)+c2[k]*t) for k in range(3)))
    fb = fnt(38); badge = f"BƯỚC {i+1}/{total}"
    bw = d.textbbox((0,0), badge, font=fb)[2]
    d.rounded_rectangle([60,88,60+bw+64,166], radius=34, fill=(14,165,233))
    d.text((92,105), badge, font=fb, fill=(255,255,255))
    ft = fnt(48); ty = 200
    for ln in wrap(d, title.upper(), ft, W-120)[:3]:
        d.text((62,ty+3), ln, font=ft, fill=(0,0,0)); d.text((60,ty), ln, font=ft, fill=(235,246,255)); ty += 62
    px1, py1, px2, py2 = 290, 440, 790, 1050
    d.rounded_rectangle([px1-10,py1-10,px2+10,py2+10], radius=56, fill=(15,23,42), outline=(148,163,184), width=5)
    d.rounded_rectangle([px1+12,py1+22,px2-12,py2-22], radius=36, fill=(241,245,249))
    row = i % 3
    for r in range(3):
        ry = py1 + 100 + r*145; hot = (r == row)
        d.rounded_rectangle([px1+44,ry,px2-44,ry+108], radius=22, fill=(254,226,226) if hot else (226,232,240), outline=(239,68,68) if hot else (203,213,225), width=6 if hot else 2)
        d.ellipse([px1+68,ry+24,px1+128,ry+84], fill=(239,68,68) if hot else (14,165,233))
        d.rounded_rectangle([px1+150,ry+30,px2-84,ry+54], radius=10, fill=(30,41,59) if hot else (100,116,139))
        d.rounded_rectangle([px1+150,ry+66,px2-145,ry+86], radius=8, fill=(100,116,139) if hot else (148,163,184))
    ay = py1 + 100 + row*145 + 54
    d.line([(px2+120,ay-26),(px2-12,ay)], fill=(239,68,68), width=16)
    d.polygon([(px2-28,ay+2),(px2+18,ay-24),(px2+24,ay+22)], fill=(239,68,68))
    d.ellipse([px2-80,ay-44,px2-8,ay+28], outline=(239,68,68), width=9)
    fs = fnt(52); sl = wrap(d, sub, fs, W-150)[:4]; sy = 1280 - (len(sl)*74)//2
    for ln in sl:
        x = (W - d.textbbox((0,0), ln, font=fs)[2]) // 2
        for ox, oy in [(-3,-3),(3,-3),(-3,3),(3,3),(0,4)]: d.text((x+ox,sy+oy), ln, font=fs, fill=(0,0,0))
        d.text((x,sy), ln, font=fs, fill=(255,255,255)); sy += 74
    fw = fnt(34); wm = "@DucAnTech  |  Mẹo hay mỗi ngày"
    d.text(((W-d.textbbox((0,0),wm,font=fw)[2])//2, 1515), wm, font=fw, fill=(226,240,255))
    fp = TMP / f"f_{i}.png"; img.save(fp); return fp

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
