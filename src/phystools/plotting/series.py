"""
Data structures representing plot series.
"""
from dataclasses import dataclass
from typing import Literal
import numpy as np
from matplotlib.colors import is_color_like
PlotKind = Literal[
    "line",
    "scatter",
    "line+scatter",
]
NormalizationMode = Literal[
    "none",
    "first",
    "value",
    "at_x",
]


@dataclass
class PlotSeries:
    """
    One data series to be displayed by PlotLab.

    Parameters
    ----------
    name
        Label shown in the legend.

    x, y
        Numerical data.

    kind
        One of:
            line
            scatter
            line+scatter

    visible
        Whether this series is currently displayed.

    x_scale, y_scale
        Multiplicative transformations applied before plotting.

    normalization
        Y normalization mode:

            none
                No normalization.

            first
                Divide by the first Y value after sorting.

            value
                Divide by normalization_value.

            at_x
                Divide by Y evaluated at normalization_x.
                Linear interpolation is used when necessary.

    normalization_value
        Reference value when normalization="value".

    normalization_x
        Reference x coordinate when normalization="at_x".
        For F(B)/F(0), use normalization_x=0.

    linewidth
        Line width in points. None uses the figure preset.

    linestyle
        Matplotlib line style, or "auto" to distinguish curves by stroke pattern.

    marker
        Marker used for scatter or line+scatter.

    marker_size
        Scatter marker size.

    alpha
        Transparency.
    """
    name: str
    x: np.ndarray
    y: np.ndarray
    kind: PlotKind = "line"
    visible: bool = True
    x_scale: float = 1.0
    y_scale: float = 1.0
    normalization: NormalizationMode = "none"
    normalization_value: float | None = None
    normalization_x: float = 0.0
    linewidth: float | None = None
    linestyle: str = "auto"
    marker: str | None = None
    marker_size: float = 42.0
    alpha: float = 1.0
    color: str | None = None
    preserve_gaps: bool = False

    def __post_init__(
        self,
    ):
        self.name = str(
            self.name
        )
        self.x = np.asarray(
            self.x,
            dtype=float,
        )
        self.y = np.asarray(
            self.y,
            dtype=float,
        )

        # ----------------------------------------------------
        # Shape validation
        # ----------------------------------------------------

        if self.x.ndim != 1:
            raise ValueError(
                "x must be a one-dimensional array."
            )

        if self.y.ndim != 1:
            raise ValueError(
                "y must be a one-dimensional array."
            )

        if self.x.shape != self.y.shape:
            raise ValueError(
                "x and y must have the same shape."
            )

        if len(self.x) == 0:
            raise ValueError(
                "A plot series cannot be empty."
            )

        # ----------------------------------------------------
        # Plot kind
        # ----------------------------------------------------

        valid_kinds = {
            "line",
            "scatter",
            "line+scatter",
        }
        if self.kind not in valid_kinds:
            raise ValueError(
                f"Unknown plot kind: {self.kind}"
            )

        # ----------------------------------------------------
        # Normalization
        # ----------------------------------------------------

        valid_normalizations = {
            "none",
            "first",
            "value",
            "at_x",
        }
        if (
            self.normalization
            not in valid_normalizations
        ):
            raise ValueError(
                "Unknown normalization mode: "
                f"{self.normalization}"
            )

        if (
            self.normalization == "value"
            and self.normalization_value
            is None
        ):
            raise ValueError(
                "normalization_value must be "
                "provided when normalization='value'."
            )

        # ----------------------------------------------------
        # Numeric properties
        # ----------------------------------------------------

        self.x_scale = float(
            self.x_scale
        )
        self.y_scale = float(
            self.y_scale
        )
        self.normalization_x = float(
            self.normalization_x
        )
        if self.linewidth is not None:
            self.linewidth = float(self.linewidth)
        self.marker_size = float(
            self.marker_size
        )
        self.alpha = float(
            self.alpha
        )
        if not (
            0.0 <= self.alpha <= 1.0
        ):
            raise ValueError(
                "alpha must satisfy 0 <= alpha <= 1."
            )
        if self.color is not None:
            self.color = str(self.color).strip()
            if not is_color_like(self.color):
                raise ValueError(f"Invalid Matplotlib color: {self.color}")

    @property
    def n_points(
        self,
    ) -> int:
        """
        Number of raw points.
        """
        return len(
            self.x
        )

    def copy(
        self,
        **changes,
    ):
        """
        Return a copy with selected attributes changed.

        Example
        -------
        normalized = series.copy(
            normalization="at_x",
            normalization_x=0.0,
        )
        """
        values = {
            "name":
                self.name,

            "x":
                self.x.copy(),

            "y":
                self.y.copy(),

            "kind":
                self.kind,

            "visible":
                self.visible,

            "x_scale":
                self.x_scale,

            "y_scale":
                self.y_scale,

            "normalization":
                self.normalization,

            "normalization_value":
                self.normalization_value,

            "normalization_x":
                self.normalization_x,

            "linewidth":
                self.linewidth,

            "linestyle":
                self.linestyle,

            "marker":
                self.marker,

            "marker_size":
                self.marker_size,

            "alpha":
                self.alpha,

            "color":
                self.color,

            "preserve_gaps":
                self.preserve_gaps,
        }
        values.update(
            changes
        )
        return PlotSeries(
            **values
        )
