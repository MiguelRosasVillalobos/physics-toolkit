"""
Plotting engine used by PlotLab.

This module contains no Tkinter code.
"""
from dataclasses import dataclass
import math
from pathlib import Path
from typing import Literal, Sequence
import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.ticker import AutoMinorLocator
from .series import PlotSeries
from .styles import (
    DEFAULT_STYLE,
    get_style,
)
from .transforms import (
    prepare_series_data,
)
AxisScale = Literal[
    "linear",
    "log",
]
LegendPosition = Literal[
    "inside",
    "outside",
    "none",
]


@dataclass
class PlotConfig:
    """
    Global configuration for one plot.
    """
    xlabel: str = "x"
    ylabel: str = "y"
    title: str = ""
    xlim: (
        tuple[float, float]
        | None
    ) = None
    ylim: (
        tuple[float, float]
        | None
    ) = None
    xscale: AxisScale = "linear"
    yscale: AxisScale = "linear"
    legend: LegendPosition = "inside"
    grid: bool = False
    minor_ticks: bool = True
    style: str = DEFAULT_STYLE
    figsize: tuple[float, float] = (
        8.0,
        6.0,
    )
    legend_location: str = "best"
    legend_anchor: tuple[float, float] | None = None
    legend_fontsize: float | None = None
    legend_columns: int = 1
    legend_title: str = ""
    legend_frame: bool = False
    xlabel_size: float | None = None
    ylabel_size: float | None = None
    title_size: float | None = None
    tick_size: float | None = None
    xlabel_position: tuple[float, float] | None = None
    ylabel_position: tuple[float, float] | None = None
    title_position: tuple[float, float] | None = None

    def __post_init__(
        self,
    ):
        if self.xscale not in {
            "linear",
            "log",
        }:
            raise ValueError(
                f"Invalid x scale: {self.xscale}"
            )

        if self.yscale not in {
            "linear",
            "log",
        }:
            raise ValueError(
                f"Invalid y scale: {self.yscale}"
            )

        if self.legend not in {
            "inside",
            "outside",
            "none",
        }:
            raise ValueError(
                f"Invalid legend mode: {self.legend}"
            )

        if self.xlim is not None:
            if not all(map(math.isfinite, self.xlim)) or self.xlim[0] >= self.xlim[1]:
                raise ValueError(
                    "xlim must satisfy xmin < xmax."
                )

        if self.ylim is not None:
            if not all(map(math.isfinite, self.ylim)) or self.ylim[0] >= self.ylim[1]:
                raise ValueError(
                    "ylim must satisfy ymin < ymax."
                )
        if self.legend_columns < 1:
            raise ValueError("legend_columns must be at least 1.")
        if len(self.figsize) != 2 or not all(math.isfinite(value) and value > 0 for value in self.figsize):
            raise ValueError("figsize must contain two positive finite values.")
        for name in ("legend_fontsize", "xlabel_size", "ylabel_size", "title_size", "tick_size"):
            value = getattr(self, name)
            if value is not None and (not math.isfinite(value) or value <= 0):
                raise ValueError(f"{name} must be positive.")
        for name in ("legend_anchor", "xlabel_position", "ylabel_position", "title_position"):
            position = getattr(self, name)
            if position is not None and (len(position) != 2 or not all(map(math.isfinite, position))):
                raise ValueError(f"{name} must contain two finite coordinates.")

def _draw_series(
    ax: Axes,
    series: PlotSeries,
):
    """
    Draw one PlotSeries.
    """
    if not series.visible:
        return

    x, y = prepare_series_data(
        series
    )

    # ========================================================
    # Line
    # ========================================================

    if series.kind == "line":
        ax.plot(
            x,
            y,
            label=series.name,
            linewidth=(
                series.linewidth
            ),
            linestyle=(
                series.linestyle
            ),
            alpha=(
                series.alpha
            ),
            color=series.color,
        )

    # ========================================================
    # Scatter
    # ========================================================

    elif series.kind == "scatter":
        marker = (
            series.marker
            if series.marker is not None
            else "o"
        )
        ax.scatter(
            x,
            y,
            label=series.name,
            marker=marker,
            s=(
                series.marker_size
            ),
            alpha=(
                series.alpha
            ),
            color=series.color,
        )

    # ========================================================
    # Line + markers
    # ========================================================

    elif (
        series.kind
        == "line+scatter"
    ):
        marker = (
            series.marker
            if series.marker is not None
            else "o"
        )
        ax.plot(
            x,
            y,
            label=series.name,
            linewidth=(
                series.linewidth
            ),
            linestyle=(
                series.linestyle
            ),
            marker=marker,
            markersize=(
                series.marker_size
                ** 0.5
            ),
            alpha=(
                series.alpha
            ),
            color=series.color,
        )

def draw_plot(
    ax: Axes,
    series: Sequence[PlotSeries],
    config: PlotConfig | None = None,
    clear: bool = True,
):
    """
    Draw one complete plot onto an existing Matplotlib Axes.

    This is the function used by the PlotLab GUI and plotting API.
    """
    if config is None:
        config = PlotConfig()

    if clear:
        ax.clear()

    # ========================================================
    # Data
    # ========================================================

    for item in series:
        _draw_series(
            ax,
            item,
        )

    # ========================================================
    # Axis scales
    # ========================================================

    ax.set_xscale(
        config.xscale
    )
    ax.set_yscale(
        config.yscale
    )

    # ========================================================
    # Labels
    # ========================================================

    preset = get_style(config.style)
    ax.set_xlabel(config.xlabel, fontsize=config.xlabel_size or preset.get("axes.labelsize", 30))
    ax.set_ylabel(config.ylabel, fontsize=config.ylabel_size or preset.get("axes.labelsize", 30))
    ax.tick_params(axis="x", labelsize=config.tick_size or preset.get("xtick.labelsize", 25))
    ax.tick_params(axis="y", labelsize=config.tick_size or preset.get("ytick.labelsize", 25))
    if config.xlabel_size is not None:
        ax.xaxis.label.set_size(config.xlabel_size)
    if config.ylabel_size is not None:
        ax.yaxis.label.set_size(config.ylabel_size)
    if config.title:
        title_options = {"fontsize": config.title_size or preset.get("axes.titlesize", 30)}
        ax.set_title(config.title, **title_options)
    if config.title_position is not None:
        ax.title.set_position(config.title_position)
    if config.xlabel_position is not None:
        ax.xaxis.set_label_coords(*config.xlabel_position)
    if config.ylabel_position is not None:
        ax.yaxis.set_label_coords(*config.ylabel_position)
    if config.tick_size is not None:
        ax.tick_params(labelsize=config.tick_size)

    for text in (ax.xaxis.label, ax.yaxis.label, ax.title, *ax.get_xticklabels(), *ax.get_yticklabels()):
        text.set_fontfamily(preset.get("font.family", "serif"))

    # ========================================================
    # Limits
    # ========================================================

    if config.xlim is not None:
        ax.set_xlim(
            config.xlim
        )

    if config.ylim is not None:
        ax.set_ylim(
            config.ylim
        )

    # ========================================================
    # Ticks
    # ========================================================

    ax.tick_params(
        axis="both",
        which="both",
        direction="in",
        top=True,
        right=True,
    )
    if config.minor_ticks:
        if config.xscale == "linear":
            ax.xaxis.set_minor_locator(
                AutoMinorLocator()
            )

        if config.yscale == "linear":
            ax.yaxis.set_minor_locator(
                AutoMinorLocator()
            )

        if (
            config.xscale == "log"
            or config.yscale == "log"
        ):
            ax.minorticks_on()
    else:
        ax.minorticks_off()

    # ========================================================
    # Grid
    # ========================================================

    # Make the grid switch visibly affect the plot. Minor grid lines follow
    # the Minor ticks option, while the main grid remains available alone.
    ax.set_axisbelow(True)
    if config.grid:
        ax.grid(
            True,
            which="major",
            axis="both",
            color="#9aa8b5",
            linestyle="-",
            linewidth=0.75,
            alpha=0.58,
        )
        if config.minor_ticks:
            ax.grid(
                True,
                which="minor",
                axis="both",
                color="#b9c4ce",
                linestyle=":",
                linewidth=0.55,
                alpha=0.48,
            )
        else:
            ax.grid(False, which="minor", axis="both")
    else:
        # Do not pass styling kwargs while disabling: Matplotlib interprets
        # grid(False, color=...) as a request to enable the grid.
        ax.grid(False, which="major", axis="both")
        ax.grid(False, which="minor", axis="both")

    # ========================================================
    # Legend
    # ========================================================

    visible_series = [
        item
        for item in series
        if item.visible
    ]
    if (
        config.legend != "none"
        and visible_series
    ):
        if (
            config.legend
            == "inside"
        ):
            ax.legend(
                frameon=config.legend_frame,
                loc=config.legend_location,
                bbox_to_anchor=config.legend_anchor,
                fontsize=config.legend_fontsize or preset.get("legend.fontsize", 25),
                title_fontsize=config.legend_fontsize or preset.get("legend.title_fontsize", preset.get("legend.fontsize", 25)),
                ncol=config.legend_columns,
                title=config.legend_title or None,
            )

        elif (
            config.legend
            == "outside"
        ):
            ax.legend(
                loc=config.legend_location,
                bbox_to_anchor=(config.legend_anchor or (1.02, 0.5)),
                frameon=config.legend_frame,
                fontsize=config.legend_fontsize or preset.get("legend.fontsize", 25),
                title_fontsize=config.legend_fontsize or preset.get("legend.title_fontsize", preset.get("legend.fontsize", 25)),
                ncol=config.legend_columns,
                title=config.legend_title or None,
            )

    return ax

def create_figure(
    series: Sequence[PlotSeries],
    config: PlotConfig | None = None,
):
    """
    Create a new Figure and Axes and draw the requested series.

    Returns
    -------
    figure, axes
    """
    if config is None:
        config = PlotConfig()

    style = get_style(
        config.style
    )
    with plt.rc_context(
        style
    ):
        figure, ax = plt.subplots(
            figsize=(
                config.figsize
            )
        )
        draw_plot(
            ax=ax,
            series=series,
            config=config,
            clear=False,
        )
        figure.tight_layout()

    return (
        figure,
        ax,
    )

def export_figure(
    figure: Figure,
    filename,
    dpi: int = 300,
):
    """
    Export a Matplotlib Figure.

    Supported formats:
        PDF
        SVG
        PNG
    """
    filename = Path(
        filename
    )
    suffix = (
        filename.suffix.lower()
    )
    valid_suffixes = {
        ".pdf",
        ".svg",
        ".png",
    }
    if suffix not in valid_suffixes:
        raise ValueError(
            "Unsupported figure format. "
            "Use .pdf, .svg or .png."
        )

    filename.parent.mkdir(
        parents=True,
        exist_ok=True,
    )
    kwargs = {
        "bbox_inches":
            "tight",
    }
    if suffix == ".png":
        kwargs["dpi"] = int(
            dpi
        )

    figure.savefig(
        filename,
        **kwargs,
    )
    return filename

def plot_and_export(
    series: Sequence[PlotSeries],
    filename,
    config: PlotConfig | None = None,
    dpi: int = 300,
):
    """
    Convenience function:

        series
          -> figure
          -> export
    """
    figure, ax = create_figure(
        series=series,
        config=config,
    )
    export_figure(
        figure=figure,
        filename=filename,
        dpi=dpi,
    )
    return (
        figure,
        ax,
    )
