import os, re, csv, glob, json, gc, base64, shutil, subprocess, requests
def sec_to_tc(seconds, fps):
    total_frames = int(round(seconds * fps))
    fps_int = max(1, int(round(fps)))
    frames = total_frames % fps_int
    total_seconds = total_frames // fps_int
    secs = total_seconds % 60
    mins = (total_seconds // 60) % 60
    hours = total_seconds // 3600
    return f"{hours:02d}:{mins:02d}:{secs:02d}:{frames:02d}"
def extract_frame_b64(video_path, timestamp_sec):
    cmd = ["ffmpeg", "-y", "-ss", str(timestamp_sec), "-i", video_path, "-vframes", "1", "-vf", "scale=512:-1", "-f", "image2pipe", "-vcodec", "mjpeg", "-"]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return base64.b64encode(res.stdout).decode("utf-8") if res.returncode == 0 and res.stdout else None