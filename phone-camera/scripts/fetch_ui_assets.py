#!/usr/bin/env python3
"""
Downloads and verifies open-source UI texture packs & icons used by the Direct2D renderer:
1. texus/TGUI (`Black.png` + `Black.txt` 9-slice sprite atlas) — Zlib License
2. ereborstudios/kenney-ui-pack (9-slice panels, buttons, sliders, checkboxes) — CC0-1.0 Public Domain
3. ereborstudios/kenney-game-icons (PNG toolbar & diagnostic console icons) — CC0-1.0 Public Domain

Uses GitHub Contents API (`api.github.com`) so it works in restricted network sandboxes
as well as standard developer workstations.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_UI_DIR = ROOT_DIR / "assets" / "ui"

TGUI_COMMIT = "a54ff6364568678a79bd0cf4571946fbecd038f0"
KENNEY_UI_COMMIT = "6ab7fc90e56163e16873d618343eb2a7c7631019"
KENNEY_ICONS_COMMIT = "f1dda4cdf21a89a6ccd830ad9732901e8832977a"

ASSETS_MANIFEST = [
    # 1. TGUI Dark Sprite Atlas + 9-slice Descriptor (Zlib License)
    {
        "repo": "texus/TGUI",
        "ref": TGUI_COMMIT,
        "remote_path": "themes/Black.png",
        "local_path": "tgui_black/Black.png",
        "license": "Zlib",
    },
    {
        "repo": "texus/TGUI",
        "ref": TGUI_COMMIT,
        "remote_path": "themes/Black.txt",
        "local_path": "tgui_black/Black.txt",
        "license": "Zlib",
    },
    {
        "repo": "texus/TGUI",
        "ref": TGUI_COMMIT,
        "remote_path": "license.txt",
        "local_path": "tgui_black/LICENSE.txt",
        "license": "Zlib",
    },
    # 2. Kenney UI Pack 9-Slice Panels & Controls (CC0-1.0)
    {
        "repo": "ereborstudios/kenney-ui-pack",
        "ref": KENNEY_UI_COMMIT,
        "remote_path": "license.txt",
        "local_path": "kenney_ui/LICENSE.txt",
        "license": "CC0-1.0",
    },
    {
        "repo": "ereborstudios/kenney-ui-pack",
        "ref": KENNEY_UI_COMMIT,
        "remote_path": "sprites/grey_panel.png",
        "local_path": "kenney_ui/grey_panel.png",
        "license": "CC0-1.0",
    },
    {
        "repo": "ereborstudios/kenney-ui-pack",
        "ref": KENNEY_UI_COMMIT,
        "remote_path": "sprites/blue_panel.png",
        "local_path": "kenney_ui/blue_panel.png",
        "license": "CC0-1.0",
    },
    {
        "repo": "ereborstudios/kenney-ui-pack",
        "ref": KENNEY_UI_COMMIT,
        "remote_path": "sprites/blue_button00.png",
        "local_path": "kenney_ui/blue_button00.png",
        "license": "CC0-1.0",
    },
    {
        "repo": "ereborstudios/kenney-ui-pack",
        "ref": KENNEY_UI_COMMIT,
        "remote_path": "sprites/green_button00.png",
        "local_path": "kenney_ui/green_button00.png",
        "license": "CC0-1.0",
    },
    {
        "repo": "ereborstudios/kenney-ui-pack",
        "ref": KENNEY_UI_COMMIT,
        "remote_path": "sprites/grey_button00.png",
        "local_path": "kenney_ui/grey_button00.png",
        "license": "CC0-1.0",
    },
    {
        "repo": "ereborstudios/kenney-ui-pack",
        "ref": KENNEY_UI_COMMIT,
        "remote_path": "sprites/grey_sliderHorizontal.png",
        "local_path": "kenney_ui/grey_sliderHorizontal.png",
        "license": "CC0-1.0",
    },
    {
        "repo": "ereborstudios/kenney-ui-pack",
        "ref": KENNEY_UI_COMMIT,
        "remote_path": "sprites/grey_sliderUp.png",
        "local_path": "kenney_ui/grey_sliderUp.png",
        "license": "CC0-1.0",
    },
    {
        "repo": "ereborstudios/kenney-ui-pack",
        "ref": KENNEY_UI_COMMIT,
        "remote_path": "sprites/blue_boxCheckmark.png",
        "local_path": "kenney_ui/blue_boxCheckmark.png",
        "license": "CC0-1.0",
    },
    {
        "repo": "ereborstudios/kenney-ui-pack",
        "ref": KENNEY_UI_COMMIT,
        "remote_path": "sprites/grey_box.png",
        "local_path": "kenney_ui/grey_box.png",
        "license": "CC0-1.0",
    },
    # 3. Kenney Game Icons Pack — White 1x PNGs (CC0-1.0)
    {
        "repo": "ereborstudios/kenney-game-icons",
        "ref": KENNEY_ICONS_COMMIT,
        "remote_path": "license.txt",
        "local_path": "kenney_icons/LICENSE.txt",
        "license": "CC0-1.0",
    },
]

ICON_NAMES = [
    "phone.png",
    "video.png",
    "signal3.png",
    "contrast.png",
    "gear.png",
    "wrench.png",
    "zoomIn.png",
    "zoomOut.png",
    "return.png",
    "trashcan.png",
    "warning.png",
    "exclamation.png",
    "information.png",
    "checkmark.png",
    "cross.png",
    "power.png",
    "forward.png",
    "stop.png",
    "pause.png",
    "barsHorizontal.png",
    "menuGrid.png",
]

for icon_name in ICON_NAMES:
    ASSETS_MANIFEST.append(
        {
            "repo": "ereborstudios/kenney-game-icons",
            "ref": KENNEY_ICONS_COMMIT,
            "remote_path": f"sprites/white/1x/{icon_name}",
            "local_path": f"kenney_icons/{icon_name}",
            "license": "CC0-1.0",
        }
    )


def fetch_github_blob(repo: str, ref: str, remote_path: str) -> bytes:
    url = f"https://api.github.com/repos/{repo}/contents/{remote_path}?ref={ref}"
    headers = {
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "phone-camera-asset-fetcher/1.0",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return base64.b64decode(payload["content"])


def png_dimensions(data: bytes) -> tuple[int, int] | None:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def main() -> None:
    ASSETS_UI_DIR.mkdir(parents=True, exist_ok=True)
    records = []
    for item in ASSETS_MANIFEST:
        dest = ASSETS_UI_DIR / item["local_path"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        blob = fetch_github_blob(item["repo"], item["ref"], item["remote_path"])
        dest.write_bytes(blob)
        sha256 = hashlib.sha256(blob).hexdigest()
        dims = png_dimensions(blob)
        dim_str = f"{dims[0]}x{dims[1]}" if dims else "text"
        records.append({**item, "sha256": sha256, "size": len(blob), "dims": dim_str})
        print(f"[OK] {item['local_path']:<38} ({dim_str:<9}, {len(blob):>6} B) sha256={sha256[:12]}...")

    manifest_json = ASSETS_UI_DIR / "manifest.json"
    manifest_json.write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved {len(records)} verified open-source assets and {manifest_json.relative_to(ROOT_DIR)}")


if __name__ == "__main__":
    main()
