"""Devil MAGI-2 Video RefMods.

Reusable, named, pre-encoded VIDEO references for MAGI-2. Create trims a
clip, encodes it through the installed MAGI-2-ComfyUI nodes, and writes one
``.safetensors`` file. Load picks up to four of those files. Apply merges
them into ``MAGI2_REF_SPEC`` / ``MAGI2_REF_LATENTS``. Reference Control
adjusts latents that already exist.

The MAGI-2 pack is looked up only when a node runs, through ComfyUI's
``nodes.NODE_CLASS_MAPPINGS``. This module never imports that pack, so
devil-nodes still loads when it is missing.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import re
import tempfile
from pathlib import Path

NODE_CREATE_ID = "DevilMAGI2VideoRefModCreate"
NODE_LOAD_ID = "DevilMAGI2VideoRefModLoad"
NODE_APPLY_ID = "DevilMAGI2VideoRefModApply"
NODE_CONTROL_ID = "DevilMAGI2ReferenceControl"

DISPLAY_CREATE = "Devil MAGI-2 Video RefMod Create"
DISPLAY_LOAD = "Devil MAGI-2 Video RefMod Load"
DISPLAY_APPLY = "Devil MAGI-2 Video RefMod Apply"
DISPLAY_CONTROL = "Devil MAGI-2 Reference Control"

CATEGORY = "Devil Nodes/MAGI-2"

FORMAT_TAG = "devil-magi2-video-refmod"
FORMAT_VERSION = "1"
FOLDER_NAME = "devil_magi2_refmods"
PACK_URL = "https://github.com/alisson-anjos/MAGI-2-ComfyUI"
MEDIA_NODE_ID = "MAGI2W4A8ReferenceMedia"
ENCODE_NODE_ID = "MAGI2W4A8EncodeReferences"

TYPE_REFMOD = "DEVIL_MAGI2_VIDEO_REFMOD"
TYPE_REFMODS = "DEVIL_MAGI2_VIDEO_REFMODS"
TYPE_SPEC = "MAGI2_REF_SPEC"
TYPE_LATENTS = "MAGI2_REF_LATENTS"

NONE_CHOICE = "None"
LOAD_SLOTS = 4
CONTROL_SLOTS = 10
MAX_VIDEOS = 10
MAX_IMAGES = 50
MAX_STANDALONE_AUDIOS = 10
MIN_CLIP_SECONDS = 2.0
MAX_CLIP_SECONDS = 30.0
MAX_TOTAL_SECONDS = 60.0
SECONDS_SLACK = 0.1
REFERENCE_FPS = 12.5
VAE_TEMPORAL = 4
VAE_SPATIAL = 16
AUDIO_LATENT_FPS = 44100 / 1024
FULL_PIXELS = 896 * 512

SIZE_FULL = "Full (0.46 MP)"
SIZE_COMPRESSED = "Compressed (0.23 MP)"
SIZE_CHOICES = [
    SIZE_FULL,
    SIZE_COMPRESSED,
    "Compressed (0.11 MP)",
    "Compressed (0.06 MP)",
]
SIZE_PIXELS = {
    SIZE_FULL: 896 * 512,
    SIZE_COMPRESSED: 640 * 352,
    "Compressed (0.11 MP)": 448 * 256,
    "Compressed (0.06 MP)": 320 * 192,
}
# 1.5.0 labels. Pixel budgets stay the same; only the names changed.
LEGACY_SIZE_LABELS = {
    "Full ~896x512 area": SIZE_FULL,
    "Compressed ~640x352 area": SIZE_COMPRESSED,
    "Compressed ~448x256 area": "Compressed (0.11 MP)",
    "Compressed ~320x192 area": "Compressed (0.06 MP)",
}
SIZE_TOOLTIP = (
    "Pixel budget for the trimmed clip. The source aspect ratio is preserved; "
    "the frame is fitted on a 16 px grid. Portrait, square, and landscape clips "
    "use the same budgets."
)

MISSING_VAE = "(install MAGI-2-ComfyUI)"
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_LOG = logging.getLogger("devil-nodes")

# Tests replace these. Production leaves them as None and uses ComfyUI.
_FOLDER_PATHS = None
_NODE_MAPPINGS = None
_MODELS_DIR_OVERRIDE = None


class Magi2RefModError(RuntimeError):
    """Friendly error for a missing pack, a changed data shape, or a limit."""


def set_test_hooks(folder_paths=None, node_mappings=None, models_dir=None):
    """Point folder and node lookups at fakes. Tests call this."""
    global _FOLDER_PATHS, _NODE_MAPPINGS, _MODELS_DIR_OVERRIDE
    _FOLDER_PATHS = folder_paths
    _NODE_MAPPINGS = node_mappings
    _MODELS_DIR_OVERRIDE = models_dir


def reset_test_hooks():
    set_test_hooks(None, None, None)


def _folder_paths_mod():
    if _FOLDER_PATHS is not None:
        return _FOLDER_PATHS
    try:
        import folder_paths

        return folder_paths
    except Exception:
        return None


def _models_dir():
    if _MODELS_DIR_OVERRIDE is not None:
        return Path(_MODELS_DIR_OVERRIDE)
    paths = _folder_paths_mod()
    if paths is not None:
        models_dir = getattr(paths, "models_dir", None)
        if models_dir:
            return Path(models_dir)
    return Path(tempfile.gettempdir()) / "devil-nodes-models"


def register_refmod_folder():
    """Register ``models/devil_magi2_refmods`` with ComfyUI when it is present."""
    folder = _models_dir() / FOLDER_NAME
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        _LOG.warning("could not create %s: %s", folder, exc)
    paths = _folder_paths_mod()
    if paths is None:
        return folder
    mapping = getattr(paths, "folder_names_and_paths", None)
    if not isinstance(mapping, dict):
        return folder
    extensions = {".safetensors"}
    current = mapping.get(FOLDER_NAME)
    if current is None:
        mapping[FOLDER_NAME] = ([str(folder)], extensions)
        return folder
    roots, exts = current
    roots = list(roots)
    if str(folder) not in roots:
        roots.append(str(folder))
    mapping[FOLDER_NAME] = (roots, set(exts) | extensions)
    return folder


def refmod_dir():
    return register_refmod_folder()


def _path_is_inside(path, root):
    """True when ``path`` resolves inside ``root``. Follows symlinks."""
    if not path or not root:
        return False
    try:
        path_real = os.path.realpath(str(path))
        root_real = os.path.realpath(str(root))
        if not path_real or not root_real:
            return False
        return os.path.commonpath([path_real, root_real]) == root_real
    except (OSError, ValueError):
        return False


def _append_root(roots, value):
    if value:
        roots.append(str(value))


def _allowed_media_roots():
    """ComfyUI input/output/temp, the RefMod folder, and this module's temp subdir."""
    roots = []
    paths = _folder_paths_mod()
    if paths is not None:
        for getter_name in ("get_input_directory", "get_output_directory", "get_temp_directory"):
            getter = getattr(paths, getter_name, None)
            if callable(getter):
                try:
                    _append_root(roots, getter())
                except Exception:
                    pass
        for attr in ("input_directory", "output_directory", "temp_directory"):
            _append_root(roots, getattr(paths, attr, None))
    _append_root(roots, refmod_dir())
    mapping = getattr(paths, "folder_names_and_paths", None) if paths is not None else None
    if isinstance(mapping, dict):
        current = mapping.get(FOLDER_NAME)
        if current:
            entries = current[0] if isinstance(current, (list, tuple)) and current else current
            if isinstance(entries, (list, tuple)):
                for entry in entries:
                    _append_root(roots, entry)
            else:
                _append_root(roots, entries)
    _append_root(roots, _temp_dir())
    unique = []
    seen = set()
    for root in roots:
        real = os.path.realpath(root)
        if real not in seen:
            seen.add(real)
            unique.append(real)
    return unique


def require_allowed_media_path(path, what="Reference file"):
    """Resolve ``path`` and require it to sit in an allowed ComfyUI root."""
    text = str(path or "").strip()
    if not text:
        raise Magi2RefModError(f"{what} path is empty.")
    real = os.path.realpath(text)
    for root in _allowed_media_roots():
        if _path_is_inside(real, root):
            return Path(real)
    raise Magi2RefModError(
        f"{what} must stay inside ComfyUI's input, output, or temp folders, "
        f"or models/{FOLDER_NAME}."
    )


def guard_existing_media_path(path, what="Reference file"):
    """Keep placeholder names. Existing files must resolve inside the allowed roots."""
    text = str(path)
    if Path(text).is_file():
        require_allowed_media_path(text, what)
    return text


def _refmod_roots():
    roots = [str(refmod_dir())]
    paths = _folder_paths_mod()
    mapping = getattr(paths, "folder_names_and_paths", None) if paths is not None else None
    if isinstance(mapping, dict):
        current = mapping.get(FOLDER_NAME)
        if current:
            entries = current[0] if isinstance(current, (list, tuple)) and current else current
            if isinstance(entries, (list, tuple)):
                roots.extend(str(entry) for entry in entries if entry)
            elif entries:
                roots.append(str(entries))
    unique = []
    seen = set()
    for root in roots:
        real = os.path.realpath(root)
        if real not in seen:
            seen.add(real)
            unique.append(real)
    return unique


def require_refmod_file(path, name=None):
    """Return ``path`` only when it resolves inside a RefMod folder."""
    label = name or Path(str(path)).name
    real = os.path.realpath(str(path))
    for root in _refmod_roots():
        if _path_is_inside(real, root):
            return Path(real)
    raise Magi2RefModError(
        f"Video RefMod {label} must stay inside models/{FOLDER_NAME}."
    )


def list_refmod_files():
    names = []
    folder = refmod_dir()
    paths = _folder_paths_mod()
    if paths is not None and hasattr(paths, "get_filename_list"):
        try:
            names = [str(name) for name in paths.get_filename_list(FOLDER_NAME)]
        except Exception:
            names = []
    if not names and folder.is_dir():
        names = sorted(path.name for path in folder.glob("*.safetensors"))
    cleaned = []
    for name in names:
        base = Path(str(name)).name
        if base.endswith(".safetensors") and base not in cleaned:
            cleaned.append(base)
    return cleaned


def sanitize_name(name):
    text = str(name or "").strip()
    if text.lower().endswith(".safetensors"):
        text = text[: -len(".safetensors")]
    if not _NAME_RE.match(text):
        raise Magi2RefModError(
            "Video RefMod name must be 1-64 characters: letters, digits, dot, "
            "underscore, or hyphen, and it must start with a letter or digit."
        )
    return text


def canonical_size(size):
    """Return the current size label, or None when ``size`` is unknown.

    Accepts the 1.5.1 megapixel labels and the 1.5.0 landscape-looking labels.
    """
    text = str(size or "")
    if text in SIZE_PIXELS:
        return text
    return LEGACY_SIZE_LABELS.get(text)


def validate_span(start_seconds, end_seconds):
    try:
        start = float(start_seconds)
        end = float(end_seconds)
    except (TypeError, ValueError) as exc:
        raise Magi2RefModError("start_seconds and end_seconds must be numbers.") from exc
    if start < 0:
        raise Magi2RefModError(f"start_seconds must be 0 or greater (got {start:g}).")
    span = end - start
    if span < MIN_CLIP_SECONDS - 1e-6 or span > MAX_CLIP_SECONDS + 1e-6:
        raise Magi2RefModError(
            f"MAGI-2 video references must be {MIN_CLIP_SECONDS:g}-{MAX_CLIP_SECONDS:g} s. "
            f"The trim {start:g}s to {end:g}s is {span:g} s."
        )
    return start, end, span


def area_resize(width, height, max_pixels, multiple=VAE_SPATIAL):
    """Fit ``width`` x ``height`` on a 16 px grid inside ``max_pixels``."""
    width = max(1, int(width))
    height = max(1, int(height))
    limit = min(width * height, int(max_pixels))
    if width % multiple == 0 and height % multiple == 0 and width * height <= limit:
        return width, height
    scale = math.sqrt(limit / float(width * height))
    ideal_w = width * scale / multiple
    ideal_h = height * scale / multiple
    cells = max(1, limit // (multiple * multiple))
    best = None
    best_key = None
    w_floor = max(1, int(math.floor(ideal_w)))
    w_ceil = max(1, int(math.ceil(ideal_w)))
    h_floor = max(1, int(math.floor(ideal_h)))
    h_ceil = max(1, int(math.ceil(ideal_h)))
    candidates = set()
    for cell_w in {w_floor, w_ceil}:
        for cell_h in {h_floor, h_ceil}:
            if cell_w * cell_h <= cells:
                candidates.add((cell_w, cell_h))
        if cell_w <= cells:
            candidates.add((cell_w, max(1, min(int(math.ceil(ideal_h)), cells // cell_w))))
    for cell_h in {h_floor, h_ceil}:
        if cell_h <= cells:
            candidates.add((max(1, min(int(math.ceil(ideal_w)), cells // cell_h)), cell_h))
    if not candidates:
        candidates.add((1, max(1, cells)))
    src_ratio = width / float(height)
    for cell_w, cell_h in candidates:
        ratio = cell_w / float(cell_h)
        key = (abs(math.log(ratio / src_ratio)), -(cell_w * cell_h))
        if best_key is None or key < best_key:
            best_key = key
            best = (cell_w, cell_h)
    return best[0] * multiple, best[1] * multiple


def pixel_frames_for_latent(latent_frames):
    frames = int(latent_frames)
    if frames <= 0:
        return 0
    return 1 + (frames - 1) * VAE_TEMPORAL


def latent_frames_for_pixels(pixel_frames):
    frames = int(pixel_frames)
    if frames <= 0:
        return 0
    padded = frames + ((1 - frames) % VAE_TEMPORAL)
    return 1 + (padded - 1) // VAE_TEMPORAL


def seconds_for_latent_frames(latent_frames, fps=REFERENCE_FPS):
    pixels = pixel_frames_for_latent(latent_frames)
    if pixels <= 0:
        return 0.0
    return pixels / float(fps)


def _as_video_latent(tensor):
    import torch

    if not torch.is_tensor(tensor):
        raise Magi2RefModError(
            "A MAGI-2 video reference latent must be a tensor. "
            "The MAGI-2-ComfyUI pack may have changed its MAGI2_REF_LATENTS shape."
        )
    value = tensor.detach()
    if value.ndim == 5 and int(value.shape[0]) == 1:
        value = value[0]
    if value.ndim != 4:
        raise Magi2RefModError(
            f"A MAGI-2 video reference latent must be [C, T, H, W] (got shape {tuple(tensor.shape)}). "
            "The MAGI-2-ComfyUI pack may have changed its MAGI2_REF_LATENTS shape."
        )
    return value.contiguous()


def _as_audio_latent(tensor):
    import torch

    if tensor is None:
        return None
    if not torch.is_tensor(tensor):
        raise Magi2RefModError(
            "A MAGI-2 audio reference latent must be a tensor. "
            "The MAGI-2-ComfyUI pack may have changed its MAGI2_REF_LATENTS shape."
        )
    value = tensor.detach()
    if value.ndim == 3 and int(value.shape[0]) == 1:
        value = value[0]
    if value.ndim != 2:
        raise Magi2RefModError(
            f"A MAGI-2 audio reference latent must be [T, C] (got shape {tuple(tensor.shape)}). "
            "The MAGI-2-ComfyUI pack may have changed its MAGI2_REF_LATENTS shape."
        )
    return value.contiguous()


def soften_video_latent(latent, strength):
    """Blend a video latent toward a spatially downsampled-upsampled copy.

    ``strength`` 1 keeps the original. ``strength`` 0 is the soft copy.
    """
    import torch
    import torch.nn.functional as F

    value = _as_video_latent(latent)
    weight = float(strength)
    if weight >= 1.0:
        return value.clone()
    if weight < 0.0:
        weight = 0.0
    channels, frames, height, width = (int(dim) for dim in value.shape)
    work = value.permute(1, 0, 2, 3).to(dtype=torch.float32)
    small_h = max(1, height // 2)
    small_w = max(1, width // 2)
    down = F.interpolate(work, size=(small_h, small_w), mode="bilinear", align_corners=False)
    up = F.interpolate(down, size=(height, width), mode="bilinear", align_corners=False)
    soft = up.permute(1, 0, 2, 3).to(dtype=value.dtype)
    if weight <= 0.0:
        return soft.contiguous()
    mixed = value.to(dtype=torch.float32) * weight + soft.to(dtype=torch.float32) * (1.0 - weight)
    return mixed.to(dtype=value.dtype).contiguous()


def _node_mappings():
    if _NODE_MAPPINGS is not None:
        return _NODE_MAPPINGS
    try:
        import nodes
    except Exception as exc:
        raise Magi2RefModError(
            "Devil MAGI-2 Video RefMods need ComfyUI and the MAGI-2-ComfyUI pack "
            f"({PACK_URL}). ComfyUI's node registry is not available ({exc})."
        ) from exc
    mapping = getattr(nodes, "NODE_CLASS_MAPPINGS", None)
    if not isinstance(mapping, dict):
        raise Magi2RefModError(
            "Devil MAGI-2 Video RefMods need ComfyUI's NODE_CLASS_MAPPINGS. "
            f"Install MAGI-2-ComfyUI from {PACK_URL} and restart ComfyUI."
        )
    return mapping


def require_alisson_node(node_id):
    mapping = _node_mappings()
    cls = mapping.get(node_id)
    if cls is None:
        raise Magi2RefModError(
            f"Devil MAGI-2 Video RefMods need the MAGI-2-ComfyUI pack ({PACK_URL}). "
            f"Node {node_id} is not loaded. Install that pack, restart ComfyUI, and try again."
        )
    return cls


def _encoder_choices(kind):
    try:
        cls = require_alisson_node(ENCODE_NODE_ID)
        spec = cls.INPUT_TYPES()
        required = spec.get("required") or {}
        entry = required.get(kind)
        if isinstance(entry, (list, tuple)) and entry:
            options = entry[0]
            if isinstance(options, (list, tuple)) and options:
                return [str(item) for item in options]
    except Exception:
        pass
    return [MISSING_VAE]


def _call_node(cls, kwargs):
    try:
        instance = cls()
    except Exception as exc:
        raise Magi2RefModError(
            f"Could not create MAGI-2 node {getattr(cls, '__name__', cls)} ({exc}). "
            f"The MAGI-2-ComfyUI pack at {PACK_URL} may have changed."
        ) from exc
    method_name = getattr(cls, "FUNCTION", None)
    method = getattr(instance, method_name, None) if method_name else None
    if method is None:
        for candidate in ("build", "encode"):
            method = getattr(instance, candidate, None)
            if method is not None:
                break
    if method is None:
        raise Magi2RefModError(
            f"MAGI-2 node {getattr(cls, '__name__', cls)} has no build/encode method. "
            f"The MAGI-2-ComfyUI pack at {PACK_URL} may have changed."
        )
    try:
        result = method(**kwargs)
    except TypeError as exc:
        raise Magi2RefModError(
            f"MAGI-2 node {getattr(cls, '__name__', cls)} rejected its inputs ({exc}). "
            f"The MAGI-2-ComfyUI pack at {PACK_URL} may have changed."
        ) from exc
    if isinstance(result, tuple):
        if not result:
            raise Magi2RefModError(
                f"MAGI-2 node {getattr(cls, '__name__', cls)} returned an empty result."
            )
        return result[0]
    return result


def validate_spec(spec, what="MAGI2_REF_SPEC"):
    if not isinstance(spec, dict) or "groups" not in spec:
        raise Magi2RefModError(
            f"{what} must be a dict with a 'groups' list of file paths. "
            f"The MAGI-2-ComfyUI pack at {PACK_URL} may have changed."
        )
    groups = spec["groups"]
    if not isinstance(groups, list):
        raise Magi2RefModError(
            f"{what} 'groups' must be a list. "
            f"The MAGI-2-ComfyUI pack at {PACK_URL} may have changed."
        )
    cleaned = []
    for group in groups:
        if not isinstance(group, dict):
            raise Magi2RefModError(
                f"{what} groups must be objects with image_path, video_path, or audio_path."
            )
        item = {}
        for key in ("image_path", "video_path", "audio_path"):
            if group.get(key):
                item[key] = guard_existing_media_path(group[key], f"{what} {key}")
        if not item:
            raise Magi2RefModError(f"{what} has an empty reference group.")
        if "image_path" in item and len(item) != 1:
            raise Magi2RefModError(f"{what} image groups cannot also carry video or audio.")
        cleaned.append(item)
    return {"groups": cleaned}


def validate_latents(latents, what="MAGI2_REF_LATENTS"):
    if not isinstance(latents, dict):
        raise Magi2RefModError(
            f"{what} must be a dict with ref_images, ref_videos, ref_audios, and audio_parents. "
            f"The MAGI-2-ComfyUI pack at {PACK_URL} may have changed."
        )
    missing = [key for key in ("ref_images", "ref_videos", "ref_audios", "audio_parents") if key not in latents]
    if missing:
        raise Magi2RefModError(
            f"{what} is missing {', '.join(missing)}. "
            f"The MAGI-2-ComfyUI pack at {PACK_URL} may have changed."
        )
    images = list(latents.get("ref_images") or [])
    videos = [_as_video_latent(item) for item in (latents.get("ref_videos") or [])]
    audios = [_as_audio_latent(item) for item in (latents.get("ref_audios") or [])]
    parents = [int(item) for item in (latents.get("audio_parents") or [])]
    if len(parents) != len(audios):
        raise Magi2RefModError(
            f"{what} audio_parents length {len(parents)} does not match ref_audios length {len(audios)}."
        )
    groups = latents.get("groups")
    out = {
        "ref_images": images,
        "ref_videos": videos,
        "ref_audios": audios,
        "audio_parents": parents,
        "groups": list(groups) if isinstance(groups, list) else [],
    }
    return out


def split_groups(groups):
    images, videos, audios, parents = [], [], [], []
    for group in groups:
        if "image_path" in group:
            images.append(group["image_path"])
        elif "video_path" in group:
            videos.append(group["video_path"])
        if "audio_path" in group:
            audios.append(group["audio_path"])
            parents.append(len(videos) - 1 if "video_path" in group else -1)
    return images, videos, audios, parents


def count_spec(spec):
    groups = spec.get("groups") or []
    images, videos, audios, parents = split_groups(groups)
    standalone = sum(1 for parent in parents if parent < 0)
    return {
        "images": len(images),
        "videos": len(videos),
        "audios": len(audios),
        "standalone_audios": standalone,
        "video_paths": videos,
    }


def enforce_limits(spec, durations=None):
    counts = count_spec(spec)
    if counts["images"] > MAX_IMAGES:
        raise Magi2RefModError(
            f"MAGI-2 supports at most {MAX_IMAGES} reference images (got {counts['images']})."
        )
    if counts["videos"] > MAX_VIDEOS:
        raise Magi2RefModError(
            f"MAGI-2 supports at most {MAX_VIDEOS} reference videos (got {counts['videos']})."
        )
    if counts["standalone_audios"] > MAX_STANDALONE_AUDIOS:
        raise Magi2RefModError(
            f"MAGI-2 supports at most {MAX_STANDALONE_AUDIOS} standalone reference audios "
            f"(got {counts['standalone_audios']})."
        )
    seconds = list(durations or [])
    if not seconds:
        seconds = [_probe_seconds(path) for path in counts["video_paths"]]
    known = [value for value in seconds if value is not None]
    for value in known:
        if value < MIN_CLIP_SECONDS - SECONDS_SLACK or value > MAX_CLIP_SECONDS + SECONDS_SLACK:
            raise Magi2RefModError(
                f"MAGI-2 reference videos must be {MIN_CLIP_SECONDS:g}-{MAX_CLIP_SECONDS:g} s "
                f"(got {value:.2f} s)."
            )
    total = sum(known)
    slack = SECONDS_SLACK * max(1, len(known))
    if known and total > MAX_TOTAL_SECONDS + slack:
        raise Magi2RefModError(
            f"MAGI-2 reference videos can total at most {MAX_TOTAL_SECONDS:g} s "
            f"(got {total:.2f} s)."
        )
    return counts


def _probe_seconds(path):
    try:
        import av
    except Exception:
        return None
    if not Path(str(path)).is_file():
        return None
    path = require_allowed_media_path(path, "Reference video")
    try:
        with av.open(str(path)) as container:
            if container.duration is not None:
                return float(container.duration) / 1_000_000.0
            stream = next((item for item in container.streams if item.type == "video"), None)
            if stream is not None and stream.duration is not None and stream.time_base is not None:
                return float(stream.duration * stream.time_base)
    except Exception:
        return None
    return None


def _temp_dir():
    paths = _folder_paths_mod()
    if paths is not None and hasattr(paths, "get_temp_directory"):
        try:
            folder = Path(paths.get_temp_directory()) / FOLDER_NAME
            folder.mkdir(parents=True, exist_ok=True)
            return folder
        except Exception:
            pass
    folder = Path(tempfile.gettempdir()) / FOLDER_NAME
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _frames_from_video(video):
    """Return ``(frames_uint8[T,H,W,3], fps, audio_or_none, source_label)``."""
    import numpy as np
    import torch

    if video is None:
        raise Magi2RefModError("Connect a VIDEO to Devil MAGI-2 Video RefMod Create.")
    if isinstance(video, (str, Path)):
        return _decode_video_file(require_allowed_media_path(video, "VIDEO"))
    if hasattr(video, "get_components"):
        components = video.get_components()
        images = getattr(components, "images", None)
        fps = float(getattr(components, "frame_rate", REFERENCE_FPS) or REFERENCE_FPS)
        audio = getattr(components, "audio", None)
        frames = _images_to_uint8(images)
        source = "VIDEO"
        if hasattr(video, "get_stream_source"):
            try:
                src = video.get_stream_source()
                if isinstance(src, (str, Path)):
                    source = str(src)
            except Exception:
                source = "VIDEO"
        return frames, fps, audio, source
    if isinstance(video, dict) and "images" in video:
        fps = float(video.get("frame_rate") or video.get("fps") or REFERENCE_FPS)
        return _images_to_uint8(video["images"]), fps, video.get("audio"), "VIDEO"
    if torch.is_tensor(video):
        return _images_to_uint8(video), REFERENCE_FPS, None, "VIDEO"
    if hasattr(video, "save_to"):
        out = _temp_dir() / f"src_{hashlib.sha256(str(id(video)).encode()).hexdigest()[:12]}.mp4"
        video.save_to(str(out))
        return _decode_video_file(out)
    raise Magi2RefModError(
        f"Unsupported VIDEO input of type {type(video).__name__}. Connect ComfyUI Load Video."
    )


def _images_to_uint8(images):
    import numpy as np
    import torch

    if images is None:
        raise Magi2RefModError("VIDEO frames are missing.")
    if torch.is_tensor(images):
        array = images.detach().cpu()
        if array.ndim == 4 and int(array.shape[-1]) in (3, 4):
            rgb = array[..., :3]
        elif array.ndim == 4 and int(array.shape[1]) in (3, 4):
            rgb = array[:, :3].permute(0, 2, 3, 1)
        else:
            raise Magi2RefModError(f"VIDEO frames have shape {tuple(array.shape)}, expected [T, H, W, 3].")
        if rgb.dtype != torch.uint8:
            rgb = rgb.to(dtype=torch.float32).clamp(0, 1).mul(255).round().to(torch.uint8)
        return rgb.numpy()
    array = np.asarray(images)
    if array.ndim != 4 or array.shape[-1] not in (3, 4):
        raise Magi2RefModError(f"VIDEO frames have shape {array.shape}, expected [T, H, W, 3].")
    rgb = array[..., :3]
    if rgb.dtype != np.uint8:
        rgb = np.clip(rgb, 0, 1)
        if rgb.max() <= 1.0:
            rgb = np.rint(rgb * 255.0)
        rgb = rgb.astype(np.uint8)
    return rgb


def _decode_video_file(path):
    import av
    import numpy as np

    path = require_allowed_media_path(path, "Reference video")
    if not path.is_file():
        raise Magi2RefModError(f"Reference video not found: {path}")
    frames = []
    fps = REFERENCE_FPS
    audio = None
    with av.open(str(path)) as container:
        stream = next((item for item in container.streams if item.type == "video"), None)
        if stream is None:
            raise Magi2RefModError(f"{path} has no video stream.")
        if stream.average_rate:
            fps = float(stream.average_rate)
        for frame in container.decode(stream):
            frames.append(frame.to_ndarray(format="rgb24"))
        audio_stream = next((item for item in container.streams if item.type == "audio"), None)
        if audio_stream is not None:
            chunks = []
            sample_rate = int(audio_stream.rate or 44100)
            for frame in container.decode(audio_stream):
                chunks.append(frame.to_ndarray())
            if chunks:
                wave = np.concatenate(chunks, axis=-1)
                audio = {"waveform": wave, "sample_rate": sample_rate}
    if not frames:
        raise Magi2RefModError(f"Could not decode any frames from {path}.")
    return np.stack(frames, axis=0), fps, audio, str(path)


def _trim_frames(frames, fps, start, end):
    import numpy as np

    fps = float(fps) if fps else REFERENCE_FPS
    start_i = max(0, int(round(start * fps)))
    end_i = min(int(frames.shape[0]), int(round(end * fps)))
    if end_i <= start_i:
        raise Magi2RefModError("The trim window contains no frames.")
    return np.ascontiguousarray(frames[start_i:end_i]), fps


def _resize_frames(frames, max_pixels):
    import numpy as np
    from PIL import Image

    height, width = int(frames.shape[1]), int(frames.shape[2])
    new_w, new_h = area_resize(width, height, max_pixels)
    if (new_w, new_h) == (width, height):
        return frames, new_w, new_h
    out = np.empty((frames.shape[0], new_h, new_w, 3), dtype=np.uint8)
    for index in range(frames.shape[0]):
        image = Image.fromarray(frames[index], mode="RGB")
        out[index] = np.asarray(image.resize((new_w, new_h), Image.Resampling.LANCZOS))
    return out, new_w, new_h


def _resample_fps(frames, src_fps, dst_fps=REFERENCE_FPS):
    import numpy as np

    src_fps = float(src_fps) if src_fps else dst_fps
    if abs(src_fps - dst_fps) < 1e-3 or frames.shape[0] <= 1:
        return frames, src_fps if frames.shape[0] <= 1 else dst_fps
    duration = frames.shape[0] / src_fps
    count = max(1, int(round(duration * dst_fps)))
    indexes = [min(frames.shape[0] - 1, int(round(i * src_fps / dst_fps))) for i in range(count)]
    return np.ascontiguousarray(frames[indexes]), dst_fps


def _audio_dict_to_numpy(audio):
    import numpy as np
    import torch

    if audio is None:
        return None, None
    if isinstance(audio, dict):
        wave = audio.get("waveform")
        rate = int(audio.get("sample_rate") or 44100)
    else:
        wave = audio
        rate = 44100
    if wave is None:
        return None, None
    if torch.is_tensor(wave):
        array = wave.detach().cpu().numpy()
    else:
        array = np.asarray(wave)
    if array.ndim == 3:
        array = array[0]
    if array.ndim == 1:
        array = array[None, :]
    if array.ndim != 2:
        raise Magi2RefModError(f"AUDIO waveform has shape {array.shape}, expected [C, S] or [B, C, S].")
    if array.shape[0] > array.shape[1] and array.shape[1] <= 8:
        array = array.T
    return array.astype(np.float32), rate


def _trim_audio(audio, start, duration):
    wave, rate = _audio_dict_to_numpy(audio)
    if wave is None:
        return None
    start_i = max(0, int(round(start * rate)))
    end_i = min(wave.shape[-1], int(round((start + duration) * rate)))
    if end_i <= start_i:
        return None
    return {"waveform": wave[:, start_i:end_i], "sample_rate": rate}


def write_mp4(path, frames, fps, audio=None):
    import av
    import numpy as np

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    height, width = int(frames.shape[1]), int(frames.shape[2])
    rate = max(1, int(round(float(fps))))
    container = av.open(str(path), mode="w")
    try:
        stream = container.add_stream("libx264", rate=rate)
        stream.codec_context.width = width
        stream.codec_context.height = height
        stream.codec_context.pix_fmt = "yuv420p"
        audio_stream = None
        wave = None
        sample_rate = 44100
        if audio is not None:
            wave, sample_rate = _audio_dict_to_numpy(audio)
            if wave is not None:
                audio_stream = container.add_stream("aac", rate=int(sample_rate))
                audio_stream.layout = "stereo" if wave.shape[0] > 1 else "mono"
        for image in frames:
            frame = av.VideoFrame.from_ndarray(np.ascontiguousarray(image), format="rgb24")
            for packet in stream.encode(frame):
                container.mux(packet)
        for packet in stream.encode():
            container.mux(packet)
        if audio_stream is not None and wave is not None:
            if wave.shape[0] == 1 and audio_stream.layout.name == "stereo":
                wave = np.repeat(wave, 2, axis=0)
            if wave.shape[0] > 2:
                wave = wave[:2]
            pcm = np.clip(wave, -1.0, 1.0)
            frame = av.AudioFrame.from_ndarray(pcm, format="fltp", layout=audio_stream.layout.name)
            frame.sample_rate = int(sample_rate)
            for packet in audio_stream.encode(frame):
                container.mux(packet)
            for packet in audio_stream.encode():
                container.mux(packet)
    finally:
        container.close()
    return path


def _mp4_tensor(data):
    import numpy as np
    import torch

    array = np.frombuffer(data, dtype=np.uint8).copy()
    return torch.from_numpy(array)


def _tensor_bytes(tensor):
    import torch

    value = tensor.detach().cpu().contiguous()
    if value.dtype != torch.uint8:
        value = value.to(torch.uint8)
    return value.numpy().tobytes()


def save_refmod(path, payload):
    from safetensors.torch import save_file

    tensors = {
        "video_latent": _as_video_latent(payload["video_latent"]).cpu().contiguous(),
        "mp4": _mp4_tensor(payload["mp4_bytes"]),
    }
    audio = payload.get("audio_latent")
    if audio is not None:
        tensors["audio_latent"] = _as_audio_latent(audio).cpu().contiguous()
    metadata = {
        "format": FORMAT_TAG,
        "version": FORMAT_VERSION,
        "name": str(payload["name"]),
        "duration": f"{float(payload['duration']):.6f}",
        "fps": f"{float(payload['fps']):.6f}",
        "size": str(payload["size"]),
        "source": str(payload.get("source") or ""),
        "width": str(int(payload["width"])),
        "height": str(int(payload["height"])),
        "keep_audio": "1" if payload.get("has_audio") else "0",
        "has_audio": "1" if payload.get("has_audio") else "0",
    }
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    save_file(tensors, str(path), metadata=metadata)
    return path


def load_refmod_file(path):
    from safetensors import safe_open

    path = require_refmod_file(path)
    if not path.is_file():
        raise Magi2RefModError(f"Video RefMod file not found: {path}")
    with safe_open(str(path), framework="pt", device="cpu") as handle:
        metadata = handle.metadata() or {}
        keys = set(handle.keys())
        if "video_latent" not in keys or "mp4" not in keys:
            raise Magi2RefModError(
                f"{path.name} is not a Devil MAGI-2 Video RefMod (missing video_latent or mp4)."
            )
        video_latent = handle.get_tensor("video_latent")
        mp4 = handle.get_tensor("mp4")
        audio_latent = handle.get_tensor("audio_latent") if "audio_latent" in keys else None
    fmt = metadata.get("format")
    version = metadata.get("version")
    if fmt != FORMAT_TAG:
        raise Magi2RefModError(
            f"{path.name} is not a Devil MAGI-2 Video RefMod (format {fmt!r})."
        )
    if version != FORMAT_VERSION:
        raise Magi2RefModError(
            f"{path.name} uses Video RefMod format version {version!r}; this pack reads version {FORMAT_VERSION}."
        )
    name = metadata.get("name") or path.stem
    return {
        "name": name,
        "video_latent": _as_video_latent(video_latent),
        "audio_latent": _as_audio_latent(audio_latent) if audio_latent is not None else None,
        "mp4_bytes": _tensor_bytes(mp4),
        "duration": float(metadata.get("duration") or 0.0),
        "fps": float(metadata.get("fps") or REFERENCE_FPS),
        "size": metadata.get("size") or "",
        "source": metadata.get("source") or "",
        "width": int(metadata.get("width") or 0),
        "height": int(metadata.get("height") or 0),
        "has_audio": metadata.get("has_audio") == "1",
        "path": str(path),
        "strength": 1.0,
    }


def resolve_refmod_path(filename):
    name = Path(str(filename)).name
    paths = _folder_paths_mod()
    if paths is not None and hasattr(paths, "get_full_path"):
        try:
            found = paths.get_full_path(FOLDER_NAME, name)
            if found:
                return require_refmod_file(found, name)
        except Magi2RefModError:
            raise
        except Exception:
            pass
    candidate = refmod_dir() / name
    if candidate.is_file():
        return require_refmod_file(candidate, name)
    raise Magi2RefModError(
        f"Video RefMod {name} was not found in models/{FOLDER_NAME}."
    )


def materialize_mp4(refmod):
    data = refmod["mp4_bytes"]
    digest = hashlib.sha256(data).hexdigest()[:16]
    path = _temp_dir() / f"{sanitize_name(refmod['name'])}_{digest}.mp4"
    if not path.is_file() or path.stat().st_size != len(data):
        path.write_bytes(data)
    return path


def empty_latents():
    return {
        "ref_images": [],
        "ref_videos": [],
        "ref_audios": [],
        "audio_parents": [],
        "groups": [],
    }


def empty_spec():
    return {"groups": []}


def clone_latents(latents):
    checked = validate_latents(latents)
    return {
        "ref_images": [item.clone() if hasattr(item, "clone") else item for item in checked["ref_images"]],
        "ref_videos": [item.clone() for item in checked["ref_videos"]],
        "ref_audios": [item.clone() for item in checked["ref_audios"]],
        "audio_parents": list(checked["audio_parents"]),
        "groups": [dict(group) for group in checked["groups"]],
    }


def build_spec_with_media(prev_refs, video_path, include_video_audio):
    cls = require_alisson_node(MEDIA_NODE_ID)
    kwargs = {
        "prev_refs": prev_refs,
        "video_path": str(video_path),
        "include_video_audio": bool(include_video_audio),
    }
    spec = _call_node(cls, kwargs)
    return validate_spec(spec)


def encode_spec(spec, vae, audio_decoder, audio_stats_override=""):
    cls = require_alisson_node(ENCODE_NODE_ID)
    kwargs = {
        "references": spec,
        "vae": vae,
        "audio_decoder": audio_decoder,
        "audio_stats_override": audio_stats_override or "",
    }
    latents = _call_node(cls, kwargs)
    return validate_latents(latents)


def video_label(index):
    return f"video_{int(index)}"


def replace_prompt_names(prompt, mapping):
    text = "" if prompt is None else str(prompt)
    # Longer names first so <hero_walk> is not eaten by <hero>.
    for name in sorted(mapping, key=len, reverse=True):
        text = text.replace(f"<{name}>", mapping[name])
    return text


def apply_refmods(refmods, ref_spec=None, ref_latents=None, prompt=""):
    items = list(refmods or [])
    incoming_spec = validate_spec(ref_spec) if ref_spec is not None else empty_spec()
    if ref_latents is not None:
        incoming_latents = clone_latents(ref_latents)
    else:
        incoming_latents = empty_latents()
        if incoming_spec["groups"]:
            raise Magi2RefModError(
                "MAGI2_REF_SPEC is connected without MAGI2_REF_LATENTS. "
                "Encode the incoming references with MAGI-2 Encode References, then connect both."
            )
    if not incoming_latents["groups"] and incoming_spec["groups"]:
        incoming_latents["groups"] = [dict(group) for group in incoming_spec["groups"]]

    spec = {"groups": [dict(group) for group in incoming_spec["groups"]]}
    latents = incoming_latents
    labels = []
    mapping = {}
    durations = []
    incoming_counts = count_spec(spec)
    for path in incoming_counts["video_paths"]:
        durations.append(_probe_seconds(path))

    video_index = incoming_counts["videos"]
    for item in items:
        video_index += 1
        path = materialize_mp4(item)
        include_audio = bool(item.get("has_audio"))
        spec = build_spec_with_media(spec if spec["groups"] else None, path, include_audio)
        latent = soften_video_latent(item["video_latent"], item.get("strength", 1.0))
        latents["ref_videos"].append(latent)
        if include_audio and item.get("audio_latent") is not None:
            latents["ref_audios"].append(_as_audio_latent(item["audio_latent"]).clone())
            latents["audio_parents"].append(len(latents["ref_videos"]) - 1)
        label = video_label(video_index)
        mapping[item["name"]] = label
        strength = float(item.get("strength", 1.0))
        labels.append(f"{item['name']} = {label} (strength {strength:g})")
        durations.append(float(item.get("duration") or 0.0))

    latents["groups"] = [dict(group) for group in spec["groups"]]
    enforce_limits(spec, durations)
    label_text = "\n".join(labels) if labels else "(no video RefMods)"
    return spec, latents, label_text, replace_prompt_names(prompt, mapping)


def _paired_audio_index(parents, video_index):
    for index, parent in enumerate(parents):
        if int(parent) == int(video_index):
            return index
    return None


def _slice_audio_for_latent_range(audio, latent_frames, start, end):
    audio = _as_audio_latent(audio)
    total = int(audio.shape[0])
    if total <= 0 or latent_frames <= 0:
        return audio
    start_ratio = start / float(latent_frames)
    end_ratio = end / float(latent_frames)
    a0 = max(0, min(total, int(round(start_ratio * total))))
    a1 = max(a0 + 1, min(total, int(round(end_ratio * total))))
    return audio[a0:a1].contiguous()


def _rewrite_trimmed_video(path, start_frame, end_frame, fps=REFERENCE_FPS):
    path = require_allowed_media_path(path, "Reference video")
    frames, src_fps, audio, _source = _decode_video_file(path)
    frames, src_fps = _resample_fps(frames, src_fps, fps)
    start_px = 0 if start_frame <= 0 else pixel_frames_for_latent(start_frame)
    end_px = pixel_frames_for_latent(end_frame)
    start_px = max(0, min(frames.shape[0], start_px))
    end_px = max(start_px + 1, min(frames.shape[0], end_px if end_px > 0 else frames.shape[0]))
    cut = frames[start_px:end_px]
    trimmed_audio = None
    if audio is not None:
        duration = cut.shape[0] / float(fps)
        start_s = start_px / float(fps)
        trimmed_audio = _trim_audio(audio, start_s, duration)
    out = _temp_dir() / f"trim_{hashlib.sha256(str(path).encode()).hexdigest()[:10]}_{start_frame}_{end_frame}.mp4"
    write_mp4(out, cut, fps, trimmed_audio)
    return out


def control_references(ref_latents, ref_spec=None, controls=None):
    latents = clone_latents(ref_latents)
    if ref_spec is not None:
        spec = validate_spec(ref_spec)
    elif latents["groups"]:
        spec = validate_spec({"groups": latents["groups"]})
    else:
        spec = empty_spec()
        # Latents without groups: invent video groups so drop/trim can stay aligned.
        for index in range(len(latents["ref_videos"])):
            spec["groups"].append({"video_path": f"video_{index + 1}"})
        latents["groups"] = [dict(group) for group in spec["groups"]]

    _images, video_paths, _audios, _parents = split_groups(spec["groups"])
    if len(video_paths) != len(latents["ref_videos"]):
        raise Magi2RefModError(
            f"MAGI2_REF_SPEC has {len(video_paths)} videos but MAGI2_REF_LATENTS has "
            f"{len(latents['ref_videos'])}. Connect matching references and latents."
        )

    controls = list(controls or [])
    drop_flags = []
    for index, video in enumerate(latents["ref_videos"]):
        slot = controls[index] if index < len(controls) else {}
        drop_flags.append(bool(slot.get("drop")))

    # Apply strength and experimental trim on kept videos first.
    new_videos = []
    new_audios = []
    new_parents = []
    kept_video_map = {}
    next_video = 0
    audio_taken = set()

    for index, video in enumerate(latents["ref_videos"]):
        slot = controls[index] if index < len(controls) else {}
        if drop_flags[index]:
            paired = _paired_audio_index(latents["audio_parents"], index)
            if paired is not None:
                audio_taken.add(paired)
            continue
        strength = float(slot.get("strength", 1.0))
        current = soften_video_latent(video, strength)
        frames = int(current.shape[1])
        start = int(slot.get("start", 0) or 0)
        end = slot.get("end", -1)
        end = frames if end is None or int(end) < 0 else int(end)
        start = max(0, min(frames, start))
        end = max(start + 1, min(frames, end))
        trimmed = start != 0 or end != frames
        if trimmed:
            current = current[:, start:end].contiguous()
        paired = _paired_audio_index(latents["audio_parents"], index)
        new_videos.append(current)
        kept_video_map[index] = next_video
        if paired is not None:
            audio = latents["ref_audios"][paired]
            if trimmed:
                audio = _slice_audio_for_latent_range(audio, frames, start, end)
            new_audios.append(audio.clone())
            new_parents.append(next_video)
            audio_taken.add(paired)
        next_video += 1

    for audio_index, audio in enumerate(latents["ref_audios"]):
        if audio_index in audio_taken:
            continue
        parent = int(latents["audio_parents"][audio_index])
        if parent >= 0:
            continue
        new_audios.append(audio.clone())
        new_parents.append(-1)

    # Rebuild groups: keep non-video groups, rewrite kept videos.
    new_groups = []
    video_cursor = 0
    kept_paths = []
    for group in spec["groups"]:
        if "video_path" not in group:
            new_groups.append(dict(group))
            continue
        slot = controls[video_cursor] if video_cursor < len(controls) else {}
        drop = bool(slot.get("drop"))
        if drop:
            video_cursor += 1
            continue
        path = group["video_path"]
        frames = int(latents["ref_videos"][video_cursor].shape[1])
        start = int(slot.get("start", 0) or 0)
        end = slot.get("end", -1)
        end = frames if end is None or int(end) < 0 else int(end)
        start = max(0, min(frames, start))
        end = max(start + 1, min(frames, end))
        trimmed = start != 0 or end != frames
        new_group = dict(group)
        if trimmed and Path(str(path)).is_file():
            require_allowed_media_path(path, "Reference video")
            try:
                rewritten = _rewrite_trimmed_video(path, start, end)
                new_group["video_path"] = str(rewritten)
                if "audio_path" in new_group:
                    new_group["audio_path"] = str(rewritten)
            except Magi2RefModError:
                raise
            except Exception as exc:
                _LOG.warning("experimental trim could not rewrite %s: %s", path, exc)
        new_groups.append(new_group)
        kept_paths.append(new_group.get("video_path"))
        video_cursor += 1

    out_latents = {
        "ref_images": latents["ref_images"],
        "ref_videos": new_videos,
        "ref_audios": new_audios,
        "audio_parents": new_parents,
        "groups": [dict(group) for group in new_groups],
    }
    out_spec = {"groups": new_groups}
    return out_latents, out_spec


def create_refmod(
    video,
    name,
    start_seconds,
    end_seconds,
    size,
    keep_audio,
    vae,
    audio_decoder,
    audio=None,
    audio_stats_override="",
):
    name = sanitize_name(name)
    start, end, span = validate_span(start_seconds, end_seconds)
    size_name = canonical_size(size) or SIZE_FULL
    frames, fps, video_audio, source = _frames_from_video(video)
    duration_src = frames.shape[0] / float(fps or REFERENCE_FPS)
    if start >= duration_src - 1e-3:
        raise Magi2RefModError(
            f"start_seconds {start:g} is past the end of the clip ({duration_src:.2f} s)."
        )
    if end > duration_src + SECONDS_SLACK:
        end = duration_src
        span = end - start
        if span < MIN_CLIP_SECONDS - 1e-6:
            raise Magi2RefModError(
                f"After clamping to the clip length, the trim is {span:.2f} s. "
                f"MAGI-2 needs {MIN_CLIP_SECONDS:g}-{MAX_CLIP_SECONDS:g} s."
            )
    frames, fps = _trim_frames(frames, fps, start, end)
    frames, width, height = _resize_frames(frames, SIZE_PIXELS[size_name])
    frames, fps = _resample_fps(frames, fps, REFERENCE_FPS)
    duration = frames.shape[0] / float(fps)
    if duration < MIN_CLIP_SECONDS - SECONDS_SLACK:
        raise Magi2RefModError(
            f"The trimmed clip is {duration:.2f} s. MAGI-2 needs at least {MIN_CLIP_SECONDS:g} s."
        )

    chosen_audio = None
    if keep_audio:
        if audio is not None:
            chosen_audio = _trim_audio(audio, start, span)
        elif video_audio is not None:
            chosen_audio = _trim_audio(video_audio, start, span)

    mp4_path = _temp_dir() / f"create_{name}.mp4"
    write_mp4(mp4_path, frames, fps, chosen_audio if keep_audio else None)
    spec = build_spec_with_media(None, mp4_path, bool(keep_audio and chosen_audio is not None))
    latents = encode_spec(spec, vae, audio_decoder, audio_stats_override)
    if not latents["ref_videos"]:
        raise Magi2RefModError(
            "MAGI-2 Encode References returned no video latents. "
            f"The MAGI-2-ComfyUI pack at {PACK_URL} may have changed."
        )
    video_latent = latents["ref_videos"][0]
    audio_latent = None
    has_audio = False
    if keep_audio and latents["ref_audios"]:
        audio_latent = latents["ref_audios"][0]
        has_audio = True
    payload = {
        "name": name,
        "video_latent": video_latent,
        "audio_latent": audio_latent,
        "mp4_bytes": mp4_path.read_bytes(),
        "duration": duration,
        "fps": fps,
        "size": size_name,
        "source": source,
        "width": width,
        "height": height,
        "has_audio": has_audio,
        "strength": 1.0,
    }
    out_path = refmod_dir() / f"{name}.safetensors"
    save_refmod(out_path, payload)
    payload["path"] = str(out_path)
    label = (
        f"{name}  {duration:.2f}s  {width}x{height}  {size_name}  "
        f"{'audio' if has_audio else 'silent'}  {out_path.name}"
    )
    return payload, label


def load_refmods(**kwargs):
    loaded = []
    for index in range(1, LOAD_SLOTS + 1):
        choice = kwargs.get(f"refmod_{index}", NONE_CHOICE)
        strength = float(kwargs.get(f"strength_{index}", 1.0))
        if not choice or choice == NONE_CHOICE:
            continue
        item = load_refmod_file(resolve_refmod_path(choice))
        item["strength"] = max(0.0, min(1.0, strength))
        loaded.append(item)
    return loaded


class DevilMAGI2VideoRefModCreate:
    CATEGORY = CATEGORY
    DESCRIPTION = (
        "Trim a VIDEO to 2-30 s, encode it with MAGI-2 Encode References, and save a "
        "named Video RefMod in models/devil_magi2_refmods. Runs on its own so the file "
        "is written even when nothing is connected to the outputs. Needs MAGI-2-ComfyUI."
    )
    SEARCH_ALIASES = ["magi-2", "magi2", "refmod", "video reference", "r2v"]
    RETURN_TYPES = (TYPE_REFMOD, "STRING")
    RETURN_NAMES = ("refmod", "label")
    FUNCTION = "create"
    OUTPUT_NODE = True

    @classmethod
    def INPUT_TYPES(cls):
        register_refmod_folder()
        return {
            "required": {
                "video": ("VIDEO",),
                "name": ("STRING", {"default": "video_ref"}),
                "start_seconds": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 3600.0, "step": 0.1}),
                "end_seconds": ("FLOAT", {"default": 5.0, "min": 0.1, "max": 3600.0, "step": 0.1}),
                "size": (SIZE_CHOICES, {"default": SIZE_FULL, "tooltip": SIZE_TOOLTIP}),
                "keep_audio": ("BOOLEAN", {"default": True}),
                "vae": (_encoder_choices("vae"),),
                "audio_decoder": (_encoder_choices("audio_decoder"),),
            },
            "optional": {
                "audio": ("AUDIO",),
                "audio_stats_override": ("STRING", {"default": "", "advanced": True}),
            },
        }

    @classmethod
    def VALIDATE_INPUTS(cls, size):
        # Named ``size`` so ComfyUI skips the combo-list check for this widget.
        # Old workflows still store the 1.5.0 labels.
        if canonical_size(size) is None:
            return (
                f"Unknown size {size!r}. Pick Full (0.46 MP) or a Compressed budget."
            )
        return True

    def create(
        self,
        video,
        name,
        start_seconds,
        end_seconds,
        size,
        keep_audio,
        vae,
        audio_decoder,
        audio=None,
        audio_stats_override="",
    ):
        payload, label = create_refmod(
            video,
            name,
            start_seconds,
            end_seconds,
            size,
            keep_audio,
            vae,
            audio_decoder,
            audio=audio,
            audio_stats_override=audio_stats_override,
        )
        return (payload, label)


class DevilMAGI2VideoRefModLoad:
    CATEGORY = CATEGORY
    DESCRIPTION = (
        "Load up to 4 saved MAGI-2 Video RefMods. Each slot has a strength from 0 to 1. "
        "None skips the slot."
    )
    SEARCH_ALIASES = ["magi-2", "magi2", "refmod", "load video reference"]
    RETURN_TYPES = (TYPE_REFMODS,)
    RETURN_NAMES = ("refmods",)
    FUNCTION = "load"

    @classmethod
    def INPUT_TYPES(cls):
        register_refmod_folder()
        files = [NONE_CHOICE] + list_refmod_files()
        required = {}
        for index in range(1, LOAD_SLOTS + 1):
            required[f"refmod_{index}"] = (files, {"default": NONE_CHOICE})
            required[f"strength_{index}"] = (
                "FLOAT",
                {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01},
            )
        return {"required": required}

    def load(self, **kwargs):
        return (load_refmods(**kwargs),)


class DevilMAGI2VideoRefModApply:
    CATEGORY = CATEGORY
    DESCRIPTION = (
        "Merge Video RefMods into MAGI2_REF_SPEC and MAGI2_REF_LATENTS. "
        "Incoming images, videos, and audio stay. <name> in the prompt becomes video_N. "
        "Strength below 1 softens the video latent."
    )
    SEARCH_ALIASES = ["magi-2", "magi2", "refmod", "apply video reference"]
    RETURN_TYPES = (TYPE_SPEC, TYPE_LATENTS, "STRING", "STRING")
    RETURN_NAMES = ("references", "ref_latents", "labels", "prompt")
    FUNCTION = "apply"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "refmods": (TYPE_REFMODS,),
            },
            "optional": {
                "ref_spec": (TYPE_SPEC,),
                "ref_latents": (TYPE_LATENTS,),
                "prompt": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def apply(self, refmods, ref_spec=None, ref_latents=None, prompt=""):
        spec, latents, labels, new_prompt = apply_refmods(refmods, ref_spec, ref_latents, prompt)
        return (spec, latents, labels, new_prompt)


class DevilMAGI2ReferenceControl:
    CATEGORY = CATEGORY
    DESCRIPTION = (
        "Per-video strength, drop, and an EXPERIMENTAL latent frame trim for MAGI2_REF_LATENTS. "
        "The Wan 2.2 VAE is causal, so a mid-clip cut may not decode like a fresh encode. "
        "Dropping a video also drops its paired audio and keeps the spec in sync."
    )
    SEARCH_ALIASES = ["magi-2", "magi2", "reference control", "drop reference"]
    RETURN_TYPES = (TYPE_LATENTS, TYPE_SPEC)
    RETURN_NAMES = ("ref_latents", "references")
    FUNCTION = "control"

    @classmethod
    def INPUT_TYPES(cls):
        optional = {
            "ref_spec": (TYPE_SPEC,),
        }
        for index in range(1, CONTROL_SLOTS + 1):
            optional[f"video_{index}_strength"] = (
                "FLOAT",
                {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01},
            )
            optional[f"video_{index}_drop"] = ("BOOLEAN", {"default": False})
            optional[f"video_{index}_start"] = (
                "INT",
                {
                    "default": 0,
                    "min": 0,
                    "max": 4096,
                    "step": 1,
                    "tooltip": "EXPERIMENTAL latent start frame. The VAE is causal; mid-clip cuts may not decode like a fresh encode.",
                },
            )
            optional[f"video_{index}_end"] = (
                "INT",
                {
                    "default": -1,
                    "min": -1,
                    "max": 4096,
                    "step": 1,
                    "tooltip": "EXPERIMENTAL latent end frame, exclusive. -1 keeps the rest of the clip.",
                },
            )
        return {
            "required": {
                "ref_latents": (TYPE_LATENTS,),
            },
            "optional": optional,
        }

    def control(self, ref_latents, ref_spec=None, **kwargs):
        controls = []
        for index in range(1, CONTROL_SLOTS + 1):
            controls.append(
                {
                    "strength": float(kwargs.get(f"video_{index}_strength", 1.0)),
                    "drop": bool(kwargs.get(f"video_{index}_drop", False)),
                    "start": int(kwargs.get(f"video_{index}_start", 0) or 0),
                    "end": int(kwargs.get(f"video_{index}_end", -1)),
                }
            )
        latents, spec = control_references(ref_latents, ref_spec, controls)
        return (latents, spec)


NODE_CLASS_MAPPINGS = {
    NODE_CREATE_ID: DevilMAGI2VideoRefModCreate,
    NODE_LOAD_ID: DevilMAGI2VideoRefModLoad,
    NODE_APPLY_ID: DevilMAGI2VideoRefModApply,
    NODE_CONTROL_ID: DevilMAGI2ReferenceControl,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    NODE_CREATE_ID: DISPLAY_CREATE,
    NODE_LOAD_ID: DISPLAY_LOAD,
    NODE_APPLY_ID: DISPLAY_APPLY,
    NODE_CONTROL_ID: DISPLAY_CONTROL,
}

try:
    register_refmod_folder()
except Exception:
    pass

__all__ = [
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
    "DevilMAGI2VideoRefModCreate",
    "DevilMAGI2VideoRefModLoad",
    "DevilMAGI2VideoRefModApply",
    "DevilMAGI2ReferenceControl",
    "soften_video_latent",
    "save_refmod",
    "load_refmod_file",
    "apply_refmods",
    "control_references",
    "create_refmod",
    "canonical_size",
    "load_refmods",
    "register_refmod_folder",
    "require_allowed_media_path",
    "guard_existing_media_path",
    "require_refmod_file",
    "set_test_hooks",
    "reset_test_hooks",
    "Magi2RefModError",
]
