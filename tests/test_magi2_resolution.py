"""Devil MAGI-2 Resolution Selector: registration, six sizes, multiples of 16."""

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


# Official MAGI-2 540p / 720p, plus the MAGI-2-ComfyUI first-try size.
EXPECTED = {
    ("Wide (16:9)", "Quick test"): (640, 352, "640x352"),
    ("Wide (16:9)", "Good"): (896, 512, "896x512"),
    ("Wide (16:9)", "Best"): (1280, 720, "1280x720"),
    ("Vertical (9:16)", "Quick test"): (352, 640, "352x640"),
    ("Vertical (9:16)", "Good"): (512, 896, "512x896"),
    ("Vertical (9:16)", "Best"): (720, 1280, "720x1280"),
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
        self.assertEqual(spec["orientation"][0], ["Wide (16:9)", "Vertical (9:16)"])
        self.assertEqual(spec["orientation"][1]["default"], "Wide (16:9)")
        self.assertEqual(spec["quality"][0], ["Quick test", "Good", "Best"])
        self.assertEqual(spec["quality"][1]["default"], "Quick test")
        self.assertEqual(node.RETURN_TYPES[:2], ("INT", "INT"))
        self.assertEqual(node.RETURN_NAMES[:2], ("width", "height"))
        self.assertIn("640x352", node.DESCRIPTION)
        self.assertIn("896x512", node.DESCRIPTION)
        self.assertIn("1280x720", node.DESCRIPTION)
        self.assertIn("352x640", node.DESCRIPTION)
        self.assertIn("512x896", node.DESCRIPTION)
        self.assertIn("720x1280", node.DESCRIPTION)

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

    def test_all_six_outputs_are_exact(self):
        node = resolution.DevilMAGI2ResolutionSelector()
        self.assertEqual(len(EXPECTED), 6)
        for (orientation, quality), (width, height, label) in EXPECTED.items():
            with self.subTest(orientation=orientation, quality=quality):
                self.assertEqual(resolution.SIZES[(orientation, quality)], (width, height))
                self.assertEqual(resolution.resolve_size(orientation, quality), (width, height, label))
                self.assertEqual(node.select(orientation, quality), (width, height, label))

    def test_every_output_is_divisible_by_16(self):
        node = resolution.DevilMAGI2ResolutionSelector()
        for orientation in resolution.ORIENTATIONS:
            for quality in resolution.QUALITIES:
                width, height, label = node.select(orientation, quality)
                with self.subTest(orientation=orientation, quality=quality):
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
