"""Small residuals for fitting a still life. All pixel positions use a top-left origin."""

import numpy as np


def project(xyz, frame, focal_px, roll=0.0):
    """Project camera-space rows (right, up, positive depth). Roll is clockwise in radians."""
    points = np.asarray(xyz, dtype=float)
    dims = np.asarray(frame, dtype=float)
    if points.ndim != 2 or points.shape[1] != 3 or not len(points):
        raise ValueError("Expected a nonempty N by 3 array of camera coordinates")
    if not np.isfinite(points).all() or (points[:, 2] <= 0).any():
        raise ValueError("All landmarks must be finite and in front of the camera")
    if (
        dims.shape != (2,)
        or not np.isfinite(dims).all()
        or (dims <= 0).any()
        or not np.isfinite([focal_px, roll]).all()
        or focal_px <= 0
    ):
        raise ValueError("Check (width, height), focal length in pixels and roll")
    x, y, depth = points.T
    xy = (focal_px / depth)[None, :] * np.array([x, -y])
    co, si = np.cos(roll), np.sin(roll)
    return dims * 0.5 + (np.array([[co, -si], [si, co]]) @ xy).T


def outline_errors(xy, limits):
    """Signed pixel residuals for observed extrema, ordered left, top, right, bottom.

    Pass N x 2 projected points and four limits, or one such set per object.
    Use None or NaN for an obscured, cropped or unmeasured edge. Both inputs
    must be in the same image coordinates. Never infer missing edges from a crop.
    """
    points = np.asarray(xy, dtype=float)
    marks = np.asarray(limits, dtype=float)
    if (
        points.ndim not in (2, 3)
        or points.shape[-1] != 2
        or not points.size
        or not np.isfinite(points).all()
        or marks.shape != points.shape[:-2] + (4,)
    ):
        raise ValueError("Expected N x 2 projections and four outline limits per object")
    if np.isinf(marks).any() or (marks[..., :2] > marks[..., 2:]).any():
        raise ValueError("Invalid visible outline limits")
    bounds = np.concatenate([points.min(axis=-2), points.max(axis=-2)], axis=-1)
    return (bounds - marks)[np.isfinite(marks)]
