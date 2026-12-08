"""Shared chart styling so notebook figures and the dashboard use the same colours.

Region colours follow a fixed categorical order (colour-blind checked for
adjacent series) and always follow the region, never its rank.
"""

import matplotlib as mpl

REGION_ORDER = ["AFR", "AMR", "EMR", "EUR", "SEA", "WPR"]
REGION_COLORS = {
    "AFR": "#257de0",  # blue
    "AMR": "#f47230",  # orange
    "EMR": "#00b894",  # aqua
    "EUR": "#f2a600",  # yellow
    "SEA": "#ee7fac",  # magenta
    "WPR": "#008a17",  # green
    "WLD": "#191919",  # world total: neutral ink
}
TEXT = "#191919"
MUTED = "#666666"
GRID = "#e6e6e6"


def apply() -> None:
    """Apply a quiet, consistent matplotlib style."""
    mpl.rcParams.update(
        {
            "figure.dpi": 110,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.edgecolor": GRID,
            "axes.labelcolor": TEXT,
            "axes.titlesize": 12,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "axes.grid.axis": "y",
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "lines.linewidth": 2,
            "legend.frameon": False,
            "font.size": 10,
        }
    )
