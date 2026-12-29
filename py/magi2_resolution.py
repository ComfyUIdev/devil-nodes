"""Devil MAGI-2 Resolution Selector.

Pick an official MAGI-2 aspect ratio, then Quick test, Good, or Best. The
node returns the matching width and height. Good and Best are copied from
SandAI-org/MAGI-2 ``SIZES`` (540p and 720p). Quick test for 16:9 and 9:16
is the MAGI-2-ComfyUI first-try size. Quick test for the other ratios is a
hardcoded ~0.22 MP size on the 16 px grid. Every side is a multiple of 16,
the Wan 2.2 VAE spatial stride.
"""

from __future__ import annotations

NODE_ID = "DevilMAGI2ResolutionSelector"
DISPLAY_NAME = "Devil MAGI-2 Resolution Selector"
CATEGORY = "Devil Nodes/MAGI-2"

ASPECT_RATIOS = [
    "16:9 (Wide)",
    "9:16 (Vertical)",
    "4:3",
    "3:4",
    "1:1 (Square)",
    "21:9 (Cinematic)",
]
QUALITIES = ["Quick test", "Good", "Best"]

# Hardcoded MAGI-2 sizes. Do not compute these at runtime.
# Good / Best match inference/pipeline/pipeline.py SIZES exactly.
# Quick test 16:9 / 9:16: MAGI-2-ComfyUI first-try 640x352 / 352x640.
# Quick test other ratios: nearest exact-ratio size on the 16 px grid to
# 640*352 = 225280 pixels (~0.22 MP).
SIZES = {
    ("16:9 (Wide)", "Quick test"): (640, 352),
    ("16:9 (Wide)", "Good"): (896, 512),
    ("16:9 (Wide)", "Best"): (1280, 720),
    ("9:16 (Vertical)", "Quick test"): (352, 640),
    ("9:16 (Vertical)", "Good"): (512, 896),
    ("9:16 (Vertical)", "Best"): (720, 1280),
    ("4:3", "Quick test"): (576, 432),
    ("4:3", "Good"): (832, 624),
    ("4:3", "Best"): (1120, 832),
    ("3:4", "Quick test"): (432, 576),
    ("3:4", "Good"): (624, 832),
    ("3:4", "Best"): (832, 1120),
    ("1:1 (Square)", "Quick test"): (480, 480),
    ("1:1 (Square)", "Good"): (720, 720),
    ("1:1 (Square)", "Best"): (960, 960),
    ("21:9 (Cinematic)", "Quick test"): (672, 288),
    ("21:9 (Cinematic)", "Good"): (1120, 480),
    ("21:9 (Cinematic)", "Best"): (1472, 640),
}

DEFAULT_ASPECT_RATIO = ASPECT_RATIOS[0]
DEFAULT_QUALITY = QUALITIES[0]


def resolve_size(aspect_ratio, quality):
    """Return ``(width, height, label)`` for one aspect ratio and quality."""
    key = (aspect_ratio, quality)
    if key not in SIZES:
        aspect_ratio = DEFAULT_ASPECT_RATIO
        quality = DEFAULT_QUALITY
        key = (aspect_ratio, quality)
    width, height = SIZES[key]
    return width, height, f"{width}x{height}"


class DevilMAGI2ResolutionSelector:
    CATEGORY = "Devil Nodes/MAGI-2"
    DESCRIPTION = (
        "Pick a MAGI-2 width and height from aspect ratio and quality. "
        "16:9 Quick test 640x352, Good 896x512, Best 1280x720. "
        "9:16 Quick test 352x640, Good 512x896, Best 720x1280. "
        "4:3 Quick test 576x432, Good 832x624, Best 1120x832. "
        "3:4 Quick test 432x576, Good 624x832, Best 832x1120. "
        "1:1 Quick test 480x480, Good 720x720, Best 960x960. "
        "21:9 Quick test 672x288, Good 1120x480, Best 1472x640. "
        "Good is official MAGI-2 540p. Best is official MAGI-2 720p. "
        "Every side is a multiple of 16."
    )
    SEARCH_ALIASES = [
        "magi-2",
        "magi2",
        "resolution",
        "width",
        "height",
        "540p",
        "720p",
        "aspect ratio",
    ]
    RETURN_TYPES = ("INT", "INT", "STRING")
    RETURN_NAMES = ("width", "height", "label")
    FUNCTION = "select"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "aspect_ratio": (
                    ASPECT_RATIOS,
                    {
                        "default": DEFAULT_ASPECT_RATIO,
                        "tooltip": (
                            "Official MAGI-2 ratios: 16:9, 9:16, 4:3, 3:4, 1:1, 21:9."
                        ),
                    },
                ),
                "quality": (
                    QUALITIES,
                    {
                        "default": DEFAULT_QUALITY,
                        "tooltip": (
                            "Quick test ~0.22 MP. Good is official 540p. Best is official 720p. "
                            "16:9: 640x352 / 896x512 / 1280x720. "
                            "9:16: 352x640 / 512x896 / 720x1280. "
                            "4:3: 576x432 / 832x624 / 1120x832. "
                            "3:4: 432x576 / 624x832 / 832x1120. "
                            "1:1: 480x480 / 720x720 / 960x960. "
                            "21:9: 672x288 / 1120x480 / 1472x640."
                        ),
                    },
                ),
            }
        }

    def select(self, aspect_ratio=DEFAULT_ASPECT_RATIO, quality=DEFAULT_QUALITY):
        width, height, label = resolve_size(aspect_ratio, quality)
        return (width, height, label)


NODE_CLASS_MAPPINGS = {
    NODE_ID: DevilMAGI2ResolutionSelector,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    NODE_ID: DISPLAY_NAME,
}

__all__ = [
    "NODE_ID",
    "DISPLAY_NAME",
    "CATEGORY",
    "ASPECT_RATIOS",
    "QUALITIES",
    "SIZES",
    "DevilMAGI2ResolutionSelector",
    "resolve_size",
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
]
