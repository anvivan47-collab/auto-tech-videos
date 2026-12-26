import asyncio, base64, glob, io, json, os, re, sys, urllib.parse, wave
from pathlib import Path
import edge_tts, requests
from moviepy.editor import AudioFileClip, ImageClip, concatenate_videoclips
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

W, H = 1080, 1920
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
TMP = Path("tmp_render")
OUT = Path("output")
TMP.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=True)

def load_font(size, bold=True):
    p = FONT_BOLD if bold else FONT_REG
    return ImageFont.truetype(p, size) if os.path.exists(p) else ImageFont.load_default()

def latest_script():
    files = sorted(glob.glob("scripts/*.json"))
    if not files:
        sys.exit("Khong tim thay file JSON trong scripts/")
    return Path(files[-1])

def split_sentences(text, max_chars=140):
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
                if not nar:
                    continue
                sub = str(s.get("subtitle") or nar).strip()
                img_p = str(s.get("image_prompt") or "").strip()
                out.append({"narration": nar, "subtitle": sub, "image_prompt": img_p})
        if out:
            return title, out
    raw = str(data.get("script") or data.get("narration") or data.get("voiceover") or data.get("text") or data.get("content") or "").strip()
    if not raw and isinstance(data.get("segments"), list):
        raw = " ".join(str(x.get("text") or x.get("narration") or "") for x in data["segments"] if isinstance(x, dict)).strip()
    if not raw:
        raw = title
    chunks = split_sentences(raw)[:6]
    return title, [{"narration": c, "subtitle": c, "image_prompt": ""} for c in chunks]

def tts_gemini(text, out_wav):
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return False
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent?key={key}"
    prompt = f"Đọc đoạn sau bằng giọng Việt ấm áp, gần gũi, rõ ràng, tốc độ vừa phải như đang hướng dẫn cô chú lớn tuổi: {text}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Kore"}}},
        },
    }
    try:
        r = requests.post(url, json=payload, timeout=45)
        r.raise_for_status()
        b64 = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
        pcm = base64.b64decode(b64)
        with wave.open(str(out_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(pcm)
        return out_wav.exists() and out_wav.stat().st_size > 1000
    except Exception as e:
        print(f"Gemini TTS fallback sang edge-tts: {e}")
        return False

async def tts_edge_async(text, out_mp3):
    com = edge_tts.Communicate(text, voice="vi-VN-NamMinhNeural", rate="-5%", pitch="-2Hz")
    await com.save(str(out_mp3))

def make_audio(text, idx):
    wav = TMP / f"a_{idx}.wav"
    if tts_gemini(text, wav):
        return wav
    mp3 = TMP / f"a_{idx}.mp3"
    asyncio.run(tts_edge_async(text, mp3))
    return mp3

def fetch_bg(prompt, idx, title):
    base = prompt or f"close-up bright realistic smartphone tutorial for Vietnamese seniors, {title}, human finger pointing at screen icon, bold red arrow and circle highlight, clean studio light, vertical 9:16, no text"
    q = urllib.parse.quote(base)
    url = f"https://image.pollinations.ai/prompt/{q}?width=720&height=1280&nologo=true&seed={idx+17}"
    try:
        r = requests.get(url, timeout=35)
        r.raise_for_status()
        im = Image.open(io.BytesIO(r.content)).convert("RGB")
        return im.resize((W, H), Image.LANCZOS)
    except Exception as e:
        print(f"Dung nen du phong canh {idx}: {e}")
        bg = Image.new("RGB", (W, H), (14, 28, 56))
        d = ImageDraw.Draw(bg)
        for y in range(H):
            c = int(14 + 34 * (y / H))
            d.line([(0, y), (W, y)], fill=(12, c, int(52 + 60 * (y / H))))
        return bg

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

def render_frame(idx, total, title, subtitle, img_prompt):
    bg = fetch_bg(img_prompt, idx, title)
    bg = ImageEnhance.Brightness(bg).enhance(0.88).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for y in range(0, 420):
        a = int(185 * (1 - y / 420))
        od.line([(0, y), (W, y)], fill=(8, 16, 36, a))
    for y in range(980, H):
        a = int(215 * ((y - 980) / (H - 980)))
        od.line([(0, y), (W, y)], fill=(8, 16, 36, a))
    img = Image.alpha_composite(bg, ov).convert("RGB")
    d = ImageDraw.Draw(img)
    f_badge = load_font(38, True)
    badge = f"BƯỚC {idx + 1}/{total}" if total > 1 else "MẸO HAY HÔM NAY"
    bw = d.textbbox((0, 0), badge, font=f_badge)[2]
    d.rounded_rectangle([60, 90, 60 + bw + 56, 168], radius=34, fill=(14, 165, 233))
    d.text((88, 107), badge, font=f_badge, fill=(255, 255, 255))
    f_title = load_font(48, True)
    t_lines = wrap_lines(d, title.upper(), f_title, W - 120)[:3]
    ty = 198
    for ln in t_lines:
        d.text((62, ty + 2), ln, font=f_title, fill=(0, 0, 0))
        d.text((60, ty), ln, font=f_title, fill=(186, 230, 253))
        ty += 62
    f_sub = load_font(54, True)
    s_lines = wrap_lines(d, subtitle, f_sub, W - 140)[:4]
    total_sh = len(s_lines) * 76
    sy = 1260 - total_sh // 2
    for ln in s_lines:
        lw = d.textbbox((0, 0), ln, font=f_sub)[2]
        x = (W - lw) // 2
        for ox, oy in [(-3,-3),(3,-3),(-3,3),(3,3),(0,4)]:
            d.text((x + ox, sy + oy), ln, font=f_sub, fill=(0, 0, 0))
        d.text((x, sy), ln, font=f_sub, fill=(255, 255, 255))
        sy += 76
    f_wm = load_font(34, True)
    wm = "@DucAnTech  |  Theo dõi xem mẹo hay mỗi ngày"
    ww = d.textbbox((0, 0), wm, font=f_wm)[2]
    d.text(((W - ww) // 2, 1515), wm, font=f_wm, fill=(220, 232, 255))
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
        img_p = render_frame(i, len(scenes), title, sc["subtitle"], sc["image_prompt"])
        ac = AudioFileClip(str(audio_p))
        dur = max(2.2, ac.duration + 0.25)
        vc = ImageClip(str(img_p)).set_duration(dur).set_audio(ac)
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
