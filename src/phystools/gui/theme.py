"""Shared visual tokens and ttk styles for the scientific desktop tools."""
from tkinter import font as tkfont, ttk

# Keep interface colors independent of Matplotlib's publication style presets.
PALETTE = {
    "background": "#eef1f1", "sidebar": "#eef1f1",
    "surface": "#ffffff", "surface_alt": "#f5f7f7",
    "surface_hover": "#e7efef", "header": "#142f38",
    "header_edge": "#244650", "text": "#20343c", "muted": "#536970",
    "border": "#c4d0d3", "control_border": "#7e9299", "border_focus": "#087e8b",
    "accent": "#086878", "accent_hover": "#075563", "accent_pressed": "#064450",
    "accent_soft": "#dceff0", "teal": "#086878", "teal_hover": "#075563",
    "coral": "#b34e36", "coral_soft": "#fff0eb",
    "success": "#21633c", "success_soft": "#e5f3e9",
    "warning": "#865009", "warning_soft": "#fff3da",
    "danger": "#a92f28", "danger_soft": "#fcebe9",
    "disabled": "#e4e9ea", "disabled_text": "#62747a",
    "plot_bg": "#fbfcfc", "plot_grid": "#dce4e6",
    "results_bg": "#f5f8f8", "results_fg": "#20343c",
}
FONT = "Inter"
FONT_FALLBACKS = ("Inter", "Noto Sans", "DejaVu Sans")
MONO_FONT = "JetBrains Mono"
MONO_FONT_FALLBACKS = ("JetBrains Mono", "Iosevka", "DejaVu Sans Mono")


def _available_font(root, candidates):
    available = set(root.tk.call("font", "families"))
    return next((family for family in candidates if family in available), candidates[-1])


def available_mono_font(root):
    return _available_font(root, MONO_FONT_FALLBACKS)


def configure_theme(root):
    """Configure one design system; preserve the display's native DPI scaling."""
    global FONT, MONO_FONT
    FONT = _available_font(root, FONT_FALLBACKS)
    MONO_FONT = available_mono_font(root)
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        tkfont.nametofont(name, root=root).configure(family=FONT, size=10)
    tkfont.nametofont("TkFixedFont", root=root).configure(family=MONO_FONT, size=10)
    root.option_add("*Listbox.font", (FONT, 10))
    root.option_add("*Listbox.background", PALETTE["surface"])
    root.option_add("*Listbox.foreground", PALETTE["text"])
    root.option_add("*Listbox.selectBackground", PALETTE["accent"])
    root.option_add("*Listbox.selectForeground", "#ffffff")
    root.configure(background=PALETTE["background"])
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=(FONT, 10), foreground=PALETTE["text"],
                    background=PALETTE["background"])
    for name, color in {
        "TFrame": "surface", "App.TFrame": "background", "Sidebar.TFrame": "sidebar",
        "Surface.TFrame": "surface", "Card.TFrame": "surface",
        "Header.TFrame": "header", "HeaderAccent.TFrame": "teal",
        "CanvasHeader.TFrame": "surface",
    }.items():
        style.configure(name, background=PALETTE[color])
    labels = {
        "TLabel": ("surface", "text", 10, "normal"),
        "Sidebar.TLabel": ("sidebar", "text", 10, "normal"),
        "Muted.TLabel": ("surface", "muted", 9, "normal"),
        "Section.TLabel": ("sidebar", "accent", 9, "bold"),
        "PlotTitle.TLabel": ("surface", "text", 12, "bold"),
        "EmptyTitle.TLabel": ("surface", "text", 20, "bold"),
        "HeaderTitle.TLabel": ("header", None, 20, "bold"),
        "HeaderSubtitle.TLabel": ("header", None, 10, "normal"),
        "HeaderVersion.TLabel": ("header", None, 9, "normal"),
        "HeaderPill.TLabel": ("header_edge", None, 9, "bold"),
        "Status.TLabel": ("surface", "muted", 9, "normal"),
        "Status.Success.TLabel": ("surface", "success", 9, "bold"),
        "Status.Warning.TLabel": ("surface", "warning", 9, "bold"),
        "Status.Error.TLabel": ("surface", "danger", 9, "bold"),
    }
    for name, (bg, fg, size, weight) in labels.items():
        style.configure(name, background=PALETTE[bg],
                        foreground=PALETTE[fg] if fg else "#ffffff",
                        font=(FONT, size, weight))
    style.configure("HeaderSubtitle.TLabel", foreground="#c4d8dd")
    style.configure("Card.TLabelframe", background=PALETTE["surface"],
                    bordercolor=PALETTE["border"], borderwidth=1, relief="solid", padding=12)
    style.configure("Card.TLabelframe.Label", background=PALETTE["surface"],
                    foreground=PALETTE["text"], font=(FONT, 10, "bold"), padding=(4, 2))

    # A filled button always means the primary action. Secondary actions are neutral.
    style.configure("TButton", background=PALETTE["surface"], foreground=PALETTE["text"],
                    bordercolor=PALETTE["border"], lightcolor=PALETTE["surface"],
                    darkcolor=PALETTE["surface"], borderwidth=1, relief="flat",
                    focusthickness=2, focuscolor=PALETTE["accent"],
                    padding=(10, 7), font=(FONT, 10))
    style.map("TButton",
              background=[("disabled", PALETTE["disabled"]), ("pressed", PALETTE["accent_soft"]),
                          ("active", PALETTE["surface_hover"])],
              foreground=[("disabled", PALETTE["disabled_text"])],
              bordercolor=[("focus", PALETTE["accent"]), ("active", PALETTE["accent"])])
    for name in ("Primary.TButton", "Accent.TButton"):
        style.configure(name, background=PALETTE["accent"], foreground="#ffffff",
                        bordercolor=PALETTE["accent"], focuscolor="#ffffff", font=(FONT, 10, "bold"))
        style.map(name,
                  background=[("disabled", PALETTE["disabled"]), ("pressed", PALETTE["accent_pressed"]),
                              ("active", PALETTE["accent_hover"])],
                  foreground=[("disabled", PALETTE["disabled_text"]), ("!disabled", "#ffffff")],
                  bordercolor=[("disabled", PALETTE["border"]), ("!disabled", PALETTE["accent"])])
    style.configure("Secondary.TButton", background=PALETTE["surface_alt"])
    style.configure("Quiet.TButton", background=PALETTE["sidebar"])
    style.configure("Danger.TButton", foreground=PALETTE["danger"])
    style.map("Danger.TButton", foreground=[("disabled", PALETTE["disabled_text"]),
                                           ("!disabled", PALETTE["danger"])])
    style.configure("Header.TButton", background=PALETTE["header_edge"], foreground="#ffffff",
                    bordercolor="#52717b", focuscolor="#ffffff")
    style.map("Header.TButton", background=[("pressed", PALETTE["accent_pressed"]),
                                            ("active", PALETTE["accent"])],
              foreground=[("!disabled", "#ffffff")])

    for name in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(name, fieldbackground=PALETTE["surface"], foreground=PALETTE["text"],
                        background=PALETTE["surface_alt"], bordercolor=PALETTE["control_border"],
                        insertcolor=PALETTE["text"], arrowcolor=PALETTE["text"], padding=(7, 6))
        style.map(name,
                  bordercolor=[("invalid", PALETTE["danger"]), ("focus", PALETTE["accent"])],
                  fieldbackground=[("disabled", PALETTE["disabled"]),
                                   ("invalid", PALETTE["danger_soft"]), ("readonly", PALETTE["surface"])],
                  foreground=[("disabled", PALETTE["disabled_text"]), ("readonly", PALETTE["text"])],
                  selectbackground=[("!disabled", PALETTE["accent"])],
                  selectforeground=[("!disabled", "#ffffff")])
    for name in ("TCheckbutton", "TRadiobutton"):
        style.configure(name, background=PALETTE["surface"], foreground=PALETTE["text"],
                        focuscolor=PALETTE["accent"], padding=(0, 3))
        style.map(name, background=[("active", PALETTE["surface"])],
                  foreground=[("disabled", PALETTE["disabled_text"])],
                  indicatorbackground=[("disabled", PALETTE["disabled"]),
                                       ("selected", PALETTE["accent"]), ("!selected", "#ffffff")])
    for orient in ("Vertical", "Horizontal"):
        style.configure(f"{orient}.TScrollbar", background=PALETTE["border"],
                        troughcolor=PALETTE["background"], borderwidth=0, arrowsize=13)
    style.configure("TPanedwindow", background=PALETTE["background"])
    style.configure("Sash", sashthickness=8, gripcount=0)
    style.configure("TNotebook", background=PALETTE["sidebar"], borderwidth=0, tabmargins=(8, 0, 8, 8))
    style.configure("TNotebook.Tab", background=PALETTE["sidebar"], foreground=PALETTE["muted"],
                    padding=(12, 9), font=(FONT, 10, "bold"), borderwidth=0,
                    focuscolor=PALETTE["accent"])
    style.map("TNotebook.Tab",
              padding=[("selected", (12, 9)), ("!selected", (12, 9))],
              expand=[("selected", (0, 0, 0, 0)), ("!selected", (0, 0, 0, 0))],
              background=[("selected", PALETTE["accent"]), ("active", PALETTE["surface_hover"])],
              foreground=[("selected", "#ffffff"), ("active", PALETTE["text"])])
    style.configure("Treeview", rowheight=30, background=PALETTE["surface"],
                    fieldbackground=PALETTE["surface"], foreground=PALETTE["text"],
                    bordercolor=PALETTE["border"], borderwidth=1)
    style.configure("Treeview.Heading", background=PALETTE["surface_alt"],
                    foreground=PALETTE["muted"], font=(FONT, 9, "bold"), padding=(5, 7), relief="flat")
    style.map("Treeview", background=[("selected", PALETTE["accent"])],
              foreground=[("selected", "#ffffff")])
    style.configure("TProgressbar", background=PALETTE["accent"], troughcolor=PALETTE["accent_soft"])
    return style
