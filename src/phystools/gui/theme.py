"""
Visual theme for phystools desktop applications.

The objective is to keep a consistent visual identity across
FitLab and future tools such as FESR solvers, OPE inspectors,
parameter scanners, etc.
"""
from tkinter import ttk

# ============================================================
# Color palette
# ============================================================

PALETTE = {
    # Main surfaces
    "background": "#edf2f7",
    "sidebar": "#e2eaf2",
    "surface": "#ffffff",
    "surface_alt": "#f4f7fa",
    "surface_hover": "#e8f0f7",

    # Header
    "header": "#10263d",
    "header_edge": "#1e3c58",

    # Text
    "text": "#17263a",
    "muted": "#617187",

    # Borders
    "border": "#d5deea",
    "border_focus": "#3b82c4",

    # Primary accent
    "accent": "#1769aa",
    "accent_hover": "#12588f",
    "accent_pressed": "#0e4775",
    "accent_soft": "#d9ecf8",
    "teal": "#00a89d",
    "teal_hover": "#00877f",
    "coral": "#ee795d",
    "coral_soft": "#fff0eb",

    # Status colors
    "success": "#15803d",
    "success_soft": "#dcfce7",
    "warning": "#b45309",
    "warning_soft": "#fef3c7",
    "danger": "#b42318",
    "danger_soft": "#fee4e2",

    # Plot
    "plot_bg": "#fbfcfe",
    "plot_grid": "#dbe1e8",

    # Results console
    "results_bg": "#111827",
    "results_fg": "#e5e7eb",
}

# ============================================================
# Fonts
# ============================================================

FONT = "Inter"
FONT_FALLBACKS = ("Inter", "Noto Sans", "DejaVu Sans")
MONO_FONT = "JetBrains Mono"
MONO_FONT_FALLBACKS = ("JetBrains Mono", "Iosevka", "DejaVu Sans Mono")


def _available_font(root, candidates):
    try:
        available = set(root.tk.call("font", "families"))
    except Exception:
        return candidates[-1]
    return next((family for family in candidates if family in available), candidates[-1])


def available_mono_font(root):
    return _available_font(root, MONO_FONT_FALLBACKS)

# ============================================================
# Theme configuration
# ============================================================

def configure_theme(root):
    """
    Configure the global ttk theme used by phystools.

    Parameters
    ----------
    root
        Tk root window.

    Returns
    -------
    ttk.Style
        Configured ttk style object.
    """
    style = ttk.Style(root)

    global FONT, MONO_FONT
    FONT = _available_font(root, FONT_FALLBACKS)
    MONO_FONT = _available_font(root, MONO_FONT_FALLBACKS)

    # "clam" is substantially easier to customize than the
    # native Tk themes on Linux.
    try:
        style.theme_use("clam")

    except Exception:
        pass

    root.configure(
        background=PALETTE["background"]
    )

    # ========================================================
    # Global
    # ========================================================

    style.configure(
        ".",
        font=(FONT, 10),
        foreground=PALETTE["text"],
    )

    # ========================================================
    # Frames
    # ========================================================

    style.configure(
        "App.TFrame",
        background=PALETTE["background"],
    )
    style.configure(
        "Sidebar.TFrame",
        background=PALETTE["sidebar"],
    )
    style.configure(
        "Surface.TFrame",
        background=PALETTE["surface"],
    )

    # ========================================================
    # Header
    # ========================================================

    style.configure(
        "Header.TFrame",
        background=PALETTE["header"],
    )
    style.configure(
        "HeaderAccent.TFrame",
        background=PALETTE["teal"],
    )
    style.configure(
        "HeaderPill.TLabel",
        background=PALETTE["header_edge"],
        foreground="#d8f5ef",
        padding=(10, 5),
        font=(FONT, 9, "bold"),
    )
    style.configure(
        "Section.TLabel",
        background=PALETTE["sidebar"],
        foreground=PALETTE["muted"],
        font=(FONT, 8, "bold"),
    )
    style.configure(
        "CanvasHeader.TFrame",
        background=PALETTE["surface"],
    )
    style.configure(
        "HeaderTitle.TLabel",
        background=PALETTE["header"],
        foreground="#ffffff",
        font=(
            FONT,
            21,
            "bold",
        ),
    )
    style.configure(
        "HeaderSubtitle.TLabel",
        background=PALETTE["header"],
        foreground="#c2cedb",
        font=(
            FONT,
            9,
        ),
    )
    style.configure(
        "HeaderVersion.TLabel",
        background=PALETTE["header"],
        foreground="#94a3b8",
        font=(
            FONT,
            9,
        ),
    )

    # ========================================================
    # Cards
    # ========================================================

    style.configure(
        "Card.TLabelframe",
        background=PALETTE["surface"],
        bordercolor=PALETTE["border"],
        borderwidth=1,
        relief="flat",
        padding=5,
    )
    style.configure(
        "Card.TLabelframe.Label",
        background=PALETTE["surface"],
        foreground=PALETTE["text"],
        font=(
            FONT,
            10,
            "bold",
        ),
        padding=(3, 0),
    )

    # ========================================================
    # Standard labels
    # ========================================================

    style.configure(
        "TLabel",
        background=PALETTE["surface"],
        foreground=PALETTE["text"],
    )
    style.configure(
        "Sidebar.TLabel",
        background=PALETTE["sidebar"],
        foreground=PALETTE["text"],
    )
    style.configure(
        "Muted.TLabel",
        background=PALETTE["surface"],
        foreground=PALETTE["muted"],
        font=(
            FONT,
            9,
        ),
    )
    style.configure(
        "PlotTitle.TLabel",
        background=PALETTE["surface"],
        foreground=PALETTE["text"],
        font=(
            FONT,
            11,
            "bold",
        ),
    )

    # ========================================================
    # Status
    # ========================================================

    style.configure(
        "Status.TLabel",
        background=PALETTE["surface"],
        foreground=PALETTE["muted"],
        font=(
            FONT,
            9,
        ),
    )
    style.configure(
        "Status.Success.TLabel",
        background=PALETTE["surface"],
        foreground=PALETTE["success"],
        font=(
            FONT,
            9,
            "bold",
        ),
    )
    style.configure(
        "Status.Warning.TLabel",
        background=PALETTE["surface"],
        foreground=PALETTE["warning"],
        font=(
            FONT,
            9,
            "bold",
        ),
    )
    style.configure(
        "Status.Error.TLabel",
        background=PALETTE["surface"],
        foreground=PALETTE["danger"],
        font=(
            FONT,
            9,
            "bold",
        ),
    )

    # ========================================================
    # Primary button
    # ========================================================

    # The clam theme renders ttk buttons as simple, low-contrast rectangles
    # unless each state is explicitly styled. Keep shared controls crisp and
    # use stronger fills for the main actions.
    style.configure(
        "TButton",
        background=PALETTE["surface"],
        foreground=PALETTE["accent"],
        bordercolor=PALETTE["border"],
        borderwidth=1,
        relief="flat",
        focusthickness=2,
        focuscolor=PALETTE["teal"],
        padding=(12, 8),
        font=(FONT, 9, "bold"),
    )
    style.map(
        "TButton",
        background=[("pressed", PALETTE["accent_soft"]), ("active", "#e6f1f8"), ("disabled", PALETTE["surface_alt"])],
        foreground=[("disabled", PALETTE["muted"]), ("!disabled", PALETTE["accent"])],
        bordercolor=[("focus", PALETTE["teal"]), ("active", PALETTE["accent"])],
    )

    style.configure(
        "Primary.TButton",
        background=PALETTE["accent"],
        foreground="#ffffff",
        borderwidth=0,
        focusthickness=2,
        focuscolor=PALETTE["teal"],
        padding=(
            16,
            10,
        ),
        font=(
            FONT,
            10,
            "bold",
        ),
    )
    style.map(
        "Primary.TButton",
        background=[
            (
                "pressed",
                PALETTE["accent_pressed"],
            ),
            (
                "active",
                PALETTE["accent_hover"],
            ),
        ],
        foreground=[
            (
                "disabled",
                "#b8c2cf",
            ),
            (
                "!disabled",
                "#ffffff",
            ),
        ],
        bordercolor=[("focus", PALETTE["teal"]), ("active", PALETTE["accent_hover"])],
    )

    style.configure(
        "Accent.TButton",
        background=PALETTE["teal"],
        foreground="#ffffff",
        borderwidth=0,
        focusthickness=2,
        focuscolor=PALETTE["accent"],
        padding=(14, 9),
        font=(FONT, 10, "bold"),
        relief="flat",
    )
    style.map(
        "Accent.TButton",
        background=[
            ("pressed", PALETTE["teal_hover"]),
            ("active", PALETTE["teal_hover"]),
            ("disabled", "#aebbc8"),
        ],
        foreground=[("disabled", "#f3f6f8"), ("!disabled", "#ffffff")],
    )

    for name, color, hover in (
        ("MathBlue", "#1769aa", "#12588f"),
        ("MathTeal", "#147d72", "#0f655c"),
        ("MathViolet", "#6654a3", "#514184"),
        ("MathSlate", "#38566c", "#294254"),
    ):
        style.configure(
            f"{name}.TButton",
            background=color,
            foreground="#ffffff",
            borderwidth=0,
            relief="flat",
            focusthickness=2,
            focuscolor=PALETTE["teal"],
            padding=(9, 7),
            font=(FONT, 9, "bold"),
        )
        style.map(
            f"{name}.TButton",
            background=[("pressed", PALETTE["accent_pressed"]), ("active", hover), ("disabled", "#aebbc8")],
            foreground=[("disabled", "#f3f6f8"), ("!disabled", "#ffffff")],
        )

    # ========================================================
    # Secondary button
    # ========================================================

    style.configure(
        "Secondary.TButton",
        background=PALETTE["surface_alt"],
        foreground=PALETTE["text"],
        bordercolor=PALETTE["border"],
        borderwidth=1,
        focusthickness=2,
        focuscolor=PALETTE["accent"],
        padding=(
            12,
            8,
        ),
    )
    style.map(
        "Secondary.TButton",
        background=[
            ("pressed", PALETTE["accent_soft"]),
            ("active", "#e6f1f8"),
            ("disabled", PALETTE["surface_alt"]),
        ],
        foreground=[("disabled", PALETTE["muted"]), ("active", PALETTE["accent"])],
        bordercolor=[("focus", PALETTE["teal"]), ("active", PALETTE["accent"])],
    )

    style.configure(
        "Quiet.TButton",
        background=PALETTE["sidebar"],
        foreground=PALETTE["text"],
        borderwidth=0,
        padding=(11, 7),
        font=(FONT, 9, "bold"),
        relief="flat",
    )
    style.map(
        "Quiet.TButton",
        background=[("active", PALETTE["surface"]), ("pressed", PALETTE["accent_soft"])],
        foreground=[("active", PALETTE["accent"])],
    )

    # ========================================================
    # Entries
    # ========================================================

    style.configure(
        "TEntry",
        fieldbackground="#ffffff",
        foreground=PALETTE["text"],
        bordercolor=PALETTE["border"],
        insertcolor=PALETTE["text"],
        padding=(8, 7),
    )

    # ========================================================
    # Combobox
    # ========================================================

    style.configure(
        "TCombobox",
        fieldbackground="#ffffff",
        background="#ffffff",
        foreground=PALETTE["text"],
        bordercolor=PALETTE["border"],
        padding=4,
    )
    style.map(
        "TCombobox",
        fieldbackground=[
            (
                "readonly",
                "#ffffff",
            ),
        ],
        foreground=[
            (
                "readonly",
                PALETTE["text"],
            ),
        ],
    )

    style.configure(
        "TSpinbox",
        fieldbackground="#ffffff",
        foreground=PALETTE["text"],
        bordercolor=PALETTE["border"],
        arrowcolor=PALETTE["muted"],
        padding=(7, 6),
    )

    # ========================================================
    # Checkbuttons
    # ========================================================

    style.configure(
        "TCheckbutton",
        background=PALETTE["surface"],
        foreground=PALETTE["text"],
    )

    style.configure(
        "TRadiobutton",
        background=PALETTE["surface"],
        foreground=PALETTE["text"],
    )
    style.map(
        "TCheckbutton",
        background=[
            (
                "active",
                PALETTE["surface"],
            ),
        ],
    )

    # ========================================================
    # Scrollbar
    # ========================================================

    style.configure(
        "Vertical.TScrollbar",
        background="#cbd5e1",
        troughcolor=PALETTE["sidebar"],
        borderwidth=0,
        arrowsize=12,
    )

    # Notebook tabs in PlotLab: keep the active workspace obvious.
    style.configure(
        "TNotebook",
        background=PALETTE["background"],
        borderwidth=0,
        tabmargins=(5, 7, 5, 0),
    )
    style.configure(
        "TNotebook.Tab",
        background=PALETTE["sidebar"],
        foreground=PALETTE["muted"],
        padding=(15, 9),
        font=(FONT, 9, "bold"),
        borderwidth=0,
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", PALETTE["surface"]), ("active", PALETTE["surface_hover"])],
        foreground=[("selected", PALETTE["accent"]), ("active", PALETTE["text"])],
    )
    return style
