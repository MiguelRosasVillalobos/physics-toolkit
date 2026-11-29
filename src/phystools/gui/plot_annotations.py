"""Editable text annotations shared by the canvas and export preview."""
import math
import tkinter as tk
from tkinter import colorchooser, messagebox, ttk

from matplotlib.colors import is_color_like, to_hex

from phystools.gui.widgets import ScrollableFrame, fit_dialog_to_parent


def text_position(item):
    if item["type"] == "text":
        return item["xy"]
    if item["type"] == "arrow":
        return item["xytext"]
    if "label_xy" in item:
        return item["label_xy"]
    if item["type"] == "region":
        return ((item["x0"] + item["x1"]) / 2, item["y1"])
    return ((item["x0"] + item["x1"]) / 2, item["y"])


def set_text_position(item, position):
    key = {"text": "xy", "arrow": "xytext"}.get(item["type"], "label_xy")
    item[key] = list(position)


def draw_annotation_text(ax, item, *, interactive=False, arrow_color="#00a89d"):
    options = dict(item.get("text_style", {}))
    if item["type"] in {"region", "brace"}:
        options = {"ha": "center", "va": "bottom", **options}
    if interactive:
        options["picker"] = 6
    x, y = text_position(item)
    if item["type"] == "arrow":
        return ax.annotate(
            item["text"], xy=item["xy"], xytext=(x, y),
            arrowprops={"arrowstyle": "->", "color": arrow_color}, **options,
        )
    return ax.text(x, y, item["text"], **options)


class TextAnnotationDialog(tk.Toplevel):
    def __init__(self, parent, item, artist):
        super().__init__(parent)
        self.withdraw()
        self.title("Edit plot text")
        self.transient(parent)
        self.result = None
        self.item = item
        style = item.get("text_style", {})
        box = style.get("bbox", {})
        x, y = text_position(item)
        self.fields = {
            "x": tk.StringVar(self, f"{x:.12g}"),
            "y": tk.StringVar(self, f"{y:.12g}"),
            "fontsize": tk.StringVar(self, f"{artist.get_fontsize():g}"),
            "color": tk.StringVar(self, style.get("color", artist.get_color())),
            "rotation": tk.StringVar(self, f"{artist.get_rotation():g}"),
            "ha": tk.StringVar(self, artist.get_ha()),
            "va": tk.StringVar(self, artist.get_va()),
            "facecolor": tk.StringVar(self, box.get("facecolor", "#ffffff")),
            "edgecolor": tk.StringVar(self, box.get("edgecolor", "#203040")),
            "linewidth": tk.StringVar(self, str(box.get("linewidth", 1))),
            "alpha": tk.StringVar(self, str(box.get("alpha", 1))),
            "padding": tk.StringVar(self, box.get("boxstyle", "square,pad=0.3").split("pad=")[-1]),
        }
        self.bold = tk.BooleanVar(self, artist.get_fontweight() in ("bold", "heavy", 700))
        self.italic = tk.BooleanVar(self, artist.get_fontstyle() in ("italic", "oblique"))
        self.background = tk.BooleanVar(self, bool(box) and box.get("facecolor", "none") != "none")
        self.border = tk.BooleanVar(self, bool(box) and box.get("edgecolor", "none") != "none")
        self.rounded = tk.BooleanVar(self, box.get("boxstyle", "").startswith("round"))
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        scroller = ScrollableFrame(self)
        scroller.grid(row=0, column=0, sticky="nsew")
        body = scroller.inner
        body.columnconfigure(1, weight=1)
        ttk.Label(body, text="Text").grid(row=0, column=0, sticky="nw", padx=12, pady=8)
        self.text = tk.Text(body, width=30, height=3, wrap="word", undo=True)
        self.text.insert("1.0", item["text"])
        self.text.grid(row=0, column=1, columnspan=2, sticky="ew", padx=(0, 12), pady=8)
        for row, (key, label) in enumerate((
            ("x", "X position (data)"), ("y", "Y position (data)"),
            ("fontsize", "Font size (pt)"), ("color", "Text color"),
            ("rotation", "Rotation (degrees)"), ("ha", "Horizontal alignment"),
            ("va", "Vertical alignment"),
        ), start=1):
            self._field(body, row, key, label)
        emphasis = ttk.Frame(body)
        emphasis.grid(row=8, column=1, columnspan=2, sticky="w", pady=6)
        ttk.Checkbutton(emphasis, text="Bold", variable=self.bold).pack(side="left")
        ttk.Checkbutton(emphasis, text="Italic", variable=self.italic).pack(side="left", padx=12)
        ttk.Checkbutton(body, text="Background box", variable=self.background).grid(
            row=9, column=0, columnspan=3, sticky="w", padx=12, pady=6,
        )
        self._field(body, 10, "facecolor", "Background color")
        self._field(body, 11, "alpha", "Box opacity (0–1)")
        ttk.Checkbutton(body, text="Draw border", variable=self.border).grid(
            row=12, column=0, columnspan=3, sticky="w", padx=12, pady=6,
        )
        self._field(body, 13, "edgecolor", "Border color")
        self._field(body, 14, "linewidth", "Border width (pt)")
        self._field(body, 15, "padding", "Box padding")
        ttk.Checkbutton(body, text="Rounded box", variable=self.rounded).grid(
            row=16, column=0, columnspan=3, sticky="w", padx=12, pady=6,
        )
        footer = ttk.Frame(self, padding=12)
        footer.grid(row=1, column=0, sticky="ew")
        ttk.Button(footer, text="Cancel", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(footer, text="Apply", style="Primary.TButton", command=self._accept).pack(side="right")
        self.bind("<Escape>", lambda _event: self.destroy())
        self.bind("<Control-Return>", lambda _event: self._accept())
        fit_dialog_to_parent(self, parent, width=570, height=640)
        self.grab_set()
        self.text.focus_set()

    def _field(self, body, row, key, label):
        ttk.Label(body, text=label).grid(row=row, column=0, sticky="w", padx=12, pady=4)
        choices = {
            "ha": ("left", "center", "right"),
            "va": ("top", "center", "bottom", "baseline", "center_baseline"),
        }
        if key in choices:
            widget = ttk.Combobox(body, textvariable=self.fields[key], values=choices[key], state="readonly")
        else:
            widget = ttk.Entry(body, textvariable=self.fields[key])
        widget.grid(row=row, column=1, columnspan=1 if "color" in key else 2, sticky="ew", padx=(0, 12), pady=4)
        if "color" in key:
            ttk.Button(body, text="Pick…", command=lambda: self._pick(key)).grid(row=row, column=2, padx=(0, 12))

    def _pick(self, key):
        value = self.fields[key].get()
        initial = to_hex(value) if is_color_like(value) else None
        _, color = colorchooser.askcolor(color=initial, parent=self)
        if color:
            self.fields[key].set(color)

    def _number(self, key):
        value = float(self.fields[key].get())
        if not math.isfinite(value):
            raise ValueError(f"{key} must be finite.")
        return value

    def _color(self, key):
        value = self.fields[key].get().strip()
        if not is_color_like(value):
            raise ValueError(f"Enter a valid {key}, such as #203040.")
        return value

    def _accept(self):
        try:
            text = self.text.get("1.0", "end-1c")
            if not text.strip():
                raise ValueError("Enter the annotation text.")
            position = self._number("x"), self._number("y")
            size = self._number("fontsize")
            if size <= 0:
                raise ValueError("Font size must be positive.")
            style = {
                "fontsize": size, "color": self._color("color"),
                "rotation": self._number("rotation"),
                "ha": self.fields["ha"].get(), "va": self.fields["va"].get(),
                "fontweight": "bold" if self.bold.get() else "normal",
                "fontstyle": "italic" if self.italic.get() else "normal",
            }
            if self.background.get() or self.border.get():
                opacity, width, padding = self._number("alpha"), self._number("linewidth"), self._number("padding")
                if not 0 <= opacity <= 1 or width < 0 or padding < 0:
                    raise ValueError("Box opacity must be between 0 and 1. Width and padding must be nonnegative.")
                shape = "round" if self.rounded.get() else "square"
                style["bbox"] = {
                    "facecolor": self._color("facecolor") if self.background.get() else "none",
                    "edgecolor": self._color("edgecolor") if self.border.get() else "none",
                    "linewidth": width, "alpha": opacity, "boxstyle": f"{shape},pad={padding:g}",
                }
            self.result = {**self.item, "text": text, "text_style": style}
            set_text_position(self.result, position)
        except ValueError as exc:
            messagebox.showerror("Invalid annotation", str(exc), parent=self)
            return
        self.destroy()
