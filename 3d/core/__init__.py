# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Marco Sumari Tellez and IngeTrazo contributors.
"""IngeTrazo core: configuration, scene graph, camera, geometry primitives, layers."""

# numpy's BLAS on one thread (owner 30 Dec: the dome's truss solve, ~300 unknowns, took 2.5 s alone and 200 s while
# other work ran — the BLAS threads fought each other); set before numpy loads, a user's own setting kept
import os as _os

for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    _os.environ.setdefault(_k, "1")

