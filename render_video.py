import json
import os
import asyncio
import textwrap
import edge_tts
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import AudioFileClip, ImageClip, concatenate_videoclips

VOICE = "vi-VN-NamMinhNeural"

async def generate_tts(text, output_audio):
    communicate = edge_tts.Communicate(text, VOICE, rate="+5%")
    await communicate.save(output_audio)

def create_slide_image(title, body_text, output_img, step_idx):
    W, H = 1080, 1920
    bg_colors = [(15, 23, 42), (20, 30, 48), (17, 24, 39)]
    img = Image.new("RGB", (W, H), color=bg_colors[step_idx % len(bg_colors)])
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 58)
        font_body = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 52)
    except Exception:
        font_title = ImageFont.load_default()
        font_body = ImageFont.load_default()

    draw.rectangle([60, 220, W - 60, H - 220], outline=(56, 189, 248), width=6)

    wrapped_title = textwrap.fill(title.upper(), width=24)
    draw.multiline_text((100, 300), wrapped_title, font=font_title, fill=(56, 189, 248), spacing=18)

    wrapped_body = textwrap.fill(body_text, width=28)
    draw.multiline_text((100, 680), wrapped_body, font=font_body, fill=(248, 250, 252), spacing=22)

    draw.text((100, H - 300), "@DucAnTech - Meo Cong Nghe", font=font_body, fill=(148, 163, 184))
    img.save(output_img)

def main():
    os.makedirs("output", exist_ok=True)
    os.makedirs("temp", exist_ok=True)

    script_files = sorted([f for f in os.listdir("scripts") if f.endswith(".json")])
    if not script_files:
        return

    latest_file = script_files[-1]
    with open(os.path.join("scripts", latest_file), "r", encoding="utf-8") as f:
        data = json.load(f)

    date_str = data["date"]
    output_mp4 = f"output/{date_str}.mp4"
    if os.path.exists(output_mp4):
        return

    audio_path = f"temp/{date_str}.mp3"
    asyncio.run(generate_tts(data["voiceover"], audio_path))

    audio_clip = AudioFileClip(audio_path)
    total_duration = audio_clip.duration
    scenes = data.get("scenes", [data["topic"]])
    slide_duration = total_duration / len(scenes)

    clips = []
    for idx, scene_text in enumerate(scenes):
        img_path = f"temp/slide_{idx}.png"
        create_slide_image(data["topic"], scene_text, img_path, idx)
        clip = ImageClip(img_path).set_duration(slide_duration)
        clips.append(clip)

    video = concatenate_videoclips(clips, method="compose").set_audio(audio_clip)
    video.write_videofile(output_mp4, fps=24, codec="libx264", audio_codec="aac", preset="veryfast")

if __name__ == "__main__":
    main()
