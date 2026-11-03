"""Interactive Tk citation canvas: chronological columns, selection, pan and zoom."""
import math
import tkinter as tk
from tkinter import ttk

from phystools.gui.theme import PALETTE
from phystools.references.graph import chronological_layout


class CitationCanvas(ttk.Frame):
    def __init__(self, parent, on_select, on_open):
        super().__init__(parent)
        self.on_select = on_select
        self.on_open = on_open
        self.papers = {}
        self.edges = set()
        self.members = set()
        self.positions = {}
        self.columns = {}
        self.layout_signature = None
        self.thematic = False
        self.topic_labels = {}
        self.selected = None
        self.zoom = 1.0
        self.drag_id = None
        self.needs_fit = True
        self.auto_fit = True
        self.canvas = tk.Canvas(self, background="#f8fbfc", highlightthickness=0, takefocus=True)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        horizontal = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        horizontal.grid(row=1, column=0, sticky="ew")
        vertical = ttk.Scrollbar(self, command=self.canvas.yview)
        vertical.grid(row=0, column=1, sticky="ns")
        self.canvas.configure(xscrollcommand=horizontal.set, yscrollcommand=vertical.set)
        self.canvas.bind("<Configure>", self._resize)
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", lambda _e: setattr(self, "drag_id", None))
        self.canvas.bind("<Double-1>", self._double_click)
        self.canvas.bind("<Motion>", self._hover)
        self.canvas.bind("<Leave>", lambda _e: self.canvas.delete("tooltip"))
        self.canvas.bind("<MouseWheel>", lambda e: self.zoom_at(e, 1.15 if e.delta > 0 else 1 / 1.15))
        self.canvas.bind("<Button-4>", lambda e: self.zoom_at(e, 1.15))
        self.canvas.bind("<Button-5>", lambda e: self.zoom_at(e, 1 / 1.15))
        self.canvas.bind("<Right>", lambda _e: self._next_node(1))
        self.canvas.bind("<Left>", lambda _e: self._next_node(-1))
        self.canvas.bind("<Return>", lambda _e: self.on_open())

    def set_graph(self, papers, edges, members, selected=None, fit=False, layout=None, topic_labels=None):
        changed = set(papers) != set(self.papers) or any(
            self.papers[key].year != paper.year for key, paper in papers.items() if key in self.papers)
        self.papers, self.edges, self.members = papers, edges, members
        self.topic_labels = topic_labels or {}
        signature = (tuple(sorted(layout[0].items())), tuple(sorted(layout[1].items()))) if layout is not None else None
        changed = changed or signature != self.layout_signature or (layout is not None) != self.thematic
        self.layout_signature = signature
        self.thematic = layout is not None
        self.selected = selected if selected in papers else None
        if changed:
            self.positions, self.columns = layout if layout is not None else chronological_layout(papers)
        self.needs_fit = fit or changed or self.needs_fit
        if self.needs_fit and self.canvas.winfo_width() > 20:
            self.fit()
        else:
            self.render()

    def _resize(self, _event):
        if self.needs_fit or self.auto_fit:
            self.fit()
        elif not self.papers:
            self.render()

    def fit(self):
        if self.canvas.winfo_width() <= 20:
            self.needs_fit = True
            return
        width = max((x for x, _ in self.positions.values()), default=120) + 110
        height = max((y for _, y in self.positions.values()), default=90) + 80
        self.zoom = max(.08, min(1.2, (self.canvas.winfo_width() - 20) / width,
                                 (self.canvas.winfo_height() - 20) / height))
        self.needs_fit = False
        self.auto_fit = True
        self.render()
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)

    def render(self):
        c = self.canvas
        c.delete("all")
        if not self.papers:
            c.create_text(max(180, c.winfo_width() / 2), max(70, c.winfo_height() / 2),
                          text="No hay artículos visibles.\nAñade un DOI o revisa los filtros de años y temas.",
                          fill=PALETTE["muted"], font=("TkDefaultFont", 11), justify="center")
            c.configure(scrollregion=(0, 0, max(1, c.winfo_width()), max(1, c.winfo_height())))
            return
        z = self.zoom
        height = max(y for _, y in self.positions.values()) + 80
        step = 1 if self.thematic else max(1, math.ceil(.4 / z))
        column_xs = list(self.columns)
        for index, (x, year) in enumerate(self.columns.items()):
            c.create_line(x * z, 45 * z, x * z, height * z, fill="#e1ebee", dash=(3, 5))
            if index % step == 0:
                label = year if not self.thematic or len(year) <= 22 else year[:20] + "…"
                if self.thematic:
                    gaps = [abs(x - other) * z for other in column_xs if other != x]
                    width = max(65, min(145, min(gaps, default=160) - 10))
                    item = c.create_text(x * z, 3, text=label, width=width, anchor="n",
                                         fill=PALETTE["muted"], font=("TkDefaultFont", 8, "bold"))
                    left = c.bbox(item)[0]
                    if left < 4:
                        c.move(item, 4 - left, 0)
                else:
                    c.create_text(x * z, 22, text=label, fill=PALETTE["muted"], font=("TkDefaultFont", 9, "bold"))
        radius = max(5, 13 * z)
        # Dim unrelated edges so selecting a node exposes its immediate neighborhood.
        for source, target in sorted(self.edges, key=lambda e: self.selected in e):
            x1, y1 = (v * z for v in self.positions[source])
            x2, y2 = (v * z for v in self.positions[target])
            distance = math.hypot(x2 - x1, y2 - y1)
            if distance < 2 * radius:
                continue
            dx, dy = (x2 - x1) / distance, (y2 - y1) / distance
            active = self.selected in (source, target)
            color = (PALETTE["accent"] if source == self.selected else PALETTE["coral"]) if active else "#bbcdd2"
            c.create_line(x1 + dx * radius, y1 + dy * radius, x2 - dx * radius, y2 - dy * radius,
                          fill=color, width=2 if active else 1, arrow="last", arrowshape=(7, 9, 3))
        for key, paper in self.papers.items():
            x, y = (value * z for value in self.positions[key])
            selected = key == self.selected
            color = PALETTE["accent"] if key in self.members else PALETTE["coral"]
            tags = ("node", "paper:" + key)
            if selected:
                c.create_oval(x - radius - 5, y - radius - 5, x + radius + 5, y + radius + 5,
                              fill="#dceff0", outline=PALETTE["text"], width=2, tags=tags)
            c.create_oval(x - radius, y - radius, x + radius, y + radius,
                          fill=color, outline="#ffffff", width=2, tags=tags)
            if z >= .55:
                title = paper.title if len(paper.title) <= 24 else paper.title[:22] + "…"
                author = paper.authors[0].split(",")[0] if paper.authors else "Sin autor"
                label = f"{author[:21]} · {paper.year or 's/a'}"
                if not self.thematic or z >= 1:
                    label += "\n" + title
                c.create_text(x, y + radius + 7, text=label,
                              anchor="n", justify="center", fill=PALETTE["text"],
                              font=("TkDefaultFont", 9 if selected else 8), tags=tags)
        width = max(x for x, _ in self.positions.values()) + 110
        c.configure(scrollregion=(0, 0, max(c.winfo_width(), width * z), max(c.winfo_height(), height * z)))

    def hit_node(self, event):
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        for item in reversed(self.canvas.find_overlapping(x - 2, y - 2, x + 2, y + 2)):
            for tag in self.canvas.gettags(item):
                if tag.startswith("paper:"):
                    return tag[6:]
        return None

    def _press(self, event):
        self.canvas.focus_set()
        self.drag_id = self.hit_node(event)
        if self.drag_id:
            self.on_select(self.drag_id)
            self.drag_offset = self.canvas.canvasy(event.y) / self.zoom - self.positions[self.drag_id][1]
        else:
            self.canvas.scan_mark(event.x, event.y)

    def _drag(self, event):
        if self.drag_id in self.positions:
            self.auto_fit = False
            x, _ = self.positions[self.drag_id]
            self.positions[self.drag_id] = (x, max(60, self.canvas.canvasy(event.y) / self.zoom - self.drag_offset))
            self.render()
        else:
            self.canvas.scan_dragto(event.x, event.y, gain=1)

    def _double_click(self, event):
        key = self.hit_node(event)
        if key:
            self.on_select(key)
            self.on_open()

    def _hover(self, event):
        c = self.canvas
        c.delete("tooltip")
        key = self.hit_node(event)
        c.configure(cursor="hand2" if key else "")
        if key is None:
            return
        paper = self.papers[key]
        x, y = c.canvasx(event.x + 14), c.canvasy(event.y + 18)
        topics = "; ".join(self.topic_labels.get(key, {}).values())
        text = c.create_text(x, y, anchor="nw", text=f"{paper.title}\n{paper.year or 'Sin año'}" + (f"\n{topics}" if topics else ""),
                             fill="white", width=min(320, max(100, c.winfo_width() - 30)),
                             font=("TkDefaultFont", 9), tags="tooltip")
        left, top, right, bottom = c.bbox(text)
        dx = min(0, c.canvasx(c.winfo_width() - 10) - right)
        dy = min(0, c.canvasy(c.winfo_height() - 10) - bottom)
        c.move(text, dx, dy)
        left, top, right, bottom = c.bbox(text)
        background = c.create_rectangle(left - 6, top - 4, right + 6, bottom + 4,
                                        fill=PALETTE["header"], outline="", tags="tooltip")
        c.tag_lower(background, text)

    def _next_node(self, delta):
        keys = sorted(self.positions, key=lambda key: self.positions[key])
        if keys:
            index = keys.index(self.selected) if self.selected in keys else 0
            self.on_select(keys[(index + delta) % len(keys)])
        return "break"

    def zoom_at(self, event, factor):
        old = self.zoom
        self.zoom = max(.08, min(3.0, old * factor))
        x = self.canvas.canvasx(event.x) / old
        y = self.canvas.canvasy(event.y) / old
        self.needs_fit = False
        self.auto_fit = False
        self.render()
        region = [float(v) for v in self.canvas.cget("scrollregion").split()]
        self.canvas.xview_moveto(max(0, (x * self.zoom - event.x) / max(1, region[2])))
        self.canvas.yview_moveto(max(0, (y * self.zoom - event.y) / max(1, region[3])))
        return "break"
