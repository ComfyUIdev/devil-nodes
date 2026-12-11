"""On-Policy Codec Distillation for Efficient All-in-One Video Generation (CodecOPSD).

Authors: Boyang Wang, Kevin Blackburn-Matzen, Oindrila Saha, Matheus Gadelha, Zezhou Cheng

Copyright (c) 2026 The CodecOPSD Authors. All rights reserved.

Settings of the released code (``load("codec_pruning")``). The values are the
ones from the CodecOPSD YAML files, stored here as dicts.
"""

_CONFIGS = {
    "codec_pruning": {
        "token_px": 32,
        "min_kept_tokens": 1,
        "encode": {
            "fps": 16,
            "pix_fmt": "yuv444p",
            "x264_params": "scenecut=0:bframes=0:ref=1:aq-mode=0",
            "threads": "one per two 16-px macroblock rows",
        },
        "decide": {
            "motion_scale": "sqrt(H * W / (480 * 640))",
            "residual_scale": "sqrt(s0 / max(s0, min(H, W)))",
        },
        "kinds": {
            "video": {
                "preset": "ultrafast",
                "crf": 33,
                "gop": 250,
                "motion_px": 5.0,
                "residual": 1.0,
                "residual_short_side": None,
            },
            "image": {
                "preset": "superfast",
                "crf": 35,
                "gop": 1,
                "motion_px": 4.0,
                "residual": 1.5,
                "residual_short_side": 1024,
            },
        },
        "conditions": {
            "motion_track": {"motion_px": 1.0, "residual": 0.5},
            "bbox": {"motion_px": 1.0, "residual": 0.1},
            "degradation": {"preset": "veryfast"},
        },
        "priority_drop": {"lam": 1.0, "video_default": 0.7, "select": "max"},
        "vlm_drop": {"picture_threshold_scale": 0.25},
    },
    "minimax_h3_ref2va": {
        "text_encoder_layer": 50,
        "vlm_video_fps": 2.0,
        "fps": 24,
        "canvas": {"multiple": 32, "short_edge": 768, "max_pixels": 1032192},
        "default_size": [480, 832],
        "default_num_frames": 124,
        "num_inference_steps": 50,
        "sampler": "pika",
        "samplers": {
            "pika": {
                "weights": "Pika-H3-Flex/ref2va/adapter.safetensors",
                "knots": [1000, 750, 500, 250, 100, 40, 0],
            }
        },
        "references": {
            "picture_short_edge": [1024, 2048],
            "video_tiers": [
                [320, 184320],
                [480, 399360],
                [544, 522240],
                [576, 589824],
                [768, 1032192],
            ],
            "noise_t": 0.999,
            "video_encode": "mode",
            "prune_kinds": {"image": "image", "video": "video"},
            "video_drop": 0.7,
            "vlm_drop": True,
        },
        "audio": "silent",
    },
    "minimax_h3_image": {
        "text_encoder_layer": 50,
        "max_sequence_length": 4096,
        "canvas": {"multiple": 32, "min_area": 4194304},
        "default_size": [2048, 2048],
        "sigmas": [
            1.0,
            0.9675236940383911,
            0.8875485062599182,
            0.75,
            0.5327739119529724,
            0.23200887441635132,
            0.0,
        ],
        "references": {
            "vae_short_edge": [1024, 2048],
            "vision_short_edge": [1024, 1024],
            "noise_t": 0.999,
            "prune_kind": "image",
        },
    },
}


def load(name):
    """The settings formerly in ``src/codecopsd/configs/<name>.yaml``."""
    try:
        return _CONFIGS[name]
    except KeyError:
        known = ", ".join(sorted(_CONFIGS))
        raise ValueError(f"unknown codecopsd config {name!r}; known configs: {known}") from None
