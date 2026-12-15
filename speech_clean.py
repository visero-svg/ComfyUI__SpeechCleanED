import onnx_asr
from .utils import os, glob, json, gc, subprocess, requests, sec_to_tc
class BatchSpeechCleanEDL:
    OUTPUT_NODE = True
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "input_folder": ("STRING", {"default": "N:/Video AI/chunks"}),
            "output_folder": ("STRING", {"default": "N:/Video AI/output"}),
            "fps": ("FLOAT", {"default": 25.0, "min": 1.0, "max": 120.0, "step": 0.01}),
            "ollama_url": ("STRING", {"default": "http://127.0.0.1:11434"}),
            "llm_model": ("STRING", {"default": "qwen2.5vl:3b"}),
            "min_pause_sec": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 10.0, "step": 0.05}),
            "pad_start_sec": ("FLOAT", {"default": 0.22, "min": 0.0, "max": 1.5, "step": 0.01}),
            "pad_end_sec": ("FLOAT", {"default": 0.32, "min": 0.0, "max": 1.5, "step": 0.01}),
            "custom_prompt": ("STRING", {"multiline": True, "default": "Найди ID реплик-оговорок и дублей. Верни ТОЛЬКО JSON-список чисел или []."}),
        }}
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("output_dir", "speech_summary")
    FUNCTION = "process_speech_folder"
    CATEGORY = "VideoEditing/Logging"
    def _calc_adaptive_pause(self, timestamps):
        if not timestamps or len(timestamps) < 4:
            return 1.2
        gaps = []
        for i in range(1, len(timestamps)):
            diff = float(timestamps[i]) - float(timestamps[i - 1])
            if 0.08 < diff < 4.0:
                gaps.append(diff)
        if not gaps:
            return 1.2
        gaps.sort()
        p75 = gaps[int(len(gaps) * 0.75)]
        return round(max(0.65, min(2.2, p75 * 1.85)), 2)
    def process_speech_folder(self, input_folder, output_folder, fps, ollama_url, llm_model, min_pause_sec, pad_start_sec, pad_end_sec, custom_prompt):
        os.makedirs(output_folder, exist_ok=True)
        exts = ("*.mp4", "*.mov", "*.mxf", "*.mkv", "*.avi", "*.mts", "*.m2ts")
        v_files = sorted([f for ext in exts for f in glob.glob(os.path.join(input_folder, ext))])
        if not v_files: return (output_folder, "Чанки не найдены.")
        asr = onnx_asr.load_model("gigaam-v2-ctc").with_timestamps()
        transcripts = {}
        used_pauses = {}
        for vp in v_files:
            bn = os.path.splitext(os.path.basename(vp))[0]
            wav = os.path.join(output_folder, f"{bn}_t16k.wav")
            segs = []
            if subprocess.run(["ffmpeg", "-y", "-i", vp, "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", wav], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0 and os.path.exists(wav):
                res = asr.recognize(wav)
                os.remove(wav)
                if getattr(res, "tokens", None) and getattr(res, "timestamps", None):
                    eff_pause = self._calc_adaptive_pause(res.timestamps) if min_pause_sec <= 0.0 else min_pause_sec
                    used_pauses[bn] = eff_pause
                    words, s_t, p_t = [], float(res.timestamps[0]), float(res.timestamps[0])
                    for tok, tv in zip(res.tokens, res.timestamps):
                        t = float(tv)
                        if t - p_t > eff_pause and words:
                            segs.append({"id": len(segs), "start": round(s_t, 2), "end": round(p_t + 0.15, 2), "text": "".join(words).strip()})
                            words, s_t = [tok], t
                        else: words.append(tok)
                        p_t = t
                    if words: segs.append({"id": len(segs), "start": round(s_t, 2), "end": round(p_t + 0.25, 2), "text": "".join(words).strip()})
            transcripts[vp] = segs
        del asr; gc.collect()
        summary = []
        for vp, segs in transcripts.items():
            bn = os.path.splitext(os.path.basename(vp))[0]
            if not segs: continue
            bad_ids = set()
            try:
                r = requests.post(f"{ollama_url}/api/generate", json={"model": llm_model, "prompt": custom_prompt.strip() + "\n\n" + json.dumps([{"id": s["id"], "text": s["text"]} for s in segs], ensure_ascii=False), "stream": False, "keep_alive": 0, "options": {"temperature": 0.1, "num_ctx": 4096}}, timeout=120).json().get("response", "[]")
                si, ei = r.find("["), r.rfind("]") + 1
                if si != -1 and ei > si: bad_ids = set(json.loads(r[si:ei]))
            except Exception: pass
            lines, cur, ev, ok_cnt, bad_cnt = [f"TITLE: {bn}_CLEAN", "FCM: NON-DROP FRAME", ""], 0.0, 1, 0, 0
            for s in segs:
                si, so = max(0.0, s["start"] - pad_start_sec), s["end"] + pad_end_sec
                if so - si <= 0.1: continue
                is_bad = s["id"] in bad_ids
                tag = "[BAD] " if is_bad else ""
                if is_bad: bad_cnt += 1
                else: ok_cnt += 1
                lines.extend([f"{ev:03d}  AX       V     C        {sec_to_tc(si, fps)} {sec_to_tc(so, fps)} {sec_to_tc(cur, fps)} {sec_to_tc(cur + so - si, fps)}", f"* FROM CLIP NAME: {os.path.basename(vp)}", f"* COMMENT: {tag}{s['text']}\n"])
                cur += (so - si); ev += 1
            edl_p = os.path.join(output_folder, f"{bn}_clean.edl")
            with open(edl_p, "w", encoding="utf-8") as f: f.write("\n".join(lines))
            p_val = used_pauses.get(bn, min_pause_sec)
            summary.append(f"{bn} (пауза {p_val}s | -{pad_start_sec}/+{pad_end_sec}s): OK={ok_cnt}, Брак={bad_cnt}")
        return (output_folder, "\n".join(summary))