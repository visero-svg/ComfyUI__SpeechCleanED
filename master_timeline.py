import copy
import urllib.parse
import xml.etree.ElementTree as ET
from .utils import os, glob
class MasterTimelineBuilder:
    OUTPUT_NODE = True
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "final_edit_folder": ("STRING", {"default": "N:/Video AI/READY_FOR_EDIT"}),
                "master_fps": ("FLOAT", {"default": 25.0, "min": 1.0, "max": 120.0, "step": 0.01}),
                "gap_between_clips_sec": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 10.0, "step": 0.5}),
            },
            "optional": {
                "package_done_signal": ("STRING", {"forceInput": True}),
            }
        }
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("master_xml_path", "master_summary")
    FUNCTION = "build_master_xml"
    CATEGORY = "VideoEditing/Logging"
    def _parse_single_xml(self, xml_path, subfolder_name):
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
            seq = root.find("sequence")
            if seq is None:
                return None
            dur = int(seq.findtext("duration", "0"))
            rate = seq.find("rate")
            tb = int(rate.findtext("timebase", "25")) if rate is not None else 25
            ntsc = rate.findtext("ntsc", "FALSE") if rate is not None else "FALSE"
            v_clip = seq.find(".//video/track/clipitem")
            if v_clip is None:
                return None
            file_el = v_clip.find("file")
            fname = file_el.findtext("name", "unknown.mp4") if file_el is not None else "unknown.mp4"
            abs_vid = os.path.abspath(os.path.join(os.path.dirname(xml_path), fname)).replace("\\", "/")
            if not abs_vid.startswith("/"):
                abs_vid = "/" + abs_vid
            rel_url = "file://localhost" + urllib.parse.quote(abs_vid, safe="/:")
            w, h, a_ch, s_rate = 1920, 1080, 2, 48000
            if file_el is not None:
                sc_v = file_el.find(".//video/samplecharacteristics")
                if sc_v is not None:
                    w = int(sc_v.findtext("width", "1920"))
                    h = int(sc_v.findtext("height", "1080"))
                aud_el = file_el.find(".//audio")
                if aud_el is not None:
                    a_ch = int(aud_el.findtext("channelcount", "2"))
                    sc_a = aud_el.find("samplecharacteristics")
                    if sc_a is not None:
                        s_rate = int(sc_a.findtext("samplerate", "48000"))
                else:
                    a_ch = 0
            marker_els = v_clip.findall("marker")
            if not marker_els:
                marker_els = seq.findall("marker")
            markers_xml = "".join([ET.tostring(m, encoding="unicode") for m in marker_els])
            return {
                "fname": fname, "rel_url": rel_url, "dur": dur, "tb": tb, "ntsc": ntsc,
                "w": w, "h": h, "a_ch": a_ch, "s_rate": s_rate,
                "markers_xml": markers_xml, "marker_els": marker_els
            }
        except Exception:
            return None
    def _shift_markers_for_seq(self, marker_els, offset_frames, prefix=""):
        shifted = []
        for m in marker_els:
            mc = copy.deepcopy(m)
            in_el = mc.find("in")
            out_el = mc.find("out")
            name_el = mc.find("name")
            if in_el is not None and in_el.text and in_el.text.isdigit():
                in_el.text = str(int(in_el.text) + offset_frames)
            if out_el is not None and out_el.text and out_el.text.isdigit():
                out_el.text = str(int(out_el.text) + offset_frames)
            if prefix and name_el is not None and name_el.text:
                name_el.text = f"{prefix}{name_el.text}"
            shifted.append(ET.tostring(mc, encoding="unicode"))
        return "".join(shifted)
    def build_master_xml(self, final_edit_folder, master_fps, gap_between_clips_sec, package_done_signal=""):
        voice_dir = os.path.join(final_edit_folder, "Voice")
        broll_dir = os.path.join(final_edit_folder, "B-Roll")
        voice_xmls = sorted(glob.glob(os.path.join(voice_dir, "*.xml"))) if os.path.isdir(voice_dir) else []
        broll_xmls = sorted(glob.glob(os.path.join(broll_dir, "*.xml"))) if os.path.isdir(broll_dir) else []
        voice_items = [x for x in (self._parse_single_xml(p, "Voice") for p in voice_xmls) if x]
        broll_items = [x for x in (self._parse_single_xml(p, "B-Roll") for p in broll_xmls) if x]
        if not voice_items and not broll_items:
            return ("", "Нет XML файлов в Voice или B-Roll для сборки мастер-таймлайна.")
        first = voice_items[0] if voice_items else broll_items[0]
        tb, ntsc, w, h = first["tb"], first["ntsc"], first["w"], first["h"]
        gap_frames = int(round(gap_between_clips_sec * tb))
        v1_clips, v2_clips = [], []
        a1_clips, a2_clips = [], []
        voice_bin_clips, broll_bin_clips = [], []
        seq_markers = []
        file_idx = 0
        cursor_v1 = 0
        for item in voice_items:
            file_idx += 1
            fid = f"master-file-{file_idx}"
            dur = item["dur"]
            st, en = cursor_v1, cursor_v1 + dur
            rate_xml = f'<rate><timebase>{item["tb"]}</timebase><ntsc>{item["ntsc"]}</ntsc></rate>'
            a_med = f'<audio><samplecharacteristics><depth>16</depth><samplerate>{item["s_rate"]}</samplerate></samplecharacteristics><channelcount>{item["a_ch"]}</channelcount></audio>' if item["a_ch"] > 0 else ""
            f_def = (
                f'<file id="{fid}"><name>{item["fname"]}</name><pathurl>{item["rel_url"]}</pathurl>'
                f'{rate_xml}<duration>{dur}</duration>'
                f'<media><video><samplecharacteristics>{rate_xml}<width>{item["w"]}</width><height>{item["h"]}</height></samplecharacteristics></video>{a_med}</media></file>'
            )
            voice_bin_clips.append(f'<clip id="bin-v-{file_idx}"><name>{item["fname"]}</name><duration>{dur}</duration>{rate_xml}{f_def}{item["markers_xml"]}</clip>')
            # Переносим метки на сам мастер-таймлайн со смещением st
            seq_markers.append(self._shift_markers_for_seq(item["marker_els"], st))
            v_id = f"v1-clip-{file_idx}"
            a1_id = f"a1-clip-{file_idx}"
            a2_id = f"a2-clip-{file_idx}"
            links_xml = f'<link><linkclipref>{v_id}</linkclipref><mediatype>video</mediatype><trackindex>1</trackindex><clipindex>{file_idx}</clipindex></link>'
            if item["a_ch"] >= 1:
                links_xml += f'<link><linkclipref>{a1_id}</linkclipref><mediatype>audio</mediatype><trackindex>1</trackindex><clipindex>{file_idx}</clipindex></link>'
            if item["a_ch"] >= 2:
                links_xml += f'<link><linkclipref>{a2_id}</linkclipref><mediatype>audio</mediatype><trackindex>2</trackindex><clipindex>{file_idx}</clipindex></link>'
            v1_clips.append(
                f'<clipitem id="{v_id}"><name>{item["fname"]}</name><duration>{dur}</duration>{rate_xml}'
                f'<start>{st}</start><end>{en}</end><in>0</in><out>{dur}</out><file id="{fid}"/>{item["markers_xml"]}'
                f'<sourcetrack><mediatype>video</mediatype><trackindex>1</trackindex></sourcetrack>{links_xml}</clipitem>'
            )
            if item["a_ch"] >= 1:
                a1_clips.append(
                    f'<clipitem id="{a1_id}"><name>{item["fname"]}</name><duration>{dur}</duration>{rate_xml}'
                    f'<start>{st}</start><end>{en}</end><in>0</in><out>{dur}</out><file id="{fid}"/>'
                    f'<sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>{links_xml}</clipitem>'
                )
            if item["a_ch"] >= 2:
                a2_clips.append(
                    f'<clipitem id="{a2_id}"><name>{item["fname"]}</name><duration>{dur}</duration>{rate_xml}'
                    f'<start>{st}</start><end>{en}</end><in>0</in><out>{dur}</out><file id="{fid}"/>'
                    f'<sourcetrack><mediatype>audio</mediatype><trackindex>2</trackindex></sourcetrack>{links_xml}</clipitem>'
                )
            cursor_v1 = en + gap_frames
        cursor_v2 = 0
        for b_idx, item in enumerate(broll_items, 1):
            file_idx += 1
            fid = f"master-file-{file_idx}"
            dur = item["dur"]
            st, en = cursor_v2, cursor_v2 + dur
            rate_xml = f'<rate><timebase>{item["tb"]}</timebase><ntsc>{item["ntsc"]}</ntsc></rate>'
            a_med = f'<audio><samplecharacteristics><depth>16</depth><samplerate>{item["s_rate"]}</samplerate></samplecharacteristics><channelcount>{item["a_ch"]}</channelcount></audio>' if item["a_ch"] > 0 else ""
            f_def = (
                f'<file id="{fid}"><name>{item["fname"]}</name><pathurl>{item["rel_url"]}</pathurl>'
                f'{rate_xml}<duration>{dur}</duration>'
                f'<media><video><samplecharacteristics>{rate_xml}<width>{item["w"]}</width><height>{item["h"]}</height></samplecharacteristics></video>{a_med}</media></file>'
            )
            broll_bin_clips.append(f'<clip id="bin-b-{file_idx}"><name>{item["fname"]}</name><duration>{dur}</duration>{rate_xml}{f_def}{item["markers_xml"]}</clip>')
            # Добавляем метки B-Roll на линейку мастер-таймлайна с пометкой [B-Roll]
            seq_markers.append(self._shift_markers_for_seq(item["marker_els"], st, prefix="[B-Roll] "))
            v2_clips.append(
                f'<clipitem id="v2-clip-{b_idx}"><name>{item["fname"]}</name><duration>{dur}</duration>{rate_xml}'
                f'<start>{st}</start><end>{en}</end><in>0</in><out>{dur}</out><file id="{fid}"/>{item["markers_xml"]}'
                f'<sourcetrack><mediatype>video</mediatype><trackindex>1</trackindex></sourcetrack></clipitem>'
            )
            cursor_v2 = en + gap_frames
        total_seq_dur = max(cursor_v1, cursor_v2)
        seq_rate = f'<rate><timebase>{tb}</timebase><ntsc>{ntsc}</ntsc></rate>'
        all_seq_markers_xml = "".join(seq_markers)
        master_xml_path = os.path.join(final_edit_folder, "00_MASTER_EDIT_PROJECT.xml")
        xml_out = (
            '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4">\n<project><name>AI_PRE_EDIT_PROJECT</name><children>\n'
            f'<bin><name>01_Voice_Clips</name><children>{"".join(voice_bin_clips)}</children></bin>\n'
            f'<bin><name>02_B-Roll_Clips</name><children>{"".join(broll_bin_clips)}</children></bin>\n'
            f'<sequence><name>00_MASTER_TIMELINE</name><duration>{total_seq_dur}</duration>{seq_rate}'
            f'{all_seq_markers_xml}'
            f'<media><video><format><samplecharacteristics>{seq_rate}<width>{w}</width><height>{h}</height></samplecharacteristics></format>'
            f'<track>{"".join(v1_clips)}</track><track>{"".join(v2_clips)}</track></video>'
            f'<audio><track>{"".join(a1_clips)}</track><track>{"".join(a2_clips)}</track></audio></media></sequence>\n'
            '</children></project>\n</xmeml>'
        )
        with open(master_xml_path, "w", encoding="utf-8") as mf:
            mf.write(xml_out)
        summ = f"Собран мастер-проект: {master_xml_path}\nДорожка V1 (Речь): {len(voice_items)} клипов | Дорожка V2 (B-Roll банк): {len(broll_items)} клипов"
        return (master_xml_path, summ)