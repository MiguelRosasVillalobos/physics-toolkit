"""
Reusable Matplotlib style presets for PlotLab.
"""
import json
import os
from pathlib import Path
from cycler import cycler
STYLE_PRESETS = {

    # ========================================================
    # Thesis
    # ========================================================

    "thesis": {
        "font.family":
            "serif",

        "mathtext.fontset":
            "cm",

        "font.size":
            25,

        "axes.labelsize":
            30,

        "axes.titlesize":
            30,

        "axes.linewidth":
            1.2,

        "axes.edgecolor":
            "0.35",

        "axes.labelcolor":
            "0.20",

        "xtick.labelsize":
            25,

        "ytick.labelsize":
            25,

        "xtick.color":
            "0.30",

        "ytick.color":
            "0.30",

        "xtick.direction":
            "in",

        "ytick.direction":
            "in",

        "xtick.top":
            True,

        "ytick.right":
            True,

        "xtick.major.size":
            6,

        "ytick.major.size":
            6,

        "xtick.minor.size":
            3,

        "ytick.minor.size":
            3,

        "legend.fontsize":
            25,

        "legend.title_fontsize": 25,

        "legend.frameon":
            False,

        "lines.linewidth":
            2.0,

        "savefig.bbox":
            "tight",
    },

    # ========================================================
    # Paper
    # ========================================================

    "paper": {
        "font.family":
            "serif",

        "mathtext.fontset":
            "cm",

        "font.size":
            11,

        "axes.labelsize":
            13,

        "axes.titlesize":
            12,

        "axes.linewidth":
            1.0,

        "xtick.labelsize":
            10,

        "ytick.labelsize":
            10,

        "xtick.direction":
            "in",

        "ytick.direction":
            "in",

        "xtick.top":
            True,

        "ytick.right":
            True,

        "xtick.major.size":
            5,

        "ytick.major.size":
            5,

        "xtick.minor.size":
            2.5,

        "ytick.minor.size":
            2.5,

        "legend.fontsize":
            9,

        "legend.frameon":
            False,

        "lines.linewidth":
            1.8,

        "savefig.bbox":
            "tight",
    },

    # ========================================================
    # Presentation
    # ========================================================

    "presentation": {
        "font.family":
            "serif",

        "mathtext.fontset":
            "cm",

        "font.size":
            17,

        "axes.labelsize":
            22,

        "axes.titlesize":
            21,

        "axes.linewidth":
            1.4,

        "xtick.labelsize":
            17,

        "ytick.labelsize":
            17,

        "xtick.direction":
            "in",

        "ytick.direction":
            "in",

        "xtick.top":
            True,

        "ytick.right":
            True,

        "xtick.major.size":
            7,

        "ytick.major.size":
            7,

        "xtick.minor.size":
            3.5,

        "ytick.minor.size":
            3.5,

        "legend.fontsize":
            15,

        "legend.frameon":
            False,

        "lines.linewidth":
            2.6,

        "savefig.bbox":
            "tight",
    },
}
DEFAULT_STYLE = "thesis"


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
