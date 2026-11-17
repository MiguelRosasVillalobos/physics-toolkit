"""
Reusable Matplotlib style presets for PlotLab.
"""
import json
import os
from pathlib import Path
from cycler import cycler

# Qualitative palettes for distinct series (rather than continuous maps).
# Okabe-Ito and Paul Tol palettes were designed for clear categorical
# distinctions, including common forms of colour-vision deficiency.
LINE_COLOR_PRESETS = {
    # Yellow and pale gray are omitted from the line-first variants because
    # they lose contrast on a white figure background.
    "Okabe–Ito (lines)": ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000"),
    "Paul Tol — Bright": ("#4477AA", "#EE6677", "#228833", "#66CCEE", "#AA3377"),
    "Paul Tol — Muted": ("#332288", "#44AA99", "#117733", "#999933", "#CC6677", "#882255", "#AA4499"),
    "Neon — lightsaber": ("#00A8FF", "#FF1744", "#00C853", "#7C4DFF", "#FF6D00", "#00BFA5", "#D500F9"),
}

# Recommended physical canvas sizes in inches. The figure width should match
# the space the graphic will occupy in the document or slide.
PRESET_FORMATS = {
    "thesis": ((6.0, 4.0), "Thesis page: readable labels and minor ticks for close reading."),
    "paper": ((3.35, 2.55), "Journal column: compact labels and fine strokes at about 85 mm wide."),
    "presentation": ((11.0, 6.2), "Projected slide: large lettering, strong strokes and fewer tick marks."),
}

STYLE_PRESETS = {
    "thesis": {
        "font.family": "serif",
        "mathtext.fontset": "cm",
        "font.size": 10,
        "axes.labelsize": 12,
        "axes.titlesize": 14,
        "axes.linewidth": 0.9,
        "axes.spines.top": True,
        "axes.spines.right": True,
        "xtick.labelsize": 10,
        "ytick.labelsize": 10,
        "xtick.direction": "in",
        "ytick.direction": "in",
        "xtick.top": True,
        "ytick.right": True,
        "xtick.major.size": 4,
        "ytick.major.size": 4,
        "xtick.minor.size": 2,
        "ytick.minor.size": 2,
        "xtick.minor.visible": True,
        "ytick.minor.visible": True,
        "legend.fontsize": 10,
        "legend.frameon": True,
        "lines.linewidth": 1.5,
    },
    "paper": {
        "font.family": "sans-serif",
        "mathtext.fontset": "dejavusans",
        "font.size": 8,
        "axes.labelsize": 9,
        "axes.titlesize": 9,
        "axes.linewidth": 0.7,
        "axes.spines.top": True,
        "axes.spines.right": True,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "xtick.direction": "out",
        "ytick.direction": "out",
        "xtick.top": False,
        "ytick.right": False,
        "xtick.major.size": 3,
        "ytick.major.size": 3,
        "xtick.minor.size": 1.5,
        "ytick.minor.size": 1.5,
        "xtick.minor.visible": False,
        "ytick.minor.visible": False,
        "legend.fontsize": 8,
        "legend.frameon": False,
        "lines.linewidth": 1.0,
    },
    "presentation": {
        "font.family": "sans-serif",
        "mathtext.fontset": "dejavusans",
        "font.size": 25,
        "axes.labelsize": 30,
        "axes.titlesize": 32,
        "axes.linewidth": 1.3,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "xtick.labelsize": 25,
        "ytick.labelsize": 25,
        "xtick.direction": "out",
        "ytick.direction": "out",
        "xtick.top": False,
        "ytick.right": False,
        "xtick.major.size": 6,
        "ytick.major.size": 6,
        "xtick.minor.size": 3,
        "ytick.minor.size": 3,
        "xtick.minor.visible": False,
        "ytick.minor.visible": False,
        "legend.fontsize": 25,
        "legend.frameon": True,
        "lines.linewidth": 2.8,
    },
}
DEFAULT_STYLE = "presentation"


def _custom_style_path():
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "phystools" / "plotlab_styles.json"


def load_custom_styles():
    path = _custom_style_path()
    if not path.exists():
        return
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        for name, values in payload.items():
            if isinstance(name, str) and isinstance(values, dict):
                STYLE_PRESETS[name] = values
    except (OSError, ValueError):
        return


def save_custom_style(name, values):
    name = str(name).strip().lower()
    if not name:
        raise ValueError("Style name cannot be empty.")
    if name.lower() in {"thesis", "paper", "presentation"}:
        raise ValueError("Built-in styles cannot be overwritten.")
    path = _custom_style_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = {}
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            existing = {}
    existing[name] = dict(values)
    path.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
    STYLE_PRESETS[name] = dict(values)


load_custom_styles()

def get_style(
    name=DEFAULT_STYLE,
):
    """
    Return a copy of one style preset.
    """
    name = str(
        name
    ).strip().lower()
    if (
        name
        not in STYLE_PRESETS
    ):
        available = ", ".join(
            STYLE_PRESETS.keys()
        )
        raise KeyError(
            f"Unknown plot style '{name}'. "
            f"Available styles: {available}"
        )

    values = dict(STYLE_PRESETS[name])
    custom_colors = values.pop("phystools.colors", None)
    if custom_colors:
        values["axes.prop_cycle"] = cycler(color=custom_colors)
    return values

def style_names():
    """
    Return available style preset names.
    """
    return tuple(
        STYLE_PRESETS.keys()
    )
