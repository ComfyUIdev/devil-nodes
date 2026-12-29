"""Devil MAGI-2 Resolution Selector.

Pick Wide or Vertical, then Quick test, Good, or Best. The node returns the
matching MAGI-2 width and height. Sizes are a fixed table: official MAGI-2
540p and 720p for Good and Best, and the MAGI-2-ComfyUI first-try size for
Quick test. Every side is a multiple of 16, the Wan 2.2 VAE spatial stride.
"""

from __future__ import annotations

NODE_ID = "DevilMAGI2ResolutionSelector"
DISPLAY_NAME = "Devil MAGI-2 Resolution Selector"
CATEGORY = "Devil Nodes/MAGI-2"

ORIENTATIONS = ["Wide (16:9)", "Vertical (9:16)"]
QUALITIES = ["Quick test", "Good", "Best"]

# Hardcoded MAGI-2 sizes. Do not compute these at runtime.
# Quick test is the MAGI-2-ComfyUI first-try size (~0.22 MP).
# Good is official MAGI-2 540p. Best is official MAGI-2 720p.
SIZES = {
    ("Wide (16:9)", "Quick test"): (640, 352),
    ("Wide (16:9)", "Good"): (896, 512),
    ("Wide (16:9)", "Best"): (1280, 720),
    ("Vertical (9:16)", "Quick test"): (352, 640),
    ("Vertical (9:16)", "Good"): (512, 896),
    ("Vertical (9:16)", "Best"): (720, 1280),
}

DEFAULT_ORIENTATION = ORIENTATIONS[0]
DEFAULT_QUALITY = QUALITIES[0]


def resolve_size(orientation, quality):
    """Return ``(width, height, label)`` for one orientation and quality."""
    key = (orientation, quality)
    if key not in SIZES:
        orientation = DEFAULT_ORIENTATION
        quality = DEFAULT_QUALITY
        key = (orientation, quality)
    width, height = SIZES[key]
    return width, height, f"{width}x{height}"


class DevilMAGI2ResolutionSelector:
    CATEGORY = "Devil Nodes/MAGI-2"
    DESCRIPTION = (
        "Pick a MAGI-2 width and height from orientation and quality. "
        "Wide Quick test 640x352, Good 896x512, Best 1280x720. "
        "Vertical Quick test 352x640, Good 512x896, Best 720x1280. "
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
    ]
    RETURN_TYPES = ("INT", "INT", "STRING")
    RETURN_NAMES = ("width", "height", "label")
    FUNCTION = "select"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "orientation": (
                    ORIENTATIONS,
                    {
                        "default": DEFAULT_ORIENTATION,
                        "tooltip": "Wide is 16:9. Vertical is 9:16.",
                    },
                ),
                "quality": (
                    QUALITIES,
                    {
                        "default": DEFAULT_QUALITY,
                        "tooltip": (
                            "Quick test 640x352 or 352x640. "
                            "Good 896x512 or 512x896 (540p). "
                            "Best 1280x720 or 720x1280 (720p)."
                        ),
                    },
                ),
            }
        }

    def select(self, orientation=DEFAULT_ORIENTATION, quality=DEFAULT_QUALITY):
        width, height, label = resolve_size(orientation, quality)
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
    "ORIENTATIONS",
    "QUALITIES",
    "SIZES",
    "DevilMAGI2ResolutionSelector",
    "resolve_size",
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
]
