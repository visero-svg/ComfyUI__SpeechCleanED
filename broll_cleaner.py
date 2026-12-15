import urllib.parse
from .utils import os, re, csv, glob, json, subprocess, requests, sec_to_tc, extract_frame_b64
class BatchBrollMarkersCSV:
    OUTPUT_NODE = True
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "input_folder": ("STRING", {"default": "N:/Video AI/broll"}),
            "output_folder": ("STRING", {"default": "N:/Video AI/output"}),
            "fps": ("FLOAT", {"default": 25.0, "min": 1.0, "max": 120.0, "step": 0.01}),
            "ollama_url": ("STRING", {"default": "http://127.0.0.1:11434"}),
            "vlm_model": ("STRING", {"default": "qwen2.5vl:3b"}),
            "scene_threshold": ("FLOAT", {"default": 0.35, "min": 0.1, "max": 0.9, "step": 0.05}),
            "fallback_step_sec": ("FLOAT", {"default": 5.0, "min": 2.0, "max": 30.0, "step": 1.0}),
            "custom_prompt": ("STRING", {"multiline": True, "default": "Опиши кадр (B-roll): Крупность | Объект и движение | Свет."}),
        }}
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("output_dir", "broll_summary")
    FUNCTION = "process_broll_folder"
    CATEGORY = "VideoEditing/Logging"
    def _probe_video(self, vp, fb_fps):
        fps, dur, w, h, a_ch, s_rate = fb_fps, 0.0, 1920, 1080, 2, 48000
        try:
            d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", vp], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout)
            dur = float(d.get("format", {}).get("duration", 0.0))
            a_tot = 0
            for s in d.get("streams", []):
                if s.get("codec_type") == "video":
                    w = int(s.get("width", 1920))
                    h = int(s.get("height", 1080))
                    rf = s.get("r_frame_rate", "")
                    if "/" in rf and float(rf.split("/")[1]) > 0:
                        fps = round(float(rf.split("/")[0]) / float(rf.split("/")[1]), 3)
                elif s.get("codec_type") == "audio":
                    a_tot += int(s.get("channels", 2))
                    s_rate = int(s.get("sample_rate", 48000))
            a_ch = a_tot
        except Exception:
            pass
        return fps, dur, w, h, a_ch, s_rate
    def _write_broll_xml(self, xml_path, vp, scenes, fps, dur, w, h, a_ch, s_rate):
        tb = int(round(fps))
        is_ntsc = abs(fps - 29.97) < 0.05 or abs(fps - 59.94) < 0.05 or abs(fps - 23.976) < 0.05
        ntsc_s = "TRUE" if is_ntsc else "FALSE"
        tot_f = max(1, int(round(dur * fps)))
        fn = os.path.basename(vp)
        f_url = "./" + urllib.parse.quote(fn)
        m_xml = []
        for idx, sc in enumerate(scenes, 1):
            in_f = int(round(sc["start"] * fps))
            out_f = int(round(sc["end"] * fps))
            comm = sc["desc"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            m_xml.append(
                f'<marker><name>Scene #{idx}</name><comment>{comm}</comment>'
                f'<in>{in_f}</in><out>{out_f}</out>'
                f'<color><alpha>255</alpha><red>65</red><green>150</green><blue>235</blue></color></marker>'
            )
        m_blk = "".join(m_xml)
        a_media = f'<audio><samplecharacteristics><depth>16</depth><samplerate>{s_rate}</samplerate></samplecharacteristics><channelcount>{a_ch}</channelcount></audio>' if a_ch > 0 else ""
        file_blk = (
            f'<file id="file-1"><name>{fn}</name><pathurl>{f_url}</pathurl>'
            f'<rate><timebase>{tb}</timebase><ntsc>{ntsc_s}</ntsc></rate>'
            f'<duration>{tot_f}</duration>'
            f'<media><video><samplecharacteristics><width>{w}</width><height>{h}</height></samplecharacteristics></video>{a_media}</media></file>'
        )
        v_clip = (
            f'<clipitem id="vclip-broll"><name>{fn}</name><duration>{tot_f}</duration>'
            f'<rate><timebase>{tb}</timebase><ntsc>{ntsc_s}</ntsc></rate>'
            f'<start>0</start><end>{tot_f}</end><in>0</in><out>{tot_f}</out>'
            f'{file_blk}{m_blk}<sourcetrack><mediatype>video</mediatype><trackindex>1</trackindex></sourcetrack></clipitem>'
        )
        a_tracks = []
        for ch in range(a_ch):
            tr = ch + 1
            a_tracks.append(
                f'<track><clipitem id="aclip-broll-ch{tr}"><name>{fn}</name><duration>{tot_f}</duration>'
                f'<rate><timebase>{tb}</timebase><ntsc>{ntsc_s}</ntsc></rate>'
                f'<start>0</start><end>{tot_f}</end><in>0</in><out>{tot_f}</out>'
                f'<file id="file-1"/><sourcetrack><mediatype>audio</mediatype><trackindex>{tr}</trackindex></sourcetrack></clipitem></track>'
            )
        a_sec = f'<audio>{"".join(a_tracks)}</audio>' if a_ch > 0 else ""
        xml_txt = (
            '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4">\n'
            f'<sequence><name>{os.path.splitext(fn)[0]}_BROLL</name><duration>{tot_f}</duration>'
            f'<rate><timebase>{tb}</timebase><ntsc>{ntsc_s}</ntsc></rate>{m_blk}'
            f'<media><video><format><samplecharacteristics><width>{w}</width><height>{h}</height></samplecharacteristics></format>'
            f'<track>{v_clip}</track></video>{a_sec}</media></sequence>\n</xmeml>'
        )
        with open(xml_path, "w", encoding="utf-8") as xf:
            xf.write(xml_txt)
    def process_broll_folder(self, input_folder, output_folder, fps, ollama_url, vlm_model, scene_threshold, fallback_step_sec, custom_prompt):
        os.makedirs(output_folder, exist_ok=True)
        exts = ("*.mp4", "*.mov", "*.mxf", "*.mkv", "*.avi", "*.mts", "*.m2ts")
        v_files = sorted([f for ext in exts for f in glob.glob(os.path.join(input_folder, ext))])
        if not v_files: return (output_folder, "B-roll файлы не найдены.")
        meta = {}
        mp = os.path.join(input_folder, "sony_dji_metadata.json")
        if os.path.exists(mp):
            try:
                with open(mp, "r", encoding="utf-8") as mf: meta = json.load(mf)
            except Exception: pass
        summ = []
        for vp in v_files:
            fn = os.path.basename(vp); bn = os.path.splitext(fn)[0]
            fb_fps = float(meta[fn]["fps"]) if fn in meta and "fps" in meta[fn] else fps
            f_fps, dur, w, h, a_ch, s_rate = self._probe_video(vp, fb_fps)
            std_tag = "PAL" if abs(f_fps - 25.0) < 0.05 or abs(f_fps - 50.0) < 0.05 else ("NTSC" if abs(f_fps - 29.97) < 0.05 or abs(f_fps - 59.94) < 0.05 else "CUSTOM")
            res = subprocess.run(["ffmpeg", "-i", vp, "-filter:v", f"select='gt(scene,{scene_threshold})',showinfo", "-f", "null", "-"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            ts = [0.0]
            for l in res.stderr.splitlines():
                m = re.search(r"pts_time:([0-9.]+)", l)
                if m and float(m.group(1)) - ts[-1] >= 1.5: ts.append(round(float(m.group(1)), 2))
            if len(ts) == 1 and dur > fallback_step_sec + 1.0:
                t = fallback_step_sec
                while t < dur - 1.0: ts.append(round(t, 2)); t += fallback_step_sec
            scenes = []
            cp = os.path.join(output_folder, f"{bn}_{std_tag}_{f_fps}fps_markers.csv")
            with open(cp, "w", encoding="utf-8-sig", newline="") as f:
                w_csv = csv.writer(f, delimiter="\t")
                w_csv.writerow(["Marker Name", "Description", "In", "Out", "Duration", "Marker Type"])
                for idx, st in enumerate(ts):
                    et = ts[idx+1] if idx+1 < len(ts) else dur
                    b64 = extract_frame_b64(vp, (st+et)/2.0)
                    desc = "Кадр"
                    if b64:
                        try: desc = requests.post(f"{ollama_url}/api/generate", json={"model": vlm_model, "prompt": custom_prompt.strip(), "images": [b64], "stream": False, "keep_alive": 0, "options": {"temperature": 0.1, "num_ctx": 2048}}, timeout=90).json().get("response", "").strip().replace("\n", " ")
                        except Exception as e: desc = f"ERR: {e}"
                    scenes.append({"start": st, "end": et, "desc": desc})
                    w_csv.writerow([f"Scene #{idx+1}", desc, sec_to_tc(st, f_fps), sec_to_tc(et, f_fps), sec_to_tc(max(0.0, et-st), f_fps), "Comment"])
            xp = os.path.join(output_folder, f"{bn}_{std_tag}_{f_fps}fps_BROLL_MARKERS.xml")
            self._write_broll_xml(xp, vp, scenes, f_fps, dur, w, h, a_ch, s_rate)
            summ.append(f"{bn} [{std_tag}/{f_fps}fps/{a_ch}ch]: {len(ts)} маркеров -> XML и CSV")
        return (output_folder, "\n".join(summ))
class FolderCleaner:
    OUTPUT_NODE = True
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "chunks_folder": ("STRING", {"default": "N:/Video AI/chunks"}),
                "interviews_folder": ("STRING", {"default": "N:/Video AI/interviews"}),
                "broll_folder": ("STRING", {"default": "N:/Video AI/broll"}),
                "output_folder": ("STRING", {"default": "N:/Video AI/output"}),
                "enabled": ("BOOLEAN", {"default": True}),
            },
            "optional": {
                "speech_done_signal": ("STRING", {"forceInput": True}),
                "broll_done_signal": ("STRING", {"forceInput": True}),
                "master_done_signal": ("STRING", {"forceInput": True}),
            }
        }
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("clean_summary",)
    FUNCTION = "clean_temp_folders"
    CATEGORY = "VideoEditing/Logging"
    def clean_temp_folders(self, chunks_folder, interviews_folder, broll_folder, output_folder, enabled, speech_done_signal="", broll_done_signal="", master_done_signal=""):
        if not enabled:
            return ("Очистка отключена.",)
        exts = (".mp4", ".mov", ".mxf", ".mkv", ".avi", ".mts", ".m2ts", ".wav", ".json", ".xml", ".csv", ".edl")
        prot = ("raw_cards", "raw", "source", "originals", "video ai", "ready_for_edit", "history")
        rep = []
        for fld in (chunks_folder, interviews_folder, broll_folder, output_folder):
            if not fld or not os.path.isdir(fld):
                continue
            if os.path.basename(os.path.normpath(fld)).lower() in prot:
                rep.append(f"[ЗАЩИТА] Пропущена папка: {fld}")
                continue
            rem = 0
            for fn in os.listdir(fld):
                fp = os.path.join(fld, fn)
                if os.path.isfile(fp) and fn.lower().endswith(exts):
                    try:
                        os.remove(fp)
                        rem += 1
                    except Exception:
                        pass
            rep.append(f"{fld}: удалено {rem} файлов")
        return ("\n".join(rep),)