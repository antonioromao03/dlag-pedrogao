"""pedrogao: code for the DLAG course project on the June 2017 Pedrógão Grande wildfire.

Modules:
    paths      project folders (import these instead of hard-coding paths)
    raster     read the layers in data/processed (no-data masking, DN to reflectance)
    viz        plotting helpers for maps on the shared grid
    baselines  spectral-index baselines (NBR, dNBR)
    dataset    tiling, normalisation and train/val/test splits
    models     model definitions
    train      training loop, callable from notebooks or the command line
    metrics    evaluation metrics
"""
