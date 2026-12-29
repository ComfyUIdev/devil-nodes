"""Devil MAGI-2 Resolution Selector: registration, 18 sizes, multiples of 16."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


resolution = load("devil_magi2_resolution", "py/magi2_resolution.py")


def _load_pack(name):
    spec = importlib.util.spec_from_file_location(
        name,
        ROOT / "__init__.py",
        submodule_search_locations=[str(ROOT)],
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _install_h3_stubs():
    """H3 is a V3 node; pack import needs a stub comfy_api when ComfyUI is absent."""
    if "comfy_api.latest" in sys.modules:
        return

    class Schema:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    class NodeOutput:
        def __init__(self, *args, **kwargs):
            self.args = args

    def _socket(type_name):
        class Socket:
            @staticmethod
            def Input(*args, **kwargs):
                rec = types.SimpleNamespace(args=args, kwargs=kwargs, socket=type_name)
                rec.id = args[0] if args else kwargs.get("id")
                return rec

            @staticmethod
            def Output(*args, **kwargs):
                rec = types.SimpleNamespace(args=args, kwargs=kwargs, socket=type_name)
                return rec

        return Socket

    class Autogrow:
        class TemplatePrefix:
            def __init__(self, input, prefix, min, max):
                self.input = input
                self.prefix = prefix
                self.min = min
                self.max = max

        @staticmethod
        def Input(*args, **kwargs):
            rec = types.SimpleNamespace(args=args, kwargs=kwargs, socket="AUTOGROW")
            rec.id = args[0] if args else kwargs.get("id")
            return rec

    class MultiType:
        @staticmethod
        def Input(*args, **kwargs):
            rec = types.SimpleNamespace(args=args, kwargs=kwargs, socket="MULTI")
            rec.id = args[0] if args else kwargs.get("id")
            return rec

    io_ns = types.SimpleNamespace(
        Schema=Schema,
        ComfyNode=type("ComfyNode", (), {}),
        NodeOutput=NodeOutput,
        Autogrow=Autogrow,
        MultiType=MultiType,
        Model=_socket("MODEL"),
        Clip=_socket("CLIP"),
        Vae=_socket("VAE"),
        String=_socket("STRING"),
        Int=_socket("INT"),
        Float=_socket("FLOAT"),
        Boolean=_socket("BOOLEAN"),
        Combo=_socket("COMBO"),
        Image=_socket("IMAGE"),
        Audio=_socket("AUDIO"),
        Video=_socket("VIDEO"),
        Conditioning=_socket("CONDITIONING"),
        Latent=_socket("LATENT"),
    )
    latest = types.ModuleType("comfy_api.latest")
    latest.io = io_ns
    latest.ComfyExtension = type("ComfyExtension", (), {})
    api = types.ModuleType("comfy_api")
    api.latest = latest
    sys.modules["comfy_api"] = api
    sys.modules["comfy_api.latest"] = latest


ASPECT_LABELS = [
    "16:9 (Wide)",
    "9:16 (Vertical)",
    "4:3",
    "3:4",
    "1:1 (Square)",
    "21:9 (Cinematic)",
]

# Copied from SandAI-org/MAGI-2 inference/pipeline/pipeline.py SIZES.
OFFICIAL_SIZES = {
    "540p": {
        "16:9 (Wide)": (896, 512),
        "9:16 (Vertical)": (512, 896),
        "4:3": (832, 624),
        "3:4": (624, 832),
        "1:1 (Square)": (720, 720),
        "21:9 (Cinematic)": (1120, 480),
    },
    "720p": {
        "16:9 (Wide)": (1280, 720),
        "9:16 (Vertical)": (720, 1280),
        "4:3": (1120, 832),
        "3:4": (832, 1120),
        "1:1 (Square)": (960, 960),
        "21:9 (Cinematic)": (1472, 640),
    },
}

EXPECTED = {
    ("16:9 (Wide)", "Quick test"): (640, 352, "640x352"),
    ("16:9 (Wide)", "Good"): (896, 512, "896x512"),
    ("16:9 (Wide)", "Best"): (1280, 720, "1280x720"),
    ("9:16 (Vertical)", "Quick test"): (352, 640, "352x640"),
    ("9:16 (Vertical)", "Good"): (512, 896, "512x896"),
    ("9:16 (Vertical)", "Best"): (720, 1280, "720x1280"),
    ("4:3", "Quick test"): (576, 432, "576x432"),
    ("4:3", "Good"): (832, 624, "832x624"),
    ("4:3", "Best"): (1120, 832, "1120x832"),
    ("3:4", "Quick test"): (432, 576, "432x576"),
    ("3:4", "Good"): (624, 832, "624x832"),
    ("3:4", "Best"): (832, 1120, "832x1120"),
    ("1:1 (Square)", "Quick test"): (480, 480, "480x480"),
    ("1:1 (Square)", "Good"): (720, 720, "720x720"),
    ("1:1 (Square)", "Best"): (960, 960, "960x960"),
    ("21:9 (Cinematic)", "Quick test"): (672, 288, "672x288"),
    ("21:9 (Cinematic)", "Good"): (1120, 480, "1120x480"),
    ("21:9 (Cinematic)", "Best"): (1472, 640, "1472x640"),
}


class Magi2ResolutionTests(unittest.TestCase):
    def test_module_id_category_and_display_name(self):
        self.assertEqual(resolution.NODE_ID, "DevilMAGI2ResolutionSelector")
        self.assertEqual(resolution.DISPLAY_NAME, "Devil MAGI-2 Resolution Selector")
        self.assertEqual(resolution.CATEGORY, "Devil Nodes/MAGI-2")
        node = resolution.NODE_CLASS_MAPPINGS["DevilMAGI2ResolutionSelector"]
        self.assertIs(node, resolution.DevilMAGI2ResolutionSelector)
        self.assertEqual(node.CATEGORY, "Devil Nodes/MAGI-2")
        self.assertEqual(
            resolution.NODE_DISPLAY_NAME_MAPPINGS["DevilMAGI2ResolutionSelector"],
            "Devil MAGI-2 Resolution Selector",
        )
        spec = node.INPUT_TYPES()["required"]
        self.assertEqual(spec["aspect_ratio"][0], ASPECT_LABELS)
        self.assertEqual(spec["aspect_ratio"][1]["default"], "16:9 (Wide)")
        self.assertNotIn("orientation", spec)
        self.assertEqual(spec["quality"][0], ["Quick test", "Good", "Best"])
        self.assertEqual(spec["quality"][1]["default"], "Quick test")
        self.assertEqual(node.RETURN_TYPES[:2], ("INT", "INT"))
        self.assertEqual(node.RETURN_NAMES[:2], ("width", "height"))
        for _key, (width, height, label) in EXPECTED.items():
            self.assertIn(label, node.DESCRIPTION)
            self.assertIn(label, spec["quality"][1]["tooltip"])
            self.assertEqual(label, f"{width}x{height}")

    def test_pack_registers_the_node_without_an_entrypoint(self):
        _install_h3_stubs()
        module = _load_pack("devil_nodes_magi2_resolution_pack")
        self.assertIn("DevilMAGI2ResolutionSelector", module.NODE_CLASS_MAPPINGS)
        self.assertEqual(
            module.NODE_DISPLAY_NAME_MAPPINGS["DevilMAGI2ResolutionSelector"],
            "Devil MAGI-2 Resolution Selector",
        )
        self.assertFalse(hasattr(module, "comfy_entrypoint"))
        cls = module.NODE_CLASS_MAPPINGS["DevilMAGI2ResolutionSelector"]
        self.assertEqual(cls.CATEGORY, "Devil Nodes/MAGI-2")

    def test_all_eighteen_outputs_are_exact(self):
        node = resolution.DevilMAGI2ResolutionSelector()
        self.assertEqual(len(EXPECTED), 18)
        self.assertEqual(len(resolution.SIZES), 18)
        for (aspect_ratio, quality), (width, height, label) in EXPECTED.items():
            with self.subTest(aspect_ratio=aspect_ratio, quality=quality):
                self.assertEqual(resolution.SIZES[(aspect_ratio, quality)], (width, height))
                self.assertEqual(resolution.resolve_size(aspect_ratio, quality), (width, height, label))
                self.assertEqual(node.select(aspect_ratio, quality), (width, height, label))

    def test_good_and_best_equal_official_sizes(self):
        for aspect_ratio in ASPECT_LABELS:
            with self.subTest(aspect_ratio=aspect_ratio, quality="Good"):
                self.assertEqual(
                    resolution.SIZES[(aspect_ratio, "Good")],
                    OFFICIAL_SIZES["540p"][aspect_ratio],
                )
            with self.subTest(aspect_ratio=aspect_ratio, quality="Best"):
                self.assertEqual(
                    resolution.SIZES[(aspect_ratio, "Best")],
                    OFFICIAL_SIZES["720p"][aspect_ratio],
                )

    def test_every_output_is_divisible_by_16(self):
        node = resolution.DevilMAGI2ResolutionSelector()
        for aspect_ratio in resolution.ASPECT_RATIOS:
            for quality in resolution.QUALITIES:
                width, height, label = node.select(aspect_ratio, quality)
                with self.subTest(aspect_ratio=aspect_ratio, quality=quality):
                    self.assertEqual(width % 16, 0)
                    self.assertEqual(height % 16, 0)
                    self.assertEqual(label, f"{width}x{height}")

    def test_defaults_are_wide_quick_test(self):
        node = resolution.DevilMAGI2ResolutionSelector()
        self.assertEqual(node.select(), (640, 352, "640x352"))

    def test_source_hardcodes_the_table(self):
        text = (ROOT / "py" / "magi2_resolution.py").read_text(encoding="utf-8")
        self.assertIn("SIZES = {", text)
        self.assertNotIn("megapixel", text.lower())
        init = (ROOT / "__init__.py").read_text(encoding="utf-8")
        self.assertIn("magi2_resolution", init)
        self.assertNotIn("def comfy_entrypoint", init)


if __name__ == "__main__":
    unittest.main()
