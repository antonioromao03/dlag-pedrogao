"""Read the prepared rasters in data/processed as NumPy arrays.

Every layer in data/processed shares one grid: 4224 x 5322 pixels at 10 m in EPSG:32629,
extent 550320,4399020 : 592560,4452240 (see qgis/TUTORIAL.md, Step 13). Two files therefore
line up pixel for pixel, and an array index means the same ground position in every layer.

No-data conventions (handled by :func:`read_layer`):

- ``s2_<date>_<band>.tif``: Sentinel-2 L2A digital numbers (UInt16), no nodata tag. DN 0 means
  no data. Reflectance = (DN - 1000) / 10000 (processing baseline 05.00 adds a +1000 offset).
- ``s2_<date>_SCL.tif``: Sen2Cor scene classification (UInt8); class 0 means no data.
- ``nbr_*.tif``, ``dnbr_*.tif``, ``cloudmask_*.tif``: Float32, nodata tag -3.4e38.
- ``label_*.tif``: UInt8, nodata tag 255.
- ``aspect_10m.tif``, ``slope_10m.tif``: Float32, nodata tag -9999 (flat ground in aspect).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import geometry_mask

from pedrogao.paths import PROCESSED

S2_DATES = ("20170604", "20170614", "20170704", "20170714")
PRE_DATE = "20170614"   # closest clear scene before the fire (17 June 2017)
POST_DATE = "20170704"  # closest clear scene after it
S2_BANDS = ("B02", "B03", "B04", "B08", "B8A", "B11", "B12")

BOA_ADD_OFFSET = 1000       # L2A processing baseline >= 04.00
QUANTIFICATION_VALUE = 10000

# Sen2Cor SCL classes treated as cloud or shadow (same rule as cloudmask_*.tif):
# 3 cloud shadow, 8 cloud medium probability, 9 cloud high probability, 10 thin cirrus.
CLOUD_SCL_CLASSES = (3, 8, 9, 10)
SCL_NAMES = {
    0: "no data", 1: "saturated", 2: "dark area", 3: "cloud shadow", 4: "vegetation",
    5: "bare ground", 6: "water", 7: "unclassified", 8: "cloud (medium)",
    9: "cloud (high)", 10: "thin cirrus", 11: "snow",
}


def layer_path(name: str | Path) -> Path:
    """Path of a processed layer.

    ``name`` is a file stem in data/processed (``"dnbr_20170614_20170704"``), a file name
    with suffix, or a full path, which is returned unchanged.
    """
    p = Path(name)
    if p.is_absolute() or p.parent != Path("."):
        return p
    return PROCESSED / (p.name if p.suffix else f"{p.name}.tif")


def s2_name(date: str, band: str) -> str:
    """File stem of a Sentinel-2 band, e.g. ``s2_name("20170614", "B12") == "s2_20170614_B12"``."""
    if date not in S2_DATES:
        raise ValueError(f"unknown date {date!r}; expected one of {S2_DATES}")
    return f"s2_{date}_{band}"


def _is_s2_dn(path: Path) -> bool:
    stem = path.stem
    return stem.startswith("s2_") and not stem.endswith("_SCL")


def read_layer(name: str | Path, *, decimate: int = 1) -> np.ma.MaskedArray:
    """Read band 1 of a processed layer as a masked array.

    The mask is True where the pixel has no data: the file's nodata tag, non-finite floats,
    and DN 0 in Sentinel-2 band files (which carry no tag). Values are not rescaled or
    clipped; use :func:`dn_to_reflectance` or :func:`read_s2` for reflectance.

    Args:
        name: file stem, file name or path (see :func:`layer_path`).
        decimate: keep every ``decimate``-th pixel in each direction (nearest-neighbour
            read, for quick-look figures). 1 reads the full grid.

    Returns:
        ``np.ma.MaskedArray`` in the file's dtype, shape (rows, cols).
    """
    path = layer_path(name)
    with rasterio.open(path) as src:
        if decimate == 1:
            arr = src.read(1, masked=True)
        else:
            shape = (src.height // decimate, src.width // decimate)
            arr = src.read(1, masked=True, out_shape=shape, resampling=Resampling.nearest)
    arr = np.ma.asarray(arr)
    mask = np.ma.getmaskarray(arr).copy()
    if arr.dtype.kind == "f":
        mask |= ~np.isfinite(arr.data)
    if _is_s2_dn(path):
        mask |= arr.data == 0
    return np.ma.MaskedArray(arr.data, mask=mask)


def dn_to_reflectance(dn: np.ndarray | np.ma.MaskedArray) -> np.ma.MaskedArray:
    """Convert Sentinel-2 L2A digital numbers to surface reflectance.

    reflectance = (DN - 1000) / 10000. DN 0 (no data) and anything already masked stay
    masked. Values are not clipped: dark water can give zero or slightly negative
    reflectance (DN <= 1000), which is a valid measurement, not missing data.
    """
    dn = np.ma.asarray(dn)
    mask = np.ma.getmaskarray(dn) | (dn.data == 0)
    refl = (dn.data.astype("float32") - BOA_ADD_OFFSET) / QUANTIFICATION_VALUE
    return np.ma.MaskedArray(refl, mask=mask)


def read_s2(date: str, band: str, *, reflectance: bool = True, decimate: int = 1) -> np.ma.MaskedArray:
    """Read one Sentinel-2 band for one date, as reflectance (default) or raw DN.

    Example: ``nir = read_s2(PRE_DATE, "B08")``.
    """
    dn = read_layer(s2_name(date, band), decimate=decimate)
    return dn_to_reflectance(dn) if reflectance else dn


def read_rgb(date: str, *, decimate: int = 1) -> np.ma.MaskedArray:
    """True-colour reflectance stack (B04, B03, B02) with shape (rows, cols, 3)."""
    return np.ma.dstack([read_s2(date, b, decimate=decimate) for b in ("B04", "B03", "B02")])


def cloud_mask_from_scl(scl: np.ndarray) -> np.ndarray:
    """Boolean cloud-or-shadow mask from an SCL array (classes 3, 8, 9, 10)."""
    return np.isin(np.ma.getdata(scl), CLOUD_SCL_CLASSES)


def grid(name: str | Path = "label_icnf_10m") -> dict:
    """Grid of a processed layer: ``transform``, ``crs``, ``shape`` and ``bounds``."""
    with rasterio.open(layer_path(name)) as src:
        return {"transform": src.transform, "crs": src.crs,
                "shape": (src.height, src.width), "bounds": src.bounds}


def plot_extent(name: str | Path = "label_icnf_10m") -> tuple[float, float, float, float]:
    """``(left, right, bottom, top)`` in metres, for ``imshow(extent=...)`` in EPSG:32629."""
    b = grid(name)["bounds"]
    return (b.left, b.right, b.bottom, b.top)


def rasterize_mask(geometries, name: str | Path = "label_icnf_10m") -> np.ndarray:
    """Boolean array on the shared grid, True inside ``geometries`` (pixel-centre rule).

    ``geometries`` must already be in EPSG:32629, e.g. ``gpd.read_file(...).geometry``.
    """
    g = grid(name)
    return ~geometry_mask(list(geometries), out_shape=g["shape"], transform=g["transform"])
