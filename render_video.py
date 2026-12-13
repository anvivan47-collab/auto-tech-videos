import json
import os
import asyncio
import textwrap
import re
import edge_tts
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from moviepy.editor import AudioFileClip, ImageClip, concatenate_videoclips

VOICE = "vi-VN-NamMinhNeural"

async def generate_tts_with_subs(text, output_audio, output_vtt):
    communicate = edge_tts.Communicate(text, VOICE, rate="+8%")
    submaker = edge_tts.SubMaker()
    with open(output_audio, "wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                submaker.feed(chunk)
    with open(output_vtt, "w", encoding="utf-8") as sub_file:
        sub_file.write(submaker.get_srt())

def parse_srt_to_chunks(srt_path, total_duration):
    if not os.path.exists(srt_path):
        return []
    with open(srt_path, "r", encoding="utf-8") as f:
        content = f.read().strip()

    blocks = content.split("\n\n")
    raw_items = []
    for block in blocks:
        lines = block.splitlines()
        if len(lines) >= 3:
            time_match = re.match(r"(\d+):(\d+):(\d+),(\d+)\s*-->\s*(\d+):(\d+):(\d+),(\d+)", lines[1])
            if time_match:
                h1, m1, s1, ms1, h2, m2, s2, ms2 = map(int, time_match.groups())
                start = h1*3600 + m1*60 + s1 + ms1/1000.0
                end = h2*3600 + m2*60 + s2 + ms2/1000.0
                word = " ".join(lines[2:]).strip()
                raw_items.append((start, end, word))

    if not raw_items:
        return []

    # Gom 5-6 từ thành 1 cụm phụ đề dễ đọc trên điện thoại
    chunks = []
    group_size = 6
    for i in range(0, len(raw_items), group_size):
        group = raw_items[i:i+group_size]
        c_start = group[0][0]
        c_end = group[-1][1]
        c_text = " ".join([x[2] for x in group])
        chunks.append((c_start, c_end, c_text))

    # Căn chỉnh thời gian liền mạch không bị nháy đen giữa các câu
    aligned = []
    for idx, (s, e, txt) in enumerate(chunks):
        start_t = 0.0 if idx == 0 else chunks[idx - 1][1]
        end_t = total_duration if idx == len(chunks) - 1 else e
        if end_t > start_t:
            aligned.append((start_t, end_t, txt))
    return aligned

def create_dynamic_frame(topic, caption_text, output_img, step_idx, total_steps):
    W, H = 1080, 1920
    # Nền gradient công nghệ hiện đại
    img = Image.new("RGB", (W, H), color=(10, 15, 30))
    draw = ImageDraw.Draw(img)

    # Vẽ các vòng tròn ánh sáng neon tạo chiều sâu
    accent_colors = [(14, 165, 233), (99, 102, 241), (16, 185, 129)]
    accent = accent_colors[step_idx % len(accent_colors)]
    draw.ellipse([W//2 - 450, 350, W//2 + 450, 1250], fill=(20, 35, 65))
    draw.ellipse([100, 1100, 980, 1850], fill=(15, 28, 52))
    img = img.filter(ImageFilter.GaussianBlur(radius=60))
    draw = ImageDraw.Draw(img)

    # Khung kính mờ trung tâm
    draw.rounded_rectangle([55, 180, W - 55, H - 180], radius=45, fill=(18, 26, 46), outline=accent, width=5)

    try:
        font_badge = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 36)
        font_topic = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 54)
        font_sub = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 64)
        font_footer = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 36)
    except Exception:
        font_badge = font_topic = font_sub = font_footer = ImageFont.load_default()

    # Nhãn tiêu đề phía trên
    draw.rounded_rectangle([95, 230, 520, 305], radius=20, fill=accent)
    draw.text((120, 246), "MẸO CÔNG NGHỆ 2026", font=font_badge, fill=(255, 255, 255))

    # Tên chủ đề chính cố định ở phần trên
    wrapped_topic = textwrap.fill(topic.upper(), width=24)
    draw.multiline_text((95, 350), wrapped_topic, font=font_topic, fill=(125, 211, 252), spacing=16)

    # Đường kẻ phân cách
    draw.line([(95, 630), (W - 95, 630)], fill=(51, 65, 85), width=3)

    # Phụ đề chạy theo giọng đọc nổi bật ở giữa màn hình
    wrapped_sub = textwrap.fill(caption_text, width=20)
    bbox = draw.multiline_textbbox((0, 0), wrapped_sub, font=font_sub, spacing=24)
    text_h = bbox[3] - bbox[1]
    y_pos = 760 + max(0, (550 - text_h) // 2)
    draw.multiline_text((95, y_pos), wrapped_sub, font=font_sub, fill=(255, 255, 255), spacing=24)

    # Thanh tiến trình chạy ở đáy khung
    progress = (step_idx + 1) / max(1, total_steps)
    bar_w = int((W - 190) * progress)
    draw.rounded_rectangle([95, H - 310, W - 95, H - 290], radius=10, fill=(30, 41, 59))
    draw.rounded_rectangle([95, H - 310, 95 + bar_w, H - 290], radius=10, fill=accent)

    draw.text((95, H - 255), "@DucAnTech  |  Theo dõi để biết thêm mẹo hay", font=font_footer, fill=(148, 163, 184))
    img.save(output_img)

def main():
    os.makedirs("output", exist_ok=True)
    os.makedirs("temp", exist_ok=True)

    if not os.path.exists("scripts"):
        return

    script_files = sorted([f for f in os.listdir("scripts") if f.endswith(".json")])
    if not script_files:
        return

    latest_file = script_files[-1]
    with open(os.path.join("scripts", latest_file), "r", encoding="utf-8") as f:
        data = json.load(f)

    date_str = data["date"]
    output_mp4 = f"output/{date_str}.mp4"
    audio_path = f"temp/{date_str}.mp3"
    srt_path = f"temp/{date_str}.srt"

    asyncio.run(generate_tts_with_subs(data["voiceover"], audio_path, srt_path))

    audio_clip = AudioFileClip(audio_path)
    total_duration = audio_clip.duration
    sub_chunks = parse_srt_to_chunks(srt_path, total_duration)

    if not sub_chunks:
        scenes = data.get("scenes") or [data["topic"]]
        dur = total_duration / len(scenes)
        sub_chunks = [(i * dur, (i + 1) * dur, txt) for i, txt in enumerate(scenes)]

    clips = []
    total_steps = len(sub_chunks)
    for idx, (start_t, end_t, chunk_text) in enumerate(sub_chunks):
        img_path = f"temp/frame_{idx}.png"
        create_dynamic_frame(data["topic"], chunk_text, img_path, idx, total_steps)
        duration = max(0.2, end_t - start_t)
        # Hiệu ứng zoom nhẹ liên tục cho từng đoạn chữ
        clip = ImageClip(img_path).set_duration(duration).resize(lambda t: 1.0 + 0.03 * (t / duration))
        clips.append(clip)

    video = concatenate_videoclips(clips, method="compose").set_audio(audio_clip)
    video.write_videofile(output_mp4, fps=24, codec="libx264", audio_codec="aac", preset="veryfast")

if __name__ == "__main__":
    main()
