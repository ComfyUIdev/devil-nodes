# Devil Nodes

ComfyUI nodes by [ComfyUIdev](https://github.com/ComfyUIdev).

**Favorite** parks the graph on a spot you care about. Press its shortcut, or double-click the node, and the canvas pans and zooms so the node sits on a saved anchor. X and Y offsets nudge that spot. The move can cut, or ease in with a blur that clears when you arrive.

**Workflow Helper** is a shareable card saved inside the workflow. Queueing a prompt does not run it. You fill it in when you create or share a graph: how to use it, which models to download, which custom node packs it needs, and your links. On another machine the card shows which models and packs are already there, which are missing, and downloads a missing model into the matching ComfyUI models folder. Card, banner, and info tile are three ways to show that one card.

**Workflow Note** is a how-to card for the same kind of sharing, with a subtitle, an author line, and an optional accent color. Model rows open their download link in a new tab. Workflow Helper is still the node that downloads into a models folder. Card, banner, and info tile are three ways to show the note.

**Devil MAGI-2 Preview Sampler** wraps a core SAMPLER so MAGI-2 sampling can show a live step preview.

**Devil MAGI-2 Resolution Selector** returns a MAGI-2 width and height from aspect ratio and Quick test, Good, or Best.

**Devil MAGI-2 Video RefMods** save a named, pre-encoded VIDEO reference once, then reuse it with a strength.

Favorite is frontend-only. It has no inputs, no outputs, and it does not run. Workflow Helper's download buttons talk to this ComfyUI in the background. Workflow Note only reads the model folders this ComfyUI already has configured.

![Devil Nodes](banner.png)

## Install

Install **Devil Nodes** (`devil-nodes`) and restart ComfyUI.

### ComfyUI-Manager

Open Manager, search for **Devil Nodes**, and install it from the Registry.

### Registry CLI

```bash
comfy node install devil-nodes
```

### Git

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/ComfyUIdev/devil-nodes
```

The folder name ComfyUI loads is `devil-nodes`. Favorite, Workflow Helper, and Workflow Note need no extra Python packages. Devil H3 Ref2VA Encode + LoRA installs the packages listed under Requirements. The codec wheel is skipped on macOS.

## Favorite

In the node menu, open **Devil Nodes/Utility** and add **Favorite**.

| Widget | What it does |
| --- | --- |
| `shortcut_key` | Keys that jump to this Favorite. Click the widget, then press the combo (`1`, `shift + b`, and so on). A new node takes the next free key from `1-9`, `0`, then `a-z`. |
| `zoom` | Canvas zoom after the jump. Range 0.5–2, default 1. |
| `anchor` | Where the node sits in the viewport. Default `top-left` is 16 graph units in from the left and 40 from the top. |
| `X-Offset` | Added to the anchor. Positive moves the node right on screen. Default 0. |
| `Y-Offset` | Added to the anchor. Positive moves the node down on screen. Default 0. |
| `Animate move` | Off by default: the view cuts to the anchor. On: the view eases there in about 380 ms. Blur peaks halfway and is gone when the move ends. |
| `Blur` | Peak blur, in pixels, while **Animate move** is on. Default 18, range 0–48. `0` keeps the eased move with no blur. |

Anchors: `top-left`, `top-center`, `top-right`, `center`, `bottom-left`, `bottom-center`, `bottom-right`.

Offsets are graph units, the same space LiteGraph stores in `ds.offset`:

```text
canvas offset = anchor base + X-Offset + Y-Offset
```

Widget values are saved on the node, so they come back with the workflow.

Shortcuts are ignored while you are typing in a field. If the Favorite sits in a subgraph you are not viewing, the shortcut opens that subgraph first, then pans.

## Workflow Helper

Workflow Helper is a shareable card saved inside the workflow. Queueing a prompt does not run it. You fill it in when you create or share a workflow: how to use the graph, which models to download, which custom node packs it needs, and your links. Someone who opens that workflow on another machine can see which models and packs they already have, which are missing, and download a missing model into the matching ComfyUI models folder. Card, banner, and info tile are ways to show that same card, not separate nodes.

In the node menu, open **Devil Nodes/Utility** and add **Workflow Helper**.

The card is view-only until you click the pencil (or right-click the node and choose **Edit Workflow Helper**). The editor saves a title, a Markdown how-to, model rows, pack rows, and links. **Card** shows all of that on the node. **Banner** shows only the title, so the same node can label a stage or a column. **Info tile** is a compact button: an icon and the title. Click it to open the full card, including downloads.

The how-to field accepts pipe tables and `[teal]`, `[green]`, `[amber]`, and `[glow]` tags with a matching closing tag. Fenced code shows those characters as typed.

Colored link buttons use one line. Put several on the same line and they sit side by side and wrap:

```text
[[button: Watch the walkthrough | https://example.com/watch | #e25b45 | readmore]]
[[button: Get the model | https://example.com/model.safetensors | #e25b45 | download | 1.2 GB]]
```

The parts are the label, an `http` or `https` URL, an optional color, an optional style, and an optional size. Styles are `link`, `download`, `readmore`, and `plain`. A missing color uses the Devil Nodes red. A color has to be hex (`#rgb`, `#rrggbb`) or `rgb()` / `rgba()`. Anything else is ignored and the red is used. Any other URL scheme stays as text and is not a link. The pill opens in a new tab. **Button** in the how-to toolbar asks for the label, URL, color, and style, then inserts the line. A size is kept for a download button.

A pasted Pixaroma note button (`span.pix-note-btnblock` with `pix-note-dl`, `pix-note-vp`, `pix-note-rm`, or `pix-note-btn-plain`) is shown as one of these pills. The label, URL, color, and style are read out of that snippet. The HTML is not rendered. A size badge (`pix-note-btnsize`) is kept on a download.

| Section | What it stores |
| --- | --- |
| Title | The large heading. In the banner layout this is the whole card. |
| How-to | Markdown: headings, lists, bold, italic, code, tables, `http(s)` links, and colored `[[button: …]]` pills. |
| Models | File name, model folder (`checkpoints`, `loras`, `vae`, and the rest of this install), optional size and note, and a download URL. |
| Node packs | Pack name, link, and one node class from that pack. If the class is registered here, the row is installed. |
| Links | Label and `http(s)` URL for the author's pages. |

Model rows are grouped under `models/<folder>`. A dot marks each row: found, missing, or not checked (no folder, or this install has no such folder). **Check again** looks up ComfyUI's model list. Pack rows use the same installed / missing marks against the node classes this ComfyUI has loaded.

**Scan workflow**, in the editor or on the node's right-click menu, reads the loaders in this graph. It lists checkpoint, LoRA, VAE, diffusion, text encoder, ControlNet, embedding, upscale, and similar files that are not already on the card. Tick the ones you want and add them. The file name and folder are filled in. The download URL stays empty when the graph only has a local file name.

**Download** sends the row's URL, file name, and folder to this ComfyUI process. The file is written only inside a model directory ComfyUI already knows. Paths that would leave that directory are rejected. The button shows progress, then **Installed**, or the error and **Retry**.

URLs can be:

- a direct `http` or `https` link, including Civitai download links
- a Hugging Face file URL, or `hf://org/repo/file.safetensors`
- a pasted `hf download hf://...` command
- a `b2:` link, when `rclone` is on `PATH`

A Hugging Face token is read by `huggingface_hub` from `HF_TOKEN` or from `hf auth login`. It is sent only to Hugging Face hosts. If a gated file is refused, the card says to set `HF_TOKEN` or run `hf auth login`, then restart ComfyUI. When `huggingface_hub` is missing, public files still download: the `hf` CLI is used when it is on `PATH`, and otherwise the file is fetched over HTTPS.

A Civitai token is typed into the masked field on Workflow Helper. It is stored in this browser only, not in the workflow, and it is sent only to Civitai hosts.

Tokens are not printed in the progress line. `b2:` downloads need rclone configured the same way you already use it.

The card JSON is stored on the node, so it comes back with the workflow, including copy, paste, and the API format.

## Workflow Note

Workflow Note is a how-to saved inside the workflow. Queueing a prompt does not run it. In the node menu, open **Devil Nodes/Utility** and add **Workflow Note**.

The pencil (or right-click **Edit Workflow Note**) edits the title, subtitle, author, layout, accent color, Markdown how-to, model rows, pack rows, and links. **Card** shows all of that on the node. **Banner** shows the title, and the subtitle and author when they are set. **Info tile** is a short button. Click it to open the full note. Choosing the tile saves the node as **Workflow Note Tile**.

The how-to field accepts headings, lists, bold, italic, code, fenced code, rules, pipe tables, `http(s)` links, tone tags (`[red]`, `[yellow]`, `[green]`, `[teal]`, `[amber]`, `[glow]`), and colored link buttons:

```text
[[button: Label | https://example.com | #e25b45 | download | 2 GB]]
```

Button styles are `link`, `download`, `readmore`, and `plain`. Fenced code shows those characters as typed.

| Section | What it stores |
| --- | --- |
| Title, subtitle, author | The header. The author line is shown as small caps. |
| How-to | Markdown, up to 20,000 characters. |
| Accent | Optional `#rrggbb`. Empty uses devil red `#e25b45`. |
| Models | File name, folder (`checkpoints`, `loras`, `input`, and the rest of this install), and an `http(s)` download link. |
| Node packs | Pack name, link, and one node class from that pack. |
| Links | Label and `http(s)` URL. |

Model rows are grouped under `ComfyUI/models/<folder>` or `ComfyUI/input`. A dot marks each row: found, missing, or not checked. **Check files** looks through the folders this ComfyUI is configured to read, including extra model paths and the folders `clip` / `unet` share with `text_encoders` / `diffusion_models`. An extra directory is listed as “also read from”. **Download** opens the row URL in a new tab. Click the file name to copy it.

When the file is in a subfolder, the row says so and **Use it** writes that path onto the matching loader widgets in this graph, including subgraphs. **Devil Nodes → Workflow Note → Auto-pick found model files** does that on its own when there is a single match. It is on by default.

**Detect from this workflow** adds a pack row for each custom-node module in the graph, including subgraphs. Rows already on the note stay. devil-nodes is listed with its Registry page, `https://registry.comfy.org/publishers/comfyuidev/nodes/devil-nodes`. If the probe class is not registered here, the row offers **Update** (ComfyUI Manager when it is installed, otherwise the Registry) instead of a git clone link.

The note JSON is stored on a hidden widget named `note`, so it comes back with the workflow. Ctrl or Cmd+Enter saves the editor. Esc, Cancel, or a click outside asks before discarding edits.

The card fills the node in the classic UI and in Nodes 2.0. It grows to fit and does not shrink on its own. The tile snaps to a short height when you switch to it. A grip at the bottom-right resizes the node; with the grip focused, the arrow keys resize it and Shift takes one-pixel steps.

## Devil H3 Ref2VA Encode + LoRA (CodecOPSD)

One node for ComfyUI's native MiniMax-H3 reference-to-video path. It applies the [CodecOPSD](https://github.com/Kiteretsu77/CodecOPSD) Ref2VA LoRA, then runs the CodecOPSD reference encode. In the official pack those are two nodes (`CodecOPSDLoRA` and `CodecOPSDRef2VAEncode`). This pack does not load that pack. The Ref2VA code it runs is vendored under `py/codecopsd/`.

In the node menu, open **Devil Nodes/H3** and add **Devil H3 Ref2VA Encode + LoRA (CodecOPSD)**.

The model goes in, the LoRA is applied, and the patched model comes out. The other sockets are the Ref2VA encode: positive conditioning and the audio-video latent. `None` on the LoRA list passes the model through without loading a file. Strength `0` still loads the selected file, at strength 0, the same way the CodecOPSD LoRA node does.

| Input | What it does |
| --- | --- |
| `model` | Diffusion model. The LoRA is applied to this, and the patched model is the first output. |
| `clip` | MiniMax-H3 text encoder. |
| `vae` | Video VAE. Optional. Without it, references only condition the text encoder. |
| `audio_vae` | Audio VAE. Optional. |
| `prompt` | The reference-to-video prompt. |
| `width`, `height`, `length` | Output size and frame count. Defaults 864 × 480, 124 frames at 24 fps. |
| `codec_pruning` | `default`, `priority`, `threshold`, or `off`. |
| `drop_rate` | Percent dropped, used when pruning is `priority`. |
| `vlm_drop` | The text encoder reads only the kept tokens. Default on. |
| `picture_size`, `video_size` | `Adjusted (CodecOPSD)`, `Official setting`, or `Exact input size`. |
| `vlm_precision` | `bf16` (default) or `fp32`. |
| `ref_images`, `ref_videos`, `ref_video_audios`, `ref_audios` | Reference pictures (up to 9), videos (up to 3), matching soundtracks, and standalone audio. |
| `lora_name` | A file in the LoRAs folder, or `None`. Default `codecopsd_minimax_h3_ref2va.safetensors`. |
| `strength` | LoRA strength, 0 to 2, default 1. |
| `sage_attention` | Optional. Off by default. |

Outputs: `MODEL`, `positive` (conditioning), `LATENT`.

Codec pruning needs the `codecopsd-codec` wheel. It is not on PyPI, and devil-nodes does not install it. On Linux x86_64:

```
pip install https://github.com/Kiteretsu77/CodecOPSD/releases/download/v0.1.0/codecopsd_codec-0.1.0-cp310-abi3-linux_x86_64.whl
```

Linux aarch64:

```
pip install https://github.com/Kiteretsu77/CodecOPSD/releases/download/v0.1.0/codecopsd_codec-0.1.0-cp310-abi3-linux_aarch64.whl
```

Windows AMD64:

```
pip install https://github.com/Kiteretsu77/CodecOPSD/releases/download/v0.1.1/codecopsd_codec-0.1.0-cp310-abi3-win_amd64.whl
```

There is no macOS build. The node still appears in the menu without the wheel. A run with codec pruning on, and at least one reference picture or video, raises an error that prints the Linux x86_64 install command and mentions aarch64. macOS says it is not supported. `codec_pruning` set to `off` does not need the wheel.

The example graph is `example_workflows/devil_h3_anime_karate_turbo4.json`. It is the CodecOPSD anime-karate turbo4 workflow with the LoRA merged into this node. The save node is ComfyUI's **Save Video**. The other nodes are core ComfyUI nodes, including the native MiniMax-H3 loaders.

CodecOPSD is research by Boyang Wang, Kevin Blackburn-Matzen, Oindrila Saha, Matheus Gadelha, and Zezhou Cheng: [On-Policy Codec Distillation for Efficient All-in-One Video Generation](https://arxiv.org/abs/2611.31184), [GitHub](https://github.com/Kiteretsu77/CodecOPSD). That code is research use only. Commercial use needs a license from the authors. `vlm.py`, `vae_encode.py`, and `h3_helpers.py` derive from GPL-3.0 ComfyUI. See `py/codecopsd/LICENSE` and `py/codecopsd/NOTICE`.

## Devil MAGI-2 Preview Sampler

MAGI-2 Sampler in [alisson-anjos/MAGI-2-ComfyUI](https://github.com/alisson-anjos/MAGI-2-ComfyUI) accepts an optional core SAMPLER, but that path does not show a live preview. This node wraps the SAMPLER and draws one.

Wiring: **KSamplerSelect** → **Devil MAGI-2 Preview Sampler** → MAGI-2 Sampler **SAMPLER** input.

In the node menu, open **Devil Nodes/MAGI-2** and add **Devil MAGI-2 Preview Sampler**.

Install madebyollin `taew2_2.safetensors` from [madebyollin/taehv](https://github.com/madebyollin/taehv) into `models/vae_approx`. Auto preview uses that tiny VAE when the file is present, otherwise Wan 2.2 Latent2RGB. Previews stay on even if ComfyUI was started without `--preview-method`.

This node requires the alisson-anjos MAGI-2-ComfyUI pack. It does not import that pack.

## Devil MAGI-2 Resolution Selector

Pick aspect ratio and quality. The node returns `width`, `height`, and a `WxH` label for MAGI-2 Empty Latent, Sampler, or Encode First Frame.

In the node menu, open **Devil Nodes/MAGI-2** and add **Devil MAGI-2 Resolution Selector**.

| Aspect ratio | Quick test | Good (540p) | Best (720p) |
| --- | --- | --- | --- |
| 16:9 (Wide) | 640x352 | 896x512 | 1280x720 |
| 9:16 (Vertical) | 352x640 | 512x896 | 720x1280 |
| 4:3 | 576x432 | 832x624 | 1120x832 |
| 3:4 | 432x576 | 624x832 | 832x1120 |
| 1:1 (Square) | 480x480 | 720x720 | 960x960 |
| 21:9 (Cinematic) | 672x288 | 1120x480 | 1472x640 |

Good and Best are the official MAGI-2 sizes from SandAI-org/MAGI-2 `SIZES`. Quick test for 16:9 and 9:16 is the MAGI-2-ComfyUI first-try size. Quick test for 4:3, 3:4, 1:1, and 21:9 is the exact-ratio size on the 16 px grid nearest 640×352 pixels, about 0.22 megapixels: 576×432, 432×576, 480×480, and 672×288. Every side is a multiple of 16, the Wan 2.2 VAE spatial stride. Defaults are 16:9 (Wide) and Quick test.

This node does not import the MAGI-2-ComfyUI pack.

## Devil MAGI-2 Video RefMods

Save a VIDEO reference once, already encoded, then load it by name in later clips. A Video RefMod is not a LoRA. Strength below 1 softens the stored video latent.

These nodes need [alisson-anjos/MAGI-2-ComfyUI](https://github.com/alisson-anjos/MAGI-2-ComfyUI). devil-nodes still loads when that pack is missing. Create and Apply look up `MAGI2W4A8ReferenceMedia` and `MAGI2W4A8EncodeReferences` at run time. If the pack is missing, or those nodes no longer return `MAGI2_REF_SPEC` / `MAGI2_REF_LATENTS`, the run stops with an error that names what is missing.

In the node menu, open **Devil Nodes/MAGI-2**.

Saved files go in `models/devil_magi2_refmods/<name>.safetensors`. Each file holds the trimmed mp4, the Wan 2.2 video latent, optional audio latents, and metadata (name, duration, fps, size, source, format `devil-magi2-video-refmod` version 1).

Size is a pixel budget, not a landscape frame. Full (0.46 MP) is the old ~896x512 area. Compressed (0.23 MP), Compressed (0.11 MP), and Compressed (0.06 MP) are the old ~640x352, ~448x256, and ~320x192 areas. The source aspect ratio is preserved, so a portrait clip stays portrait. Default is Full (0.46 MP). Workflows saved with the 1.5.0 labels still run.

Two-step flow for a saved Video RefMod:

1. Queue **Devil MAGI-2 Video RefMod Create**. It writes the `.safetensors` file even when its outputs are unconnected.
2. Refresh node definitions so **Devil MAGI-2 Video RefMod Load** lists the new file, then pick that file in Load.
3. Bypass Create afterwards so later queues reuse the saved file instead of encoding again.

| Node | What it does |
| --- | --- |
| Devil MAGI-2 Video RefMod Create | Trim a VIDEO to 2-30 s, pick Full (0.46 MP) or a Compressed budget, optionally keep audio, encode with MAGI-2 Encode References, and save the RefMod. Runs on its own when queued, even if nothing is connected to the outputs. Outputs the RefMod and a label. |
| Devil MAGI-2 Video RefMod Load | Load up to 4 saved RefMods. Each slot is a file combo (`None` skips it) plus strength 0-1. |
| Devil MAGI-2 Video RefMod Apply | Merge loaded RefMods into `MAGI2_REF_SPEC` (Text Encode) and `MAGI2_REF_LATENTS` (Sampler). Incoming images, videos, and audio stay. `<name>` in the prompt becomes `video_N`. Labels lists each name. |
| Devil MAGI-2 Reference Control | Per-video strength, drop, and an **experimental** latent-frame trim on any `MAGI2_REF_LATENTS`, including latents from MAGI-2 Encode References. Dropping a video also drops its paired audio and keeps the spec in sync. |

Wiring for saved Video RefMods:

```text
Load Video ──► Devil MAGI-2 Video RefMod Create ──► models/devil_magi2_refmods/<name>.safetensors
                                                      │
Devil MAGI-2 Video RefMod Load ◄──────────────────────┘
        │
        ▼
Devil MAGI-2 Video RefMod Apply
        ├── MAGI2_REF_SPEC ──────────► MAGI-2 · Text Encode
        ├── MAGI2_REF_LATENTS ───────► MAGI-2 · Sampler
        ├── labels
        └── prompt  (<name> → video_N)
```

Optional incoming references: MAGI-2 Reference Media → Encode References, then connect that `MAGI2_REF_SPEC` and `MAGI2_REF_LATENTS` to Apply. Apply appends the RefMods after those videos, so the first saved clip becomes the next `video_N`.

The text encoder labels a video group `ref_K / video_N`. Prompts use `video_N` (or `@VideoN`, which MAGI-2 Text Encode rewrites to `video_N`). Apply writes `video_N`.

Wiring for Reference Control on a normal encode:

```text
MAGI-2 · Reference Media ──► MAGI-2 · Encode References ──► Devil MAGI-2 Reference Control ──► MAGI-2 · Sampler
                                      │                              │
                                      └── MAGI2_REF_SPEC ────────────┘──► MAGI-2 · Text Encode
```

The latent-frame trim is experimental. The Wan 2.2 VAE is causal: latent frame 0 is the first pixel frame, and later frames depend on earlier ones. A mid-clip cut may not decode like a fresh encode of that span.

Official MAGI-2 limits: up to 10 videos, each 2-30 s, 60 s of video in all. Apply raises a clear error when a merge would pass those limits.

Token cost: each Full (0.46 MP) latent frame is about 1,792 tokens. A 5 s video ref is about 30k tokens. A 30 s video ref is about 170k tokens. On a 5090, prefer a Compressed size and short clips.

Example graph: `example_workflows/devil_magi2_video_refmod.json`.

## Requirements

- ComfyUI with the native MiniMax-H3 Ref2VA nodes, for Devil H3 Ref2VA Encode + LoRA. Favorite, Workflow Helper, and Workflow Note do not need those nodes.
- [MAGI-2-ComfyUI](https://github.com/alisson-anjos/MAGI-2-ComfyUI) for Devil MAGI-2 Preview Sampler, Devil MAGI-2 Resolution Selector, and Devil MAGI-2 Video RefMods. Put madebyollin `taew2_2.safetensors` in `models/vae_approx` for Tiny VAE previews. Video RefMod Create and Apply need that pack at run time. The rest of devil-nodes still loads without it.
- Python 3.10 or newer
- Devil H3 Ref2VA Encode + LoRA uses `av` (PyAV), `imageio-ffmpeg` 0.7.0, safetensors, and huggingface_hub. Codec pruning also needs the `codecopsd-codec` wheel. The install command is in the node section above. That wheel is not published for macOS.
- Model file downloads use the Python standard library. Hugging Face downloads use `huggingface_hub` when it is installed. If it is not, and `hf` or `huggingface-cli` is on `PATH`, that command is used. Otherwise the file is fetched over HTTPS. `b2:` links need `rclone` on `PATH`.

## Nodes in this pack

| Node | Runs on | What it does |
| --- | --- | --- |
| Favorite | The browser only | Pans and zooms to a saved canvas anchor |
| Workflow Helper | The browser, plus download routes on this ComfyUI | Shareable card: title, how-to, model downloads, pack checks, links |
| Workflow Note | The browser, plus a read-only folder list on this ComfyUI | How-to card: title, subtitle, author, model links, pack checks |
| Workflow Note Tile | The browser, same folder list | The same note as a compact tile |
| Devil H3 Ref2VA Encode + LoRA (CodecOPSD) | This ComfyUI | CodecOPSD Ref2VA LoRA and reference encode in one node |
| Devil MAGI-2 Preview Sampler | This ComfyUI | Wraps a core SAMPLER so MAGI-2 sampling shows a live step preview |
| Devil MAGI-2 Resolution Selector | This ComfyUI | MAGI-2 width and height from aspect ratio and quality |
| Devil MAGI-2 Video RefMod Create | This ComfyUI | Trim, encode, and save a named MAGI-2 video reference |
| Devil MAGI-2 Video RefMod Load | This ComfyUI | Load up to 4 saved Video RefMods with strength |
| Devil MAGI-2 Video RefMod Apply | This ComfyUI | Merge Video RefMods into MAGI-2 spec and latents |
| Devil MAGI-2 Reference Control | This ComfyUI | Per-video strength, drop, and experimental latent trim |

More nodes can be added under `py/` without changing how Favorite is loaded. See the layout below.

## Layout

```text
devil-nodes/
  __init__.py                 pack entry: merges node mappings, serves web/
  py/favorite.py              Favorite's slot (no backend execution)
  py/workflow_helper.py       Workflow Helper node (card JSON, no prompt)
  py/helper_download.py       download routes into known model folders
  py/workflow_note.py         Workflow Note and Workflow Note Tile
  py/h3_ref2va.py             Devil H3 Ref2VA Encode + LoRA
  py/magi2_preview.py         Devil MAGI-2 Preview Sampler
  py/magi2_resolution.py      Devil MAGI-2 Resolution Selector
  py/magi2_video_refmod.py    Devil MAGI-2 Video RefMods and Reference Control
  py/codecopsd/               vendored CodecOPSD Ref2VA code (see NOTICE)
  example_workflows/          Devil H3 anime-karate turbo4 graph and MAGI-2 Video RefMod graph
  web/favorite.js             Favorite
  web/favorite_anchor.js
  web/workflow_helper.js      Workflow Helper card
  web/workflow_helper_card.js card JSON, Markdown, installed-file match
  web/workflow_note.js        Workflow Note on the graph
  web/workflow_note_model.js  note JSON, Markdown, file and pack checks
  pyproject.toml
  icon.png
  banner.png
```

## Author

ComfyUIdev

Repository: https://github.com/ComfyUIdev/devil-nodes

Issues: https://github.com/ComfyUIdev/devil-nodes/issues

## License

Devil Nodes is [MIT](LICENSE), except `py/codecopsd/`.

That directory is CodecOPSD, Copyright (c) 2026 The CodecOPSD Authors (Boyang Wang, Kevin Blackburn-Matzen, Oindrila Saha, Matheus Gadelha, Zezhou Cheng). Research use only. Commercial use needs a license from the authors. See [py/codecopsd/LICENSE](py/codecopsd/LICENSE) and [py/codecopsd/NOTICE](py/codecopsd/NOTICE). `vlm.py`, `vae_encode.py`, and `h3_helpers.py` derive from ComfyUI, which is GPL-3.0.
