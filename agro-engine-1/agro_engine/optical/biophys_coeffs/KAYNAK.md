# ESA Sentinel-2 biophysical processor coefficients

Source: ESA SNAP Sentinel-2 Toolbox, `s2tbx-biophysical/src/main/resources/auxdata/3_0`
(https://github.com/senbox-org/s2tbx, commit 33f36f1, 2023-04-25).

Method: Weiss, M., Baret, F. (2016). S2ToolBox Level 2 products: LAI, FAPAR, FCOVER.
Version 1.1. INRA (ATBD).

The repository is licensed under GPL-3.0. This folder contains only the numerical coefficients; the algorithm
is written independently in `agro_engine/optical/biophys.py`. Before distributing it as a product
(e.g. handing the software itself to a customer), the licence situation must be
confirmed legally.

Units (from the output ranges and the ATBD): LAI m²/m²; LAI_Cab µg/cm² (canopy chlorophyll
per ground area); LAI_Cw g/cm² (canopy water); FCOVER, FAPAR 0–1.
