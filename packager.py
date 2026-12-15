from .utils import os, re, glob, shutil
class EditPackagerNode:
    OUTPUT_NODE = True
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "raw_source_folder": ("STRING", {"default": "N:/Video AI/raw_cards"}),
                "output_folder": ("STRING", {"default": "N:/Video AI/output"}),
                "final_edit_folder": ("STRING", {"default": "N:/Video AI/READY_FOR_EDIT"}),
            },
            "optional": {
                "speech_done_signal": ("STRING", {"forceInput": True}),
                "broll_done_signal": ("STRING", {"forceInput": True}),
            }
        }
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("final_edit_folder", "package_summary")
    FUNCTION = "package_for_edit"
    CATEGORY = "VideoEditing/Logging"
    def _find_source_video(self, src_dir, base_name):
        exts = (".mp4", ".mov", ".mxf", ".mkv", ".avi", ".mts", ".m2ts")
        for f in os.listdir(src_dir):
            fp = os.path.join(src_dir, f)
            if os.path.isfile(fp) and f.lower().endswith(exts):
                if os.path.splitext(f)[0] == base_name:
                    return fp
        return None
    def package_for_edit(self, raw_source_folder, output_folder, final_edit_folder, speech_done_signal="", broll_done_signal=""):
        voice_dir = os.path.join(final_edit_folder, "Voice")
        broll_dir = os.path.join(final_edit_folder, "B-Roll")
        os.makedirs(voice_dir, exist_ok=True)
        os.makedirs(broll_dir, exist_ok=True)
        for extra_sub in ("photo", "music", "обложка"):
            os.makedirs(os.path.join(final_edit_folder, extra_sub), exist_ok=True)
        if not os.path.isdir(raw_source_folder) or not os.path.isdir(output_folder):
            return (final_edit_folder, "Ошибка: не найдена папка исходников или папка output.")
        xml_files = sorted(glob.glob(os.path.join(output_folder, "*.xml")))
        if not xml_files:
            return (final_edit_folder, "XML-файлы для упаковки не найдены.")
        v_cnt, b_cnt = 0, 0
        logs = []
        for xml_path in xml_files:
            xml_name = os.path.basename(xml_path)
            is_broll = xml_name.endswith("_BROLL_MARKERS.xml")
            is_voice = xml_name.endswith("_MARKERS.xml") and not is_broll
            if not (is_broll or is_voice):
                continue
            # Извлекаем чистое имя исходника до тега стандарта (_PAL_, _NTSC_, _CUSTOM_)
            m = re.match(r"^(.+?)_(?:PAL|NTSC|CUSTOM)_[\d.]+fps_", xml_name)
            base_name = m.group(1) if m else os.path.splitext(xml_name)[0]
            src_video = self._find_source_video(raw_source_folder, base_name)
            target_sub = broll_dir if is_broll else voice_dir
            sub_label = "B-Roll" if is_broll else "Voice"
            # Копируем XML
            shutil.copy2(xml_path, os.path.join(target_sub, xml_name))
            # Копируем оригинал видео без изменений (если найден)
            if src_video and os.path.exists(src_video):
                vid_name = os.path.basename(src_video)
                dst_vid = os.path.join(target_sub, vid_name)
                if not os.path.exists(dst_vid):
                    shutil.copy2(src_video, dst_vid)
                logs.append(f"[{sub_label}] {vid_name} + {xml_name}")
            else:
                logs.append(f"[{sub_label}] {xml_name} (оригинал видео не найден)")
            if is_broll:
                b_cnt += 1
            else:
                v_cnt += 1
        header = f"Упаковано в {final_edit_folder} (Voice: {v_cnt}, B-Roll: {b_cnt}):"
        return (final_edit_folder, header + "\n" + "\n".join(logs))