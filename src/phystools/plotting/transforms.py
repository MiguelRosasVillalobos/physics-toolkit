"""
Numerical transformations used by PlotLab.
"""
import numpy as np
from .series import PlotSeries

def clean_xy(
    x,
    y,
):
    """
    Remove NaN/inf entries and sort data by x.
    """
    x = np.asarray(
        x,
        dtype=float,
    )
    y = np.asarray(
        y,
        dtype=float,
    )
    if x.shape != y.shape:
        raise ValueError(
            "x and y must have the same shape."
        )

    mask = (
        np.isfinite(x)
        & np.isfinite(y)
    )
    x = x[mask]
    y = y[mask]
    if len(x) == 0:
        raise ValueError(
            "No finite data points remain."
        )

    order = np.argsort(
        x
    )
    return (
        x[order],
        y[order],
    )

def normalize_y(
    x,
    y,
    mode="none",
    value=None,
    x0=0.0,
):
    """
    Normalize y according to the requested mode.

    Parameters
    ----------
    mode
        none
        first
        value
        at_x

    value
        Used when mode='value'.

    x0
        Reference x coordinate when mode='at_x'.

    Returns
    -------
    normalized_y, reference
    """
    x = np.asarray(
        x,
        dtype=float,
    )
    y = np.asarray(
        y,
        dtype=float,
    )
    if mode == "none":
        return (
            y.copy(),
            1.0,
        )

    # --------------------------------------------------------
    # First value
    # --------------------------------------------------------

    if mode == "first":
        reference = float(
            y[0]
        )

    # --------------------------------------------------------
    # Explicit value
    # --------------------------------------------------------

    elif mode == "value":
        if value is None:
            raise ValueError(
                "A normalization value is required."
            )

        reference = float(
            value
        )

    # --------------------------------------------------------
    # Value at specified x
    # --------------------------------------------------------

    elif mode == "at_x":
        x0 = float(
            x0
        )
        xmin = float(
            np.min(x)
        )
        xmax = float(
            np.max(x)
        )
        if not (
            xmin <= x0 <= xmax
        ):
            raise ValueError(
                f"Normalization point x={x0} "
                f"is outside the data range "
                f"[{xmin}, {xmax}]."
            )

        reference = float(
            np.interp(
                x0,
                x,
                y,
            )
        )

    else:
        raise ValueError(
            f"Unknown normalization mode: {mode}"
        )

    # --------------------------------------------------------
    # Protect against division by zero
    # --------------------------------------------------------

    if not np.isfinite(
        reference
    ):
        raise ValueError(
            "Normalization reference is not finite."
        )

    if np.isclose(
        reference,
        0.0,
    ):
        raise ValueError(
            "Cannot normalize by zero."
        )

    return (
        y / reference,
        reference,
    )

def prepare_series_data(
    series: PlotSeries,
):
    """
    Apply all numerical transformations associated with a series.

    Transformation order:

        raw data
            ↓
        finite filtering
            ↓
        sorting
            ↓
        x scaling
            ↓
        y scaling
            ↓
        normalization

    Returns
    -------
    x, y
    """
    if series.preserve_gaps:
        valid_x = np.isfinite(series.x)
        x, y = series.x[valid_x], series.y[valid_x]
        order = np.argsort(x)
        x, y = x[order], y[order]
    else:
        x, y = clean_xy(series.x, series.y)

    # --------------------------------------------------------
    # Unit scaling
    # --------------------------------------------------------

    x = (
        series.x_scale
        * x
    )
    y = (
        series.y_scale
        * y
    )

    # --------------------------------------------------------
    # Normalization reference must use the transformed x axis.
    # --------------------------------------------------------

    y, _ = normalize_y(
        x,
        y,
        mode=(
            series.normalization
        ),
        value=(
            series.normalization_value
        ),
        x0=(
            series.normalization_x
        ),
    )
    return (
        x,
        y,
    )
