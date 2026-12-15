import glob
import xml.etree.ElementTree as ET
from .utils import os
class MarkerPauseOptimizer:
    OUTPUT_NODE = True
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "final_edit_folder": ("STRING", {"default": "N:/Video AI/READY_FOR_EDIT"}),
                "pacing_preset": ([
                    "YouTube_Standard (0.55s)",
                    "Reels_Shorts (0.35s)",
                    "Calm_Podcast (0.85s)",
                    "Custom"
                ], {"default": "YouTube_Standard (0.55s)"}),
                "custom_max_gap_sec": ("FLOAT", {"default": 0.55, "min": 0.1, "max": 3.0, "step": 0.05}),
            },
            "optional": {
                "package_done_signal": ("STRING", {"forceInput": True}),
            }
        }
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("final_edit_folder", "optimize_summary")
    FUNCTION = "optimize_markers"
    CATEGORY = "VideoEditing/Logging"
    def _get_threshold_sec(self, preset, custom_val):
        if preset.startswith("Reels_Shorts"):
            return 0.35
        if preset.startswith("YouTube_Standard"):
            return 0.55
        if preset.startswith("Calm_Podcast"):
            return 0.85
        return custom_val
    def _is_cut_marker(self, marker_el):
        name = marker_el.findtext("name", "")
        return name.startswith("CUT")
    def _merge_marker_list(self, markers_list, max_gap_frames):
        if not markers_list:
            return []
        merged = [markers_list[0]]
        for curr in markers_list[1:]:
            prev = merged[-1]
            prev_is_cut = self._is_cut_marker(prev)
            curr_is_cut = self._is_cut_marker(curr)
            prev_out = int(prev.findtext("out", "0"))
            curr_in = int(curr.findtext("in", "0"))
            curr_out = int(curr.findtext("out", "0"))
            gap = curr_in - prev_out
            # Объединяем только соседние OK-маркеры (или соседние CUT), если пауза между ними короче порога
            if (prev_is_cut == curr_is_cut) and (gap <= max_gap_frames):
                prev_out_el = prev.find("out")
                if prev_out_el is not None:
                    prev_out_el.text = str(max(prev_out, curr_out))
                prev_comm_el = prev.find("comment")
                curr_comm = curr.findtext("comment", "").strip()
                if prev_comm_el is not None and curr_comm:
                    old_txt = (prev_comm_el.text or "").strip()
                    prev_comm_el.text = f"{old_txt} {curr_comm}".strip()
            else:
                merged.append(curr)
        # Перенумеровываем маркеры после объединения
        ok_n, cut_n = 0, 0
        for m in merged:
            name_el = m.find("name")
            if name_el is not None:
                if self._is_cut_marker(m):
                    cut_n += 1
                    name_el.text = f"CUT #{cut_n} (Оговорка)"
                else:
                    ok_n += 1
                    name_el.text = f"OK #{ok_n}"
        return merged
    def optimize_markers(self, final_edit_folder, pacing_preset, custom_max_gap_sec, package_done_signal=""):
        voice_dir = os.path.join(final_edit_folder, "Voice")
        if not os.path.isdir(voice_dir):
            return (final_edit_folder, "Папка Voice не найдена для оптимизации маркеров.")
        xml_files = sorted(glob.glob(os.path.join(voice_dir, "*.xml")))
        if not xml_files:
            return (final_edit_folder, "XML-файлы в Voice не найдены.")
        max_gap_sec = self._get_threshold_sec(pacing_preset, custom_max_gap_sec)
        logs = [f"Режим темпа: {pacing_preset} (порог склейки пауз: {max_gap_sec}s)"]
        for xp in xml_files:
            try:
                tree = ET.parse(xp)
                root = tree.getroot()
                seq = root.find("sequence")
                if seq is None:
                    continue
                rate = seq.find("rate")
                tb = int(rate.findtext("timebase", "25")) if rate is not None else 25
                max_gap_frames = int(round(max_gap_sec * tb))
                v_clip = seq.find(".//video/track/clipitem")
                orig_markers = v_clip.findall("marker") if v_clip is not None else []
                before_cnt = len(orig_markers)
                if before_cnt > 1:
                    optimized = self._merge_marker_list(orig_markers, max_gap_frames)
                    # Обновляем маркеры внутри клипа
                    for old_m in orig_markers:
                        v_clip.remove(old_m)
                    for new_m in optimized:
                        v_clip.append(new_m)
                    # Обновляем маркеры на самой секвенции
                    for old_sm in seq.findall("marker"):
                        seq.remove(old_sm)
                    import copy
                    for new_m in optimized:
                        seq.append(copy.deepcopy(new_m))
                    tree.write(xp, encoding="utf-8", xml_declaration=True)
                    logs.append(f"{os.path.basename(xp)}: {before_cnt} -> {len(optimized)} маркеров")
                else:
                    logs.append(f"{os.path.basename(xp)}: {before_cnt} маркеров (без изменений)")
            except Exception as e:
                logs.append(f"Ошибка {os.path.basename(xp)}: {e}")
        return (final_edit_folder, "\n".join(logs))