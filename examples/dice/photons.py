"""Optical settings for this particular set of dice and its 112 mm square receiver."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import caustics

# Reference tint estimates at 1/1.46 of a nominal side length.
colours = {
    "Blue": (0.00004, 0.29, 0.84),
    "Plum": (0.64, 0.012, 0.69),
    "Green": (0.0002, 0.97, 0.0004),
    "Red": (0.95, 0.0005, 0.02),
    "Violet": (0.74, 0.078, 0.89),
    "Lemon": (1.0, 0.88, 0.0005),
}


def bake(geometry_path, output):
    transmission = {name: np.asarray(tint) ** 1.46 for name, tint in colours.items()}
    grid = caustics.bake(
        geometry_path,
        transmission,
        span=7.0,
        resolution=1372,
        ior=1.485,
        launch=(-3.85, -3.15, 6.0),
        batches=176,
    )
    with output.open("xb") as stream:
        np.save(stream, grid, allow_pickle=False)
