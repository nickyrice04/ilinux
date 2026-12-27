# SPDX-License-Identifier: MIT
"""The photographs as the blur model wants them: like a camera picture (wider than tall), 256 x 256, red green blue, 0 to 1."""
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent


def picture(path):
    im = Image.open(path).convert("RGB")
    w, h = im.size
    return im.crop((0, int(h * .05), w, int(h * .05) + int(w * .75))) if h > w else im


def model_input(im):
    return np.ascontiguousarray((np.asarray(im.resize((256, 256), Image.BILINEAR), np.float32) / 255).transpose(2, 0, 1)[None])


def everything():
    return {p.stem: model_input(picture(p)) for p in sorted((HERE / "photos" / "raw").glob("*.jpg"))}
