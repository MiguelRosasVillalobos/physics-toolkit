"""
Plotting engine used by PlotLab.

This module contains no Tkinter code.
"""
from contextlib import ExitStack
from dataclasses import dataclass, field
import math
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from typing import Literal, Mapping, Sequence
import matplotlib.pyplot as plt
from matplotlib.artist import Artist
from matplotlib.axes import Axes
from matplotlib.colors import is_color_like, to_rgb, to_rgba
from matplotlib.figure import Figure
from matplotlib.legend import Legend
from matplotlib.legend_handler import HandlerTuple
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
PLOT_COLOR_LABELS = {
    "axes": "Axis lines and tick marks",
    "ticks": "Tick labels",
    "xlabel": "X axis label",
    "ylabel": "Y axis label",
    "title": "Plot title",
    "legend": "Legend text and title",
    "legend_background": "Legend background",
    "legend_border": "Legend border",
    "grid": "Grid lines",
}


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
    minor_ticks: bool | None = None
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
    legend_frame: bool | None = None
    xlabel_size: float | None = None
    ylabel_size: float | None = None
    title_size: float | None = None
    tick_size: float | None = None
    xlabel_position: tuple[float, float] | None = None
    ylabel_position: tuple[float, float] | None = None
    title_position: tuple[float, float] | None = None
    colors: dict[str, str] = field(default_factory=dict)
    legend_order: tuple[str, ...] = ()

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
        if not isinstance(self.colors, dict):
            raise ValueError("Plot colors must be a mapping.")
        for key, color in self.colors.items():
            if key not in PLOT_COLOR_LABELS or not isinstance(color, str) or not is_color_like(color):
                raise ValueError(f"Invalid plot color for {PLOT_COLOR_LABELS.get(key, key)}: {color!r}.")
            if key == "legend_background" and to_rgba(color)[3] != 1:
                raise ValueError("Choose an opaque legend background, such as #203040.")
        if not isinstance(self.legend_order, (tuple, list)) or not all(
            isinstance(item, str) for item in self.legend_order
        ):
            raise ValueError("Legend order must contain entry IDs.")
        self.legend_order = tuple(self.legend_order)

def _draw_series(
    ax: Axes,
    series: PlotSeries,
    preset: dict,
    index: int,
    gid: str | None,
):
    """
    Draw one PlotSeries.
    """
    if not series.visible:
        return

    x, y = prepare_series_data(
        series
    )
    linewidth = series.linewidth if series.linewidth is not None else preset.get("lines.linewidth", 2.0)
    linestyle = series.linestyle
    if linestyle == "auto":
        patterns = ("-", "--", "-.", ":")
        linestyle = patterns[index % len(patterns)]

    # ========================================================
    # Line
    # ========================================================

    if series.kind == "line":
        ax.plot(
            x,
            y,
            label=series.name,
            gid=gid,
            linewidth=linewidth,
            linestyle=linestyle,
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
            gid=gid,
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
            gid=gid,
            linewidth=linewidth,
            linestyle=linestyle,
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
    *,
    series_ids: Sequence[str] | None = None,
    legend_overlays: Mapping[Artist, Artist] | None = None,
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

    preset = get_style(config.style)
    colors = config.colors
    for index, item in enumerate(series):
        _draw_series(
            ax,
            item,
            preset,
            index,
            series_ids[index] if series_ids is not None else None,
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
    for key, text in (("xlabel", ax.xaxis.label), ("ylabel", ax.yaxis.label), ("title", ax.title)):
        if key in colors:
            text.set_color(colors[key])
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
        if "mathtext.fontset" in preset:
            text.set_math_fontfamily(preset["mathtext.fontset"])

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

    for side, spine in ax.spines.items():
        visibility = preset.get(f"axes.spines.{side}")
        if visibility is not None:
            spine.set_visible(visibility)
        if "axes.linewidth" in preset:
            spine.set_linewidth(preset["axes.linewidth"])
        if "axes" in colors:
            spine.set_edgecolor(colors["axes"])
    if "axes" in colors:
        ax.tick_params(which="both", color=colors["axes"])
    if "ticks" in colors:
        ax.tick_params(which="both", labelcolor=colors["ticks"])
    for axis, secondary_side in (("x", "top"), ("y", "right")):
        ax.tick_params(axis=axis, which="both", direction=preset.get(f"{axis}tick.direction", "in"),
                       **{secondary_side: preset.get(f"{axis}tick.{secondary_side}", True)})
        for which in ("major", "minor"):
            length = preset.get(f"{axis}tick.{which}.size")
            if length is not None:
                ax.tick_params(axis=axis, which=which, length=length)
    minor_ticks = config.minor_ticks
    if minor_ticks is None:
        minor_ticks = preset.get("xtick.minor.visible", True)
    if minor_ticks:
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
            color=colors.get("grid", "#9aa8b5"),
            linestyle="-",
            linewidth=0.75,
            alpha=0.58,
        )
        if minor_ticks:
            ax.grid(
                True,
                which="minor",
                axis="both",
                color=colors.get("grid", "#b9c4ce"),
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

    handles, labels = ax.get_legend_handles_labels()
    if config.legend != "none" and handles:
        legend_frame = config.legend_frame
        if legend_frame is None:
            legend_frame = preset.get("legend.frameon", True)
        anchor = config.legend_anchor
        if config.legend == "outside" and anchor is None:
            anchor = (1.02, 0.5)
        legend_size = config.legend_fontsize or preset.get("legend.fontsize", 25)
        if config.legend_order:
            order = {entry_id: index for index, entry_id in enumerate(config.legend_order)}
            indices = sorted(
                range(len(handles)),
                key=lambda index: order.get(
                    handles[index].get_gid() if isinstance(handles[index], Artist) else None, len(order),
                ),
            )
            handles = [handles[index] for index in indices]
            labels = [labels[index] for index in indices]
        if legend_overlays:
            handles = [(handle, legend_overlays[handle]) if handle in legend_overlays else handle for handle in handles]
        legend = ax.legend(
            handles,
            labels,
            handler_map={tuple: HandlerTuple(ndivide=1)},
            frameon=legend_frame,
            prop={"family": preset.get("font.family", "serif"), "size": legend_size},
            loc=config.legend_location,
            bbox_to_anchor=anchor,
            title_fontsize=config.legend_fontsize or preset.get("legend.title_fontsize", legend_size),
            ncol=config.legend_columns,
            title=config.legend_title or None,
        )
        frame = legend.get_frame()
        if "legend_background" in colors:
            frame.set_alpha(None)
            frame.set_facecolor(colors["legend_background"])
            legend._plotlab_custom_background = True
        if "legend_border" in colors:
            frame.set_edgecolor(colors["legend_border"])
        for text in (legend.get_title(), *legend.get_texts()):
            text.set_fontfamily(preset.get("font.family", "serif"))
            if "legend" in colors:
                text.set_color(colors["legend"])
            if "mathtext.fontset" in preset:
                text.set_math_fontfamily(preset["mathtext.fontset"])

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

def parse_pdf_background_color(color_format: str, value: str) -> tuple[float, float, float]:
    """Convert an HTML color, RGB channels, or CMYK percentages to RGB."""
    value = value.strip()
    if color_format == "HTML":
        if not re.fullmatch(r"#?(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})", value):
            raise ValueError("Enter an HTML hex color such as #DCEBFA.")
        return to_rgb("#" + value.removeprefix("#"))

    if color_format not in {"RGB", "CMYK"}:
        raise ValueError("Choose HTML, RGB or CMYK.")
    count, maximum = (3, 255) if color_format == "RGB" else (4, 100)
    fields = value.split(",") if "," in value else value.split()
    error = f"Enter {count} {color_format} values between 0 and {maximum}, separated by commas or spaces."
    try:
        channels = [float(field) for field in fields]
    except ValueError as exc:
        raise ValueError(error) from exc
    if len(channels) != count or not all(0 <= channel <= maximum for channel in channels):
        raise ValueError(error)

    if color_format == "RGB":
        red, green, blue = channels
        return red / 255, green / 255, blue / 255

    # Unprofiled CMYK values describe a subtractive mix. Matplotlib renders
    # that mix as RGB before any export-wide conversion to CMYK.
    cyan, magenta, yellow, black = (channel / 100 for channel in channels)
    return (1 - cyan) * (1 - black), (1 - magenta) * (1 - black), (1 - yellow) * (1 - black)


def find_ghostscript() -> str | None:
    for command in ("gs", "gswin64c", "gswin32c"):
        executable = shutil.which(command)
        if executable:
            return executable
    return None


def _save_cmyk_pdf(figure: Figure, filename: Path, **kwargs):
    executable = find_ghostscript()
    if executable is None:
        raise RuntimeError("CMYK PDF export requires Ghostscript on PATH.")

    # Keep both PDFs beside the destination so replacing it is atomic.
    with TemporaryDirectory(prefix=".plotlab-pdf-", dir=filename.parent) as directory:
        workdir = Path(directory)
        figure.savefig(workdir / "source.pdf", **kwargs)
        command = [
            str(Path(executable).resolve()),
            "-dSAFER", "-dBATCH", "-dNOPAUSE", "-dQUIET",
            "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.7",
            "-dAutoRotatePages=/None", "-sColorConversionStrategy=CMYK",
            "-sOutputFile=converted.pdf", "-f", "source.pdf",
        ]
        try:
            result = subprocess.run(command, cwd=workdir, capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Ghostscript timed out while converting the PDF to CMYK.") from exc
        converted = workdir / "converted.pdf"
        if result.returncode != 0 or not converted.is_file() or not converted.stat().st_size:
            details = (result.stderr.strip() or result.stdout.strip())[-1000:]
            raise RuntimeError(f"Ghostscript could not convert the PDF to CMYK. {details}".strip())
        converted.replace(filename)


def export_figure(
    figure: Figure,
    filename,
    dpi: int = 300,
    *,
    crop: bool = True,
    pdf_color: Literal["rgb", "cmyk"] = "rgb",
    pdf_background: str | tuple[float, float, float] | None = None,
):
    """
    Export a Matplotlib Figure. Set crop=False to preserve the canvas size.
    PDF background can be "transparent" or an RGB color. By default, use
    the figure's existing background.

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
    kwargs = {"bbox_inches": "tight" if crop else figure.bbox_inches}
    background = None
    if suffix == ".png":
        kwargs["dpi"] = int(
            dpi
        )
    elif suffix == ".pdf":
        if pdf_color not in {"rgb", "cmyk"}:
            raise ValueError("PDF color must be RGB or CMYK.")
        if pdf_background is not None:
            background = "none" if pdf_background == "transparent" else to_rgb(pdf_background)
            # Paint the figure with the chosen color and let it show through
            # all axes, including subplots and insets.
            kwargs.update(facecolor=background, transparent=True)

    with plt.rc_context({"pdf.fonttype": 42}), ExitStack() as restore:
        if background is not None:
            legend_background = "white" if background == "none" else background
            for legend in figure.findobj(Legend):
                if getattr(legend, "_plotlab_custom_background", False):
                    continue
                frame = legend.get_frame()
                restore.callback(frame.set_alpha, frame.get_alpha())
                restore.callback(frame.set_facecolor, frame.get_facecolor())
                frame.set_alpha(None)
                frame.set_facecolor(legend_background)
        if suffix == ".pdf" and pdf_color == "cmyk":
            _save_cmyk_pdf(figure, filename, **kwargs)
        else:
            figure.savefig(filename, **kwargs)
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
