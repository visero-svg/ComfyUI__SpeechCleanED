import csv
import urllib.parse
from .utils import os, re, glob, json, subprocess, sec_to_tc
class EDLChunkMerger:
    OUTPUT_NODE = True
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "edl_folder": ("STRING", {"default": "N:/Video AI/output"}),
            "chunks_folder": ("STRING", {"default": "N:/Video AI/chunks"}),
            "interviews_folder": ("STRING", {"default": "N:/Video AI/raw_cards"}),
            "fps": ("FLOAT", {"default": 25.0, "min": 1.0, "max": 120.0, "step": 0.01}),
            "standard_override": (["AUTO", "PAL", "NTSC_NDF", "NTSC_DF", "CUSTOM"], {"default": "AUTO"}),
            "delete_part_edls": ("BOOLEAN", {"default": True}),
        }}
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("output_dir", "merge_summary")
    FUNCTION = "merge_edl_chunks"
    CATEGORY = "VideoEditing/Logging"
    def _tc_to_sec(self, tc, fps):
        p = [int(x) for x in re.split(r"[:;]", tc.strip())]
        fi = max(1, int(round(fps)))
        return (((p[0]*3600 + p[1]*60 + p[2])*fi) + p[3]) / float(fi) if len(p) == 4 else 0.0
    def _probe_full(self, vp, fb_fps, override):
        fps, drop, dur, w, h = fb_fps, False, 3600.0, 1920, 1080
        audio_channels = 2
        sample_rate = 48000
        if os.path.exists(vp):
            try:
                d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", vp], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout)
                dur = float(d.get("format", {}).get("duration", 3600.0))
                tc = d.get("format", {}).get("tags", {}).get("timecode", "")
                a_ch_total = 0
                for s in d.get("streams", []):
                    if s.get("codec_type") == "video":
                        w = int(s.get("width", 1920))
                        h = int(s.get("height", 1080))
                        rf = s.get("r_frame_rate", "")
                        if "/" in rf and float(rf.split("/")[1]) > 0:
                            fps = round(float(rf.split("/")[0])/float(rf.split("/")[1]), 3)
                        tc = s.get("tags", {}).get("timecode", tc)
                    elif s.get("codec_type") == "audio":
                        a_ch_total += int(s.get("channels", 2))
                        sample_rate = int(s.get("sample_rate", 48000))
                if a_ch_total > 0:
                    audio_channels = a_ch_total
                drop = ";" in tc
            except Exception:
                pass
        if override == "PAL": std, fcm = "PAL", "NON-DROP FRAME"
        elif override == "NTSC_NDF": std, fcm = "NTSC", "NON-DROP FRAME"
        elif override == "NTSC_DF": std, fcm = "NTSC", "DROP FRAME"
        elif override == "CUSTOM": std, fcm = "CUSTOM", "NON-DROP FRAME"
        elif abs(fps - 25.0) < 0.05 or abs(fps - 50.0) < 0.05: std, fcm = "PAL", "NON-DROP FRAME"
        elif abs(fps - 29.97) < 0.05 or abs(fps - 59.94) < 0.05: std, fcm = "NTSC", ("DROP FRAME" if drop else "NON-DROP FRAME")
        else: std, fcm = "CUSTOM", "NON-DROP FRAME"
        return std, fcm, fps, dur, w, h, audio_channels, sample_rate
    def _write_fcp_xml(self, xml_path, orig_path, clips, fps, is_ntsc, total_dur_sec, width, height, audio_channels, sample_rate):
        timebase = int(round(fps))
        ntsc_str = "TRUE" if is_ntsc else "FALSE"
        total_frames = int(round(total_dur_sec * fps))
        fname = os.path.basename(orig_path)
        file_url = "./" + urllib.parse.quote(fname)
        v_items = []
        a_tracks_items = [[] for _ in range(audio_channels)]
        for idx, c in enumerate(clips, 1):
            in_f = int(round(c["src_in"] * fps))
            out_f = int(round(c["src_out"] * fps))
            st_f = int(round(c["rec_in"] * fps))
            en_f = int(round(c["rec_out"] * fps))
            comm = c["comment"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            file_block = (
                f'<file id="file-1"><name>{fname}</name><pathurl>{file_url}</pathurl>'
                f'<rate><timebase>{timebase}</timebase><ntsc>{ntsc_str}</ntsc></rate>'
                f'<duration>{total_frames}</duration>'
                f'<media><video><samplecharacteristics><width>{width}</width><height>{height}</height></samplecharacteristics></video>'
                f'<audio><samplecharacteristics><depth>16</depth><samplerate>{sample_rate}</samplerate></samplecharacteristics>'
                f'<channelcount>{audio_channels}</channelcount></audio></media></file>'
            ) if idx == 1 else '<file id="file-1"/>'
            v_items.append(
                f'<clipitem id="vclip-{idx}"><name>{fname}</name><duration>{total_frames}</duration>'
                f'<rate><timebase>{timebase}</timebase><ntsc>{ntsc_str}</ntsc></rate>'
                f'<start>{st_f}</start><end>{en_f}</end><in>{in_f}</in><out>{out_f}</out>'
                f'<comments><mastercomment1>{comm}</mastercomment1></comments>'
                f'{file_block}<sourcetrack><mediatype>video</mediatype><trackindex>1</trackindex></sourcetrack></clipitem>'
            )
            for ch in range(audio_channels):
                tr_num = ch + 1
                a_tracks_items[ch].append(
                    f'<clipitem id="aclip-{idx}-ch{tr_num}"><name>{fname}</name><duration>{total_frames}</duration>'
                    f'<rate><timebase>{timebase}</timebase><ntsc>{ntsc_str}</ntsc></rate>'
                    f'<start>{st_f}</start><end>{en_f}</end><in>{in_f}</in><out>{out_f}</out>'
                    f'<file id="file-1"/><sourcetrack><mediatype>audio</mediatype><trackindex>{tr_num}</trackindex></sourcetrack></clipitem>'
                )
        audio_tracks_xml = "".join([f"<track>{''.join(items)}</track>" for items in a_tracks_items])
        seq_dur = int(round(clips[-1]["rec_out"] * fps)) if clips else 0
        xml_content = (
            '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4">\n'
            f'<sequence><name>{os.path.splitext(fname)[0]}_CLEAN</name><duration>{seq_dur}</duration>'
            f'<rate><timebase>{timebase}</timebase><ntsc>{ntsc_str}</ntsc></rate>'
            f'<media><video><format><samplecharacteristics><width>{width}</width><height>{height}</height></samplecharacteristics></format>'
            f'<track>{"".join(v_items)}</track></video>'
            f'<audio>{audio_tracks_xml}</audio></media></sequence>\n</xmeml>'
        )
        with open(xml_path, "w", encoding="utf-8") as xf:
            xf.write(xml_content)
    def merge_edl_chunks(self, edl_folder, chunks_folder, interviews_folder, fps, standard_override, delete_part_edls):
        parts = sorted(glob.glob(os.path.join(edl_folder, "*_part_*_clean.edl")))
        if not parts:
            return (edl_folder, "Частичные EDL не найдены.")
        grp = {}
        for p in parts:
            m = re.match(r"^(.+)_part_(\d+)_clean\.edl$", os.path.basename(p))
            if m:
                grp.setdefault(m.group(1), []).append((int(m.group(2)), p))
        tc_re = re.compile(r"^\d{3}\s+\S+\s+\S+\s+\S+\s+(\d{2}:\d{2}:\d{2}[:;]\d{2})\s+(\d{2}:\d{2}:\d{2}[:;]\d{2})\s+")
        summ = []
        for bn, items in grp.items():
            items.sort(key=lambda x: x[0])
            orig = next((os.path.join(interviews_folder, bn + e) for e in (".mp4",".MOV",".mov",".MP4",".mxf",".MXF",".mkv",".avi",".mts",".m2ts") if os.path.exists(os.path.join(interviews_folder, bn + e))), os.path.join(interviews_folder, f"{bn}.mp4"))
            std, fcm, f_fps, tot_dur, w, h, a_ch, s_rate = self._probe_full(orig, fps, standard_override)
            offs, run = {}, 0.0
            for idx in range(items[-1][0] + 1):
                offs[idx] = run
                cm = glob.glob(os.path.join(chunks_folder, f"{bn}_part_{idx:04d}.*"))
                try:
                    run += float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", cm[0]], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout.strip()) if cm else 25.0
                except Exception:
                    run += 25.0
            mlines, cur, ev = [f"TITLE: {bn}_FULL_CLEAN", f"FCM: {fcm}", f"* STANDARD: {std} ({f_fps} fps)", ""], 0.0, 1
            clips_data = []
            for pidx, ep in items:
                off = offs.get(pidx, pidx * 25.0)
                with open(ep, "r", encoding="utf-8") as f:
                    ls = f.readlines()
                for i, l in enumerate(ls):
                    mt = tc_re.match(l.strip())
                    if mt:
                        si, so = self._tc_to_sec(mt.group(1), f_fps) + off, self._tc_to_sec(mt.group(2), f_fps) + off
                        dur = so - si
                        comm = next((ls[i+k].strip() for k in range(1, 4) if i+k < len(ls) and ls[i+k].startswith("* COMMENT:")), "")
                        clean_comm = comm.replace("* COMMENT:", "").strip()
                        mlines.extend([f"{ev:03d}  AX       V     C        {sec_to_tc(si, f_fps)} {sec_to_tc(so, f_fps)} {sec_to_tc(cur, f_fps)} {sec_to_tc(cur+dur, f_fps)}", f"* FROM CLIP NAME: {os.path.basename(orig)}", comm + "\n" if comm else ""])
                        clips_data.append({"src_in": si, "src_out": so, "rec_in": cur, "rec_out": cur + dur, "comment": clean_comm})
                        cur += dur
                        ev += 1
                if delete_part_edls and os.path.exists(ep):
                    os.remove(ep)
            edl_fp = os.path.join(edl_folder, f"{bn}_{std}_{f_fps}fps_FULL_CLEAN.edl")
            with open(edl_fp, "w", encoding="utf-8") as out:
                out.write("\n".join(mlines))
            xml_fp = os.path.join(edl_folder, f"{bn}_{std}_{f_fps}fps_PREMIERE_READY.xml")
            is_ntsc = (std == "NTSC") or (abs(f_fps - 23.976) < 0.05)
            self._write_fcp_xml(xml_fp, orig, clips_data, f_fps, is_ntsc, tot_dur, w, h, a_ch, s_rate)
            summ.append(f"{bn} [{std}/{f_fps}fps/{a_ch}ch]: {ev-1} фраз -> XML и EDL готовы")
        return (edl_folder, "\n".join(summ))
    def _write_markers_xml_and_csv(self, xml_path, csv_path, orig_path, markers, fps, is_ntsc, total_dur_sec, width, height, audio_channels, sample_rate):
        timebase = int(round(fps))
        ntsc_str = "TRUE" if is_ntsc else "FALSE"
        total_frames = max(1, int(round(total_dur_sec * fps)))
        fname = os.path.basename(orig_path)
        file_url = "./" + urllib.parse.quote(fname)
        markers_xml = []
        with open(csv_path, "w", encoding="utf-8-sig", newline="") as cf:
            writer = csv.writer(cf, delimiter="\t")
            writer.writerow(["Marker Name", "Description", "In", "Out", "Duration", "Marker Type"])
            for idx, m in enumerate(markers, 1):
                in_f = int(round(m["src_in"] * fps))
                out_f = int(round(m["src_out"] * fps))
                comm = m["comment"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                m_name = f"Phrase #{idx}"
                markers_xml.append(
                    f'<marker><name>{m_name}</name><comment>{comm}</comment>'
                    f'<in>{in_f}</in><out>{out_f}</out>'
                    f'<color><alpha>255</alpha><red>65</red><green>185</green><blue>110</blue></color></marker>'
                )
                tc_in = sec_to_tc(m["src_in"], fps)
                tc_out = sec_to_tc(m["src_out"], fps)
                tc_dur = sec_to_tc(max(0.0, m["src_out"] - m["src_in"]), fps)
                writer.writerow([m_name, m["comment"], tc_in, tc_out, tc_dur, "Comment"])
        markers_block = "".join(markers_xml)
        file_block = (
            f'<file id="file-1"><name>{fname}</name><pathurl>{file_url}</pathurl>'
            f'<rate><timebase>{timebase}</timebase><ntsc>{ntsc_str}</ntsc></rate>'
            f'<duration>{total_frames}</duration>'
            f'<media><video><samplecharacteristics><width>{width}</width><height>{height}</height></samplecharacteristics></video>'
            f'<audio><samplecharacteristics><depth>16</depth><samplerate>{sample_rate}</samplerate></samplecharacteristics>'
            f'<channelcount>{audio_channels}</channelcount></audio></media></file>'
        )
        v_clip = (
            f'<clipitem id="vclip-full"><name>{fname}</name><duration>{total_frames}</duration>'
            f'<rate><timebase>{timebase}</timebase><ntsc>{ntsc_str}</ntsc></rate>'
            f'<start>0</start><end>{total_frames}</end><in>0</in><out>{total_frames}</out>'
            f'{file_block}{markers_block}<sourcetrack><mediatype>video</mediatype><trackindex>1</trackindex></sourcetrack></clipitem>'
        )
        a_tracks = []
        for ch in range(audio_channels):
            tr_num = ch + 1
            a_tracks.append(
                f'<track><clipitem id="aclip-full-ch{tr_num}"><name>{fname}</name><duration>{total_frames}</duration>'
                f'<rate><timebase>{timebase}</timebase><ntsc>{ntsc_str}</ntsc></rate>'
                f'<start>0</start><end>{total_frames}</end><in>0</in><out>{total_frames}</out>'
                f'<file id="file-1"/><sourcetrack><mediatype>audio</mediatype><trackindex>{tr_num}</trackindex></sourcetrack></clipitem></track>'
            )
        xml_content = (
            '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4">\n'
            f'<sequence><name>{os.path.splitext(fname)[0]}_MARKERS</name><duration>{total_frames}</duration>'
            f'<rate><timebase>{timebase}</timebase><ntsc>{ntsc_str}</ntsc></rate>'
            f'{markers_block}'
            f'<media><video><format><samplecharacteristics><width>{width}</width><height>{height}</height></samplecharacteristics></format>'
            f'<track>{v_clip}</track></video>'
            f'<audio>{"".join(a_tracks)}</audio></media></sequence>\n</xmeml>'
        )
        with open(xml_path, "w", encoding="utf-8") as xf:
            xf.write(xml_content)
    def merge_edl_chunks(self, edl_folder, chunks_folder, interviews_folder, fps, standard_override, delete_part_edls):
        parts = sorted(glob.glob(os.path.join(edl_folder, "*_part_*_clean.edl")))
        if not parts:
            return (edl_folder, "Частичные EDL не найдены.")
        grp = {}
        for p in parts:
            m = re.match(r"^(.+)_part_(\d+)_clean\.edl$", os.path.basename(p))
            if m:
                grp.setdefault(m.group(1), []).append((int(m.group(2)), p))
        tc_re = re.compile(r"^\d{3}\s+\S+\s+\S+\s+\S+\s+(\d{2}:\d{2}:\d{2}[:;]\d{2})\s+(\d{2}:\d{2}:\d{2}[:;]\d{2})\s+")
        summ = []
        for bn, items in grp.items():
            items.sort(key=lambda x: x[0])
            orig = next((os.path.join(interviews_folder, bn + e) for e in (".mp4",".MOV",".mov",".MP4",".mxf",".MXF",".mkv",".avi",".mts",".m2ts") if os.path.exists(os.path.join(interviews_folder, bn + e))), os.path.join(interviews_folder, f"{bn}.mp4"))
            std, fcm, f_fps, tot_dur, w, h, a_ch, s_rate = self._probe_full(orig, fps, standard_override)
            offs, run = {}, 0.0
            for idx in range(items[-1][0] + 1):
                offs[idx] = run
                cm = glob.glob(os.path.join(chunks_folder, f"{bn}_part_{idx:04d}.*"))
                try:
                    run += float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", cm[0]], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout.strip()) if cm else 25.0
                except Exception:
                    run += 25.0
            markers_data = []
            for pidx, ep in items:
                off = offs.get(pidx, pidx * 25.0)
                with open(ep, "r", encoding="utf-8") as f:
                    ls = f.readlines()
                for i, l in enumerate(ls):
                    mt = tc_re.match(l.strip())
                    if mt:
                        si, so = self._tc_to_sec(mt.group(1), f_fps) + off, self._tc_to_sec(mt.group(2), f_fps) + off
                        comm = next((ls[i+k].strip() for k in range(1, 4) if i+k < len(ls) and ls[i+k].startswith("* COMMENT:")), "")
                        clean_comm = comm.replace("* COMMENT:", "").strip()
                        markers_data.append({"src_in": si, "src_out": so, "comment": clean_comm})
                if delete_part_edls and os.path.exists(ep):
                    os.remove(ep)
            xml_fp = os.path.join(edl_folder, f"{bn}_{std}_{f_fps}fps_MARKERS.xml")
            csv_fp = os.path.join(edl_folder, f"{bn}_{std}_{f_fps}fps_SPEECH_MARKERS.csv")
            is_ntsc = (std == "NTSC") or (abs(f_fps - 23.976) < 0.05)
            self._write_markers_xml_and_csv(xml_fp, csv_fp, orig, markers_data, f_fps, is_ntsc, tot_dur, w, h, a_ch, s_rate)
            summ.append(f"{bn} [{std}/{f_fps}fps/{a_ch}ch]: {len(markers_data)} маркеров -> XML и CSV готовы")
        return (edl_folder, "\n".join(summ))