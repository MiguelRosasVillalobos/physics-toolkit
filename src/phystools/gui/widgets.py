"""Small reusable workspace components, built entirely with Tk/ttk."""
import tkinter as tk
from tkinter import ttk
from phystools.gui.theme import PALETTE


def fit_dialog_to_parent(dialog, parent, width=640, height=600):
    """Size a dialog within the visible parent, leaving room for decorations."""
    parent.update_idletasks()
    screen_width, screen_height = parent.winfo_screenwidth(), parent.winfo_screenheight()
    parent_width, parent_height = parent.winfo_width(), parent.winfo_height()
    if parent_width < 200 or parent_height < 200:
        parent_width, parent_height = screen_width, screen_height
    width = max(240, min(width, int(parent_width * .85), screen_width - 64))
    height = max(240, min(height, int(parent_height * .85), screen_height - 96))
    x = max(16, min(screen_width - width - 16, parent.winfo_rootx() + (parent_width - width) // 2))
    y = max(32, min(screen_height - height - 64, parent.winfo_rooty() + (parent_height - height) // 2))
    dialog.minsize(min(420, width), min(340, height))
    dialog.geometry(f"{width}x{height}+{x}+{y}")
    dialog.deiconify()


def build_header(root, title, subtitle, actions=()):
    header = ttk.Frame(root, style="Header.TFrame", padding=(20, 12))
    header.grid(row=0, column=0, sticky="ew")
    header.columnconfigure(0, weight=1)
    ttk.Label(header, text=title, style="HeaderTitle.TLabel").grid(row=0, column=0, sticky="w")
    ttk.Label(header, text=subtitle, style="HeaderSubtitle.TLabel").grid(row=1, column=0, sticky="w")
    buttons = ttk.Frame(header, style="Header.TFrame")
    buttons.grid(row=0, column=1, rowspan=2, sticky="e", padx=(16, 0))
    for text, command in actions:
        ttk.Button(buttons, text=text, command=command, style="Header.TButton").pack(side="left", padx=(6, 0))
    def adapt(event):
        # Stack actions under the brand when large fonts or a narrow window need room.
        narrow = event.width < buttons.winfo_reqwidth() + 560
        buttons.grid_configure(row=2 if narrow else 0, column=0 if narrow else 1,
                               rowspan=1 if narrow else 2, sticky="w" if narrow else "e",
                               padx=(0, 0) if narrow else (16, 0), pady=(8, 0) if narrow else (0, 0))
    header.bind("<Configure>", adapt)
    return header


def build_workspace(root, sidebar_width=440):
    """Resizable inspector and canvas. Keep both usable when the window shrinks."""
    root.columnconfigure(0, weight=1)
    root.rowconfigure(1, weight=1)
    panes = ttk.Panedwindow(root, orient="horizontal")
    panes.grid(row=1, column=0, sticky="nsew", padx=12, pady=12)
    side = ttk.Frame(panes, style="Sidebar.TFrame", width=sidebar_width)
    content = ttk.Frame(panes, style="App.TFrame")
    panes.add(side, weight=0)
    panes.add(content, weight=1)

    def constrain(_event=None):
        width = panes.winfo_width()
        if width > 1:
            current = panes.sashpos(0)
            panes.sashpos(0, max(400, min(current, max(400, width - 360))))

    root.after_idle(lambda: panes.sashpos(0, sidebar_width))
    panes.bind("<Configure>", constrain, add="+")
    panes.bind("<ButtonRelease-1>", constrain, add="+")
    return panes, side, content


class ScrollableFrame(ttk.Frame):
    """Inspector with local wheel handling; scrolling never steals plot or text input."""
    def __init__(self, parent, width=420):
        super().__init__(parent, style="Sidebar.TFrame")
        self.canvas = tk.Canvas(self, width=width, borderwidth=0, highlightthickness=0,
                                background=PALETTE["sidebar"], takefocus=True)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas, style="Sidebar.TFrame")
        self.inner.columnconfigure(0, weight=1)
        self.window_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.window_id, width=e.width))
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.winfo_toplevel().bind(sequence, self._wheel, add="+")
        self.winfo_toplevel().bind("<FocusIn>", self._reveal_focus, add="+")
        self.canvas.bind("<Next>", lambda _e: self.canvas.yview_scroll(1, "pages"))
        self.canvas.bind("<Prior>", lambda _e: self.canvas.yview_scroll(-1, "pages"))

    def _reveal_focus(self, event):
        widget = event.widget
        ancestor = widget
        while ancestor is not None and ancestor is not self.inner:
            ancestor = getattr(ancestor, "master", None)
        if ancestor is None or not self.winfo_ismapped():
            return
        top = widget.winfo_rooty() - self.inner.winfo_rooty()
        bottom = top + widget.winfo_height()
        visible_top = self.canvas.canvasy(0)
        height = self.canvas.winfo_height()
        total = max(1, self.inner.winfo_height())
        if top < visible_top:
            self.canvas.yview_moveto(max(0, top - 8) / total)
        elif bottom > visible_top + height:
            self.canvas.yview_moveto((bottom - height + 8) / total)

    def _wheel(self, event):
        widget = event.widget
        if isinstance(widget, (tk.Text, ttk.Treeview, ttk.Combobox)):
            return
        while widget is not None and widget is not self:
            widget = getattr(widget, "master", None)
        if widget is self:
            if self.canvas.yview() != (0.0, 1.0):
                direction = -1 if event.num == 4 or getattr(event, "delta", 0) > 0 else 1
                self.canvas.yview_scroll(direction * 3, "units")
            return "break"


def add_control_tab(notebook, title):
    frame = ScrollableFrame(notebook)
    notebook.add(frame, text=title)
    return frame.inner


def style_toolbar(toolbar):
    """Match Matplotlib's classic Tk widgets to the surrounding ttk surface."""
    def apply(widget):
        options = widget.keys()
        for key, value in (("background", PALETTE["surface"]), ("foreground", PALETTE["text"]),
                           ("activebackground", PALETTE["accent_soft"]),
                           ("highlightcolor", PALETTE["accent"]), ("highlightthickness", 1)):
            if key in options:
                widget.configure(**{key: value})
        for child in widget.winfo_children():
            apply(child)
    apply(toolbar)
