from datetime import datetime
from .utils import os
class PipelineStatusMonitor:
    OUTPUT_NODE = True
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "history_folder": ("STRING", {"default": "N:/Video AI/history"}),
            },
            "optional": {
                "sort_info": ("STRING", {"forceInput": True}),
                "speech_info": ("STRING", {"forceInput": True}),
                "merge_info": ("STRING", {"forceInput": True}),
                "broll_info": ("STRING", {"forceInput": True}),
                "clean_info": ("STRING", {"forceInput": True}),
            }
        }
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("full_report",)
    FUNCTION = "show_status"
    CATEGORY = "VideoEditing/Logging"
    def show_status(self, history_folder, sort_info="", speech_info="", merge_info="", broll_info="", clean_info=""):
        os.makedirs(history_folder, exist_ok=True)
        now_str = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        sections = [
            f"=== ОТЧЕТ ЗАПУСКА ОТ {now_str} ===",
            "\n=== 1. СОРТИРОВКА И ГРОМКОСТЬ (SONY / DJI) ===",
            sort_info or "Нет данных",
            "\n=== 2. РАСПОЗНАВАНИЕ МОНОЛОГА И ЧИСТКА ===",
            speech_info or "Нет данных",
            "\n=== 3. СБОРКА ИТОГОВЫХ XML / EDL ===",
            merge_info or "Нет данных",
            "\n=== 4. СБОРКА МАСТЕР-ПРОЕКТА ===",
            broll_info or "Нет данных",
            "\n=== 5. ОЧИСТКА ВРЕМЕННЫХ ПАПОК И OUTPUT ===",
            clean_info or "Нет данных",
        ]
        report = "\n".join(sections)
        rep_path = os.path.join(history_folder, f"report_{now_str}.txt")
        with open(rep_path, "w", encoding="utf-8") as f:
            f.write(report)
        return {"ui": {"text": [report]}, "result": (report,)}