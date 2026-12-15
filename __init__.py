from .sorter_splitter import RawFootageSorter, VideoChunkSplitter
from .speech_clean import BatchSpeechCleanEDL
from .edl_merger import EDLChunkMerger
from .broll_cleaner import BatchBrollMarkersCSV, FolderCleaner
from .status_monitor import PipelineStatusMonitor
from .packager import EditPackagerNode
from .marker_optimizer import MarkerPauseOptimizer
from .master_timeline import MasterTimelineBuilder
NODE_CLASS_MAPPINGS = {
    "RawFootageSorter": RawFootageSorter,
    "VideoChunkSplitter": VideoChunkSplitter,
    "BatchSpeechCleanEDL": BatchSpeechCleanEDL,
    "EDLChunkMerger": EDLChunkMerger,
    "BatchBrollMarkersCSV": BatchBrollMarkersCSV,
    "FolderCleaner": FolderCleaner,
    "PipelineStatusMonitor": PipelineStatusMonitor,
    "EditPackagerNode": EditPackagerNode,
    "MarkerPauseOptimizer": MarkerPauseOptimizer,
    "MasterTimelineBuilder": MasterTimelineBuilder,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "RawFootageSorter": "Raw Footage Sorter (Sony / DJI)",
    "VideoChunkSplitter": "Video Chunk Splitter (Pre-ASR)",
    "BatchSpeechCleanEDL": "Batch Speech Clean (EDL)",
    "EDLChunkMerger": "EDL/XML Chunk Merger (Full Timeline)",
    "BatchBrollMarkersCSV": "Batch B-Roll Visual Logging (CSV/XML)",
    "FolderCleaner": "Temp Folders Cleaner (Chunks / Interviews / B-Roll)",
    "PipelineStatusMonitor": "Pipeline Status & Volume Monitor",
    "EditPackagerNode": "Final Edit Packager (Voice & B-Roll)",
    "MarkerPauseOptimizer": "Marker Pause Optimizer (YouTube / Reels)",
    "MasterTimelineBuilder": "Master Timeline XML Builder (Premiere Pro)",
}