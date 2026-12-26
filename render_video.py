import asyncio, base64, glob, json, os, re, sys, time, urllib.parse, wave
from pathlib import Path
import edge_tts, requests
from moviepy.editor import AudioFileClip, ImageClip, concatenate_videoclips
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
TMP, OUT = Path("tmp_render"), Path("output")
TMP.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=True)

PALETTES = [
    ((18, 52, 96), (34, 139, 198), (14, 165, 233)),
    ((22, 68, 58), (38, 152, 118), (16, 185, 129)),
    ((66, 36, 92), (124, 58, 186), (168, 85, 247)),
    ((88, 42, 24), (194, 88, 36), (249, 115, 22)),
    ((28, 44, 82), (79, 70, 229), (99, 102, 241)),
]

def load_font(size):
    return ImageFont.truetype(FONT_BOLD, size) if os.path.exists(FONT_BOLD) else ImageFont.load_default()

def latest_script():
    files = sorted(glob.glob("scripts/*.json"))
    if not files:
        sys.exit("Khong tim thay file JSON trong scripts/")
    return Path(files[-1])

def split_sentences(text, max_chars=135):
    parts = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text.strip()) if s.strip()]
    chunks, cur = [], ""
    for s in parts:
        if cur and len(cur) + len(s) + 1 > max_chars:
            chunks.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        chunks.append(cur)
    return chunks or [text.strip()]

def parse_scenes(data, stem):
    title = str(data.get("youtube_title") or data.get("title") or data.get("topic") or f"Mẹo công nghệ {stem}").strip()
    if isinstance(data.get("scenes"), list) and data["scenes"]:
        out = []
        for s in data["scenes"]:
            if isinstance(s, dict):
                nar = str(s.get("narration") or s.get("voiceover") or s.get("text") or "").strip()
                if nar:
                    out.append({"narration": nar, "subtitle": str(s.get("subtitle") or nar).strip()})
        if out:
            return title, out
    raw = str(data.get("script") or data.get("narration") or data.get("voiceover") or data.get("text") or data.get("content") or "").strip()
    if not raw and isinstance(data.get("segments"), list):
        raw = " ".join(str(x.get("text") or x.get("narration") or "") for x in data["segments"] if isinstance(x, dict)).strip()
    chunks = split_sentences(raw or title)[:6]
    return title, [{"narration": c, "subtitle": c} for c in chunks]

def tts_gemini(text, out_wav):
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return False
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent?key={key}"
    payload = {
        "contents": [{"parts": [{"text": f"Đọc giọng Việt ấm áp, rõ ràng, chậm vừa phải: {text}"}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Kore"}}},
        },
    }
    try:
        r = requests.post(url, json=payload, timeout=45)
        r.raise_for_status()
        pcm = base64.b64decode(r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
        with wave.open(str(out_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(pcm)
        return out_wav.exists() and out_wav.stat().st_size > 1000
    except Exception as e:
        print(f"Gemini TTS bo qua: {e}")
        return False

async def _edge_save(text, voice, out_mp3):
    await edge_tts.Communicate(text, voice=voice, rate="-5%").save(str(out_mp3))

def tts_edge(text, out_mp3):
    for voice in ("vi-VN-NamMinhNeural", "vi-VN-HoaiMyNeural"):
        try:
            asyncio.run(_edge_save(text, voice, out_mp3))
            if out_mp3.exists() and out_mp3.stat().st_size > 1000:
                return True
        except Exception as e:
            print(f"edge-tts ({voice}) loi: {e}")
            time.sleep(1.5)
    return False

def tts_google_fallback(text, out_mp3):
    chunks = split_sentences(text, max_chars=160)
    with out_mp3.open("wb") as f:
        for ch in chunks:
            q = urllib.parse.quote(ch)
            r = requests.get(
                f"https://translate.google.com/translate_tts?ie=UTF-8&tl=vi&client=tw-ob&q={q}",
                headers={"User-Agent": "Mozilla/5.0"}, timeout=20,
            )
            r.raise_for_status()
            f.write(r.content)
    return out_mp3.exists() and out_mp3.stat().st_size > 1000

def make_audio(text, idx):
    wav = TMP / f"a_{idx}.wav"
    if tts_gemini(text, wav):
        return wav
    mp3 = TMP / f"a_{idx}.mp3"
    if tts_edge(text, mp3):
        return mp3
    tts_google_fallback(text, mp3)
    return mp3

def wrap_lines(draw, text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        if draw.textbbox((0, 0), test, font=font)[2] <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines

def render_frame(idx, total, title, subtitle):
    c1, c2, acc = PALETTES[idx % len(PALETTES)]
    img = Image.new("RGB", (W, H), c1)
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(c1[0]*(1-t)+c2[0]*t), int(c1[1]*(1-t)+c2[1]*t), int(c1[2]*(1-t)+c2[2]*t)))
    # Top badge
    f_badge = load_font(38)
    badge = f"BƯỚC {idx + 1}/{total}" if total > 1 else "MẸO HAY HÔM NAY"
    bw = d.textbbox((0, 0), badge, font=f_badge)[2]
    d.rounded_rectangle([60, 88, 60 + bw + 64, 166], radius=34, fill=acc)
    d.text((92, 105), badge, font=f_badge, fill=(255, 255, 255))
    # Title
    f_title = load_font(48)
    ty = 200
    for ln in wrap_lines(d, title.upper(), f_title, W - 120)[:3]:
        d.text((62, ty + 3), ln, font=f_title, fill=(0, 0, 0))
        d.text((60, ty), ln, font=f_title, fill=(235, 246, 255))
        ty += 62
    # Phone mockup + red highlight + pointing arrow
    px1, py1, px2, py2 = 290, 440, 790, 1050
    d.rounded_rectangle([px1-10, py1-10, px2+10, py2+10], radius=56, fill=(15, 23, 42), outline=(148, 163, 184), width=5)
    d.rounded_rectangle([px1+12, py1+22, px2-12, py2-22], radius=36, fill=(241, 245, 249))
    d.rounded_rectangle([465, py1+34, 615, py1+52], radius=9, fill=(15, 23, 42))
    active_row = idx % 3
    for r in range(3):
        ry = py1 + 100 + r * 145
        fill_c = (254, 226, 226) if r == active_row else (226, 232, 240)
        out_c = (239, 68, 68) if r == active_row else (203, 213, 225)
        d.rounded_rectangle([px1+44, ry, px2-44, ry+108], radius=22, fill=fill_c, outline=out_c, width=6 if r == active_row else 2)
        d.ellipse([px1+68, ry+24, px1+128, ry+84], fill=(239, 68, 68) if r == active_row else acc)
        d.rounded_rectangle([px1+150, ry+30, px2-84, ry+54], radius=10, fill=(30, 41, 59) if r == active_row else (100, 116, 139))
        d.rounded_rectangle([px1+150, ry+66, px2-145, ry+86], radius=8, fill=(100, 116, 139) if r == active_row else (148, 163, 184))
    # Big red arrow pointing at active row
    ay = py1 + 100 + active_row * 145 + 54
    d.line([(px2 + 120, ay - 26), (px2 - 12, ay)], fill=(239, 68, 68), width=16)
    d.polygon([(px2 - 28, ay + 2), (px2 + 18, ay - 24), (px2 + 24, ay + 22)], fill=(239, 68, 68))
    d.ellipse([px2 - 80, ay - 44, px2 - 8, ay + 28], outline=(239, 68, 68), width=9)
    # Subtitle box
    f_sub = load_font(52)
    s_lines = wrap_lines(d, subtitle, f_sub, W - 150)[:4]
    sy = 1280 - (len(s_lines) * 74) // 2
    for ln in s_lines:
        lw = d.textbbox((0, 0), ln, font=f_sub)[2]
        x = (W - lw) // 2
        for ox, oy in [(-3,-3),(3,-3),(-3,3),(3,3),(0,4)]:
            d.text((x + ox, sy + oy), ln, font=f_sub, fill=(0, 0, 0))
        d.text((x, sy), ln, font=f_sub, fill=(255, 255, 255))
        sy += 74
    # Safe watermark above YouTube Shorts UI
    f_wm = load_font(34)
    wm = "@DucAnTech  |  Mẹo hay dễ làm mỗi ngày"
    ww = d.textbbox((0, 0), wm, font=f_wm)[2]
    d.text(((W - ww) // 2, 1515), wm, font=f_wm, fill=(226, 240, 255))
    fp = TMP / f"f_{idx}.png"
    img.save(fp)
    return fp

def main():
    sp = latest_script()
    data = json.loads(sp.read_text(encoding="utf-8"))
    title, scenes = parse_scenes(data, sp.stem)
    clips = []
    for i, sc in enumerate(scenes):
        audio_p = make_audio(sc["narration"], i)
        img_p = render_frame(i, len(scenes), title, sc["subtitle"])
        ac = AudioFileClip(str(audio_p))
        vc = ImageClip(str(img_p)).set_duration(max(2.2, ac.duration + 0.25)).set_audio(ac)
        if i > 0:
            vc = vc.crossfadein(0.25)
        clips.append(vc)
    final = concatenate_videoclips(clips, method="compose")
    out_mp4 = OUT / f"{sp.stem}.mp4"
    final.write_videofile(
        str(out_mp4), fps=24, codec="libx264", audio_codec="aac",
        ffmpeg_params=["-pix_fmt", "yuv420p", "-movflags", "+faststart"],
    )
    print(f"DA XUAT VIDEO: {out_mp4}")

if __name__ == "__main__":
    main()
