"""Small plotting helpers shared by the notebooks (maps on the EPSG:32629 grid)."""
from __future__ import annotations

import numpy as np


def stretch(rgb: np.ndarray, lo: float = 0.0, hi: float = 0.25, gamma: float = 1.0) -> np.ndarray:
    """Linear reflectance stretch to [0, 1] for display, with masked pixels set to white.

    Use the same ``lo``/``hi`` for images that are compared, so a change between dates
    is a change in the scene, not in the stretch.
    """
    data = np.ma.getdata(rgb).astype("float32")
    out = np.clip((data - lo) / (hi - lo), 0, 1) ** (1 / gamma)
    mask = np.ma.getmaskarray(rgb)
    if mask.any():
        out[mask.any(axis=-1) if out.ndim == 3 else mask] = 1.0
    return out


def block_reduce(a: np.ndarray, k: int, func=np.any) -> np.ndarray:
    """Downsample a 2-D array by ``k`` with ``func`` over each k x k block (edges cropped).

    ``np.any`` keeps thin features (one-pixel label edges) that nearest-neighbour
    decimation would drop; ``np.mean`` gives the fraction of each block.
    """
    r, c = (a.shape[0] // k) * k, (a.shape[1] // k) * k
    return func(np.asarray(a)[:r, :c].reshape(r // k, k, c // k, k), axis=(1, 3))


def add_perimeter(ax, gdf, color: str = "yellow", lw: float = 0.8, **kw):
    """Draw polygon outlines (no fill) of a GeoDataFrame in the axes' CRS (EPSG:32629)."""
    gdf.boundary.plot(ax=ax, color=color, linewidth=lw, **kw)
    return ax


def km_axes(ax, decimals: int = 0):
    """Label axes in km of UTM 29N easting/northing instead of metres.

    Use ``decimals=1`` for zoomed maps a few km wide, so tick labels stay distinct.
    """
    ax.xaxis.set_major_formatter(lambda x, _: f"{x / 1000:.{decimals}f}")
    ax.yaxis.set_major_formatter(lambda y, _: f"{y / 1000:.{decimals}f}")
    ax.set_xlabel("Easting (km, UTM 29N)")
    ax.set_ylabel("Northing (km)")
    return ax
