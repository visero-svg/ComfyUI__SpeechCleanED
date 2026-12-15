from .utils import os, re, glob, json, shutil, subprocess
class RawFootageSorter:
    OUTPUT_NODE = True
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "raw_source_folder": ("STRING", {"default": "N:/Video AI/raw_cards"}),
            "interviews_folder": ("STRING", {"default": "N:/Video AI/interviews"}),
            "broll_folder": ("STRING", {"default": "N:/Video AI/broll"}),
            "voice_db_threshold": ("FLOAT", {"default": -45.0, "min": -70.0, "max": -10.0, "step": 1.0}),
            "file_action": (["copy", "move"], {"default": "copy"}),
            "clean_target_folders": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = ("STRING", "STRING", "FLOAT", "STRING")
    RETURN_NAMES = ("interviews_folder", "broll_folder", "detected_fps", "sort_summary")
    FUNCTION = "sort_raw_footage"
    CATEGORY = "VideoEditing/Logging"
    def _probe(self, vp):
        cmd = ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", vp]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        has_a, fps, tc, codec = False, 25.0, "00:00:00:00", "unknown"
        try:
            data = json.loads(res.stdout)
            for s in data.get("streams", []):
                if s.get("codec_type") == "audio": has_a = True
                elif s.get("codec_type") == "video" and codec == "unknown":
                    codec = s.get("codec_name", "unknown")
                    rf = s.get("r_frame_rate", "25/1")
                    if "/" in rf and float(rf.split("/")[1]) > 0:
                        fps = round(float(rf.split("/")[0]) / float(rf.split("/")[1]), 3)
                    tc = s.get("tags", {}).get("timecode", tc)
        except Exception: pass
        return has_a, fps, tc, codec
    def _voice_db(self, vp):
        cmd = ["ffmpeg", "-t", "45", "-i", vp, "-vn", "-af", "highpass=f=250,lowpass=f=3000,volumedetect", "-f", "null", "-"]
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        m_mean = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", res.stderr)
        m_max = re.search(r"max_volume:\s*([-\d.]+)\s*dB", res.stderr)
        mean_v = float(m_mean.group(1)) if m_mean else -91.0
        max_v = float(m_max.group(1)) if m_max else -91.0
        return mean_v, max_v
    def sort_raw_footage(self, raw_source_folder, interviews_folder, broll_folder, voice_db_threshold, file_action, clean_target_folders):
        os.makedirs(interviews_folder, exist_ok=True); os.makedirs(broll_folder, exist_ok=True)
        exts = (".mp4", ".mov", ".mxf", ".mkv", ".avi", ".mts", ".m2ts")
        if clean_target_folders:
            for fld in (interviews_folder, broll_folder):
                for f in os.listdir(fld):
                    fp = os.path.join(fld, f)
                    if os.path.isfile(fp) and f.lower().endswith(exts): os.remove(fp)
        files = [os.path.join(raw_source_folder, f) for f in sorted(os.listdir(raw_source_folder)) if os.path.isfile(os.path.join(raw_source_folder, f)) and f.lower().endswith(exts) and not f.lower().endswith(".lrf") and not f.startswith("._")] if os.path.isdir(raw_source_folder) else []
        if not files: return (interviews_folder, broll_folder, 25.0, "Файлы в raw_cards не найдены.")
        fps_l, meta, logs = [], {}, [f"Порог детектора речи: {voice_db_threshold} dB"]
        for src in files:
            fn = os.path.basename(src)
            has_a, fps, tc, codec = self._probe(src)
            fps_l.append(fps)
            if has_a:
                mean_db, max_db = self._voice_db(src)
                is_sp = mean_db >= voice_db_threshold
                vol_str = f"Средняя: {mean_db:.1f} dB | Пик: {max_db:.1f} dB"
            else:
                mean_db, max_db, is_sp = -91.0, -91.0, False
                vol_str = "Аудиодорожка отсутствует"
            dst = os.path.join(interviews_folder if is_sp else broll_folder, fn)
            if os.path.abspath(src) != os.path.abspath(dst):
                (shutil.move if file_action == "move" else shutil.copy2)(src, dst)
            meta[fn] = {"category": "speech" if is_sp else "broll", "fps": fps, "start_timecode": tc, "codec": codec, "mean_db": mean_db, "max_db": max_db}
            logs.append(f"[{'МОНОЛОГ/РЕЧЬ' if is_sp else 'B-ROLL'}] {fn} | {fps}fps | {vol_str}")
        for fld in (interviews_folder, broll_folder):
            with open(os.path.join(fld, "sony_dji_metadata.json"), "w", encoding="utf-8") as mf: json.dump(meta, mf, ensure_ascii=False, indent=2)
        p_fps = max(set(fps_l), key=fps_l.count) if fps_l else 25.0
        return (interviews_folder, broll_folder, float(p_fps), "\n".join(logs))
class VideoChunkSplitter:
    OUTPUT_NODE = True
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "source_folder": ("STRING", {"default": "N:/Video AI/interviews"}),
            "chunks_folder": ("STRING", {"default": "N:/Video AI/chunks"}),
            "chunk_sec": ("INT", {"default": 25, "min": 10, "max": 45, "step": 1}),
            "clean_old_chunks": ("BOOLEAN", {"default": True}),
        }}
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("chunks_folder", "split_summary")
    FUNCTION = "split_videos"
    CATEGORY = "VideoEditing/Logging"
    def split_videos(self, source_folder, chunks_folder, chunk_sec, clean_old_chunks):
        os.makedirs(chunks_folder, exist_ok=True)
        exts = ("*.mp4", "*.mov", "*.mxf", "*.mkv", "*.avi", "*.mts", "*.m2ts")
        if clean_old_chunks:
            for ext in exts:
                for old_f in glob.glob(os.path.join(chunks_folder, ext)): os.remove(old_f)
        v_files = sorted([f for ext in exts for f in glob.glob(os.path.join(source_folder, ext))])
        if not v_files: return (chunks_folder, "Исходные видео для нарезки не найдены.")
        tot = 0
        for vp in v_files:
            bn, ext = os.path.splitext(os.path.basename(vp))
            pat = os.path.join(chunks_folder, f"{bn}_part_%04d{ext}")
            subprocess.run(["ffmpeg", "-y", "-i", vp, "-c", "copy", "-f", "segment", "-segment_time", str(chunk_sec), "-reset_timestamps", "1", pat], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            tot += len(glob.glob(os.path.join(chunks_folder, f"{bn}_part_*{ext}")))
        return (chunks_folder, f"Нарезано {len(v_files)} видео -> {tot} частей.")