"""Point-table editor synchronized with DigitLab's calibrated image coordinates."""
import tkinter as tk
from tkinter import ttk
import numpy as np
from phystools.gui.theme import PALETTE


class PointTable:
    def __init__(self, app, parent):
        self.app = app
        self.selected = ()
        self.highlight = None
        self.refreshing = False
        self.mode = tk.StringVar(app.root, "Calibradas")
        self.x_value = tk.StringVar(app.root)
        self.y_value = tk.StringVar(app.root)
        box = ttk.LabelFrame(parent, text="Tabla de puntos", padding=10, style="Card.TLabelframe")
        box.grid(row=1, column=0, sticky="ew", padx=8, pady=8)
        box.columnconfigure(0, weight=1)
        combo = ttk.Combobox(box, textvariable=self.mode, state="readonly", values=("Calibradas", "Píxeles"))
        combo.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        self.tree = ttk.Treeview(box, columns=("x", "y"), show="tree headings", height=6, selectmode="extended")
        self.tree.heading("#0", text="#")
        self.tree.column("#0", width=40, minwidth=30, stretch=False)
        for key in ("x", "y"):
            self.tree.heading(key, text=key.upper())
            self.tree.column(key, width=120, minwidth=70, stretch=True)
        self.tree.grid(row=1, column=0, sticky="ew")
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        scroll.grid(row=1, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind("<<TreeviewSelect>>", self._selection_changed)
        self.tree.bind("<Delete>", lambda _e: self.delete() or "break")
        self.tree.bind("<Double-1>", self._focus_editor)
        for key, dx, dy in (("Left", -1, 0), ("Right", 1, 0), ("Up", 0, -1), ("Down", 0, 1)):
            self.tree.bind(f"<Control-{key}>", lambda _e, x=dx, y=dy: self.nudge(x, y) or "break")
            self.tree.bind(f"<Control-Shift-{key}>", lambda _e, x=dx, y=dy: self.nudge(.1*x, .1*y) or "break")
        editor = ttk.Frame(box)
        editor.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        editor.columnconfigure((0, 1), weight=1)
        for col, (label, variable) in enumerate((("X", self.x_value), ("Y", self.y_value))):
            ttk.Label(editor, text=label).grid(row=0, column=col, sticky="w")
            entry = ttk.Entry(editor, textvariable=variable, width=10)
            entry.grid(row=1, column=col, sticky="ew", padx=(0, 4) if col == 0 else (4, 0))
            entry.bind("<Return>", lambda _e: self.apply() or "break")
            if col == 0:
                self.x_entry = entry
        self.apply_button = ttk.Button(editor, text="Aplicar coordenadas", command=self.apply)
        self.apply_button.grid(row=2, column=0, columnspan=2, sticky="ew", pady=6)
        self.delete_button = ttk.Button(editor, text="Borrar selección", command=self.delete, style="Danger.TButton")
        self.delete_button.grid(row=3, column=0, columnspan=2, sticky="ew")
        ttk.Label(box, text="Selecciona filas para resaltarlas. Ctrl+flechas mueve 1 px; Ctrl+Mayús+flechas, 0,1 px. Supr borra la selección.",
                  style="Muted.TLabel", wraplength=320).grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 0))

    def reset(self):
        self.selected = ()
        self.highlight = None  # ax.clear() has already removed its artists.

    def _coordinates(self, points):
        points = np.asarray(points, dtype=float).reshape((-1, 2))
        if self.mode.get() == "Píxeles":
            return points
        if not all(point is not None for point in self.app.anchors):
            raise ValueError("Completa la calibración o elige coordenadas en píxeles.")
        x = self.app._pixel_to_calibrated(points[:, 0], "x")
        y = self.app._pixel_to_calibrated(points[:, 1], "y")
        return np.column_stack((x, y))

    def refresh(self):
        self.selected = tuple(i for i in self.selected if 0 <= i < len(self.app.points))
        try:
            values = self._coordinates(self.app.points)
        except (ValueError, TypeError, np.linalg.LinAlgError):
            values = np.full((len(self.app.points), 2), np.nan)
        self.refreshing = True
        try:
            self.tree.delete(*self.tree.get_children())
            for i, (x, y) in enumerate(values):
                self.tree.insert("", "end", iid=str(i), text=str(i+1),
                                 values=tuple(f"{value:.10g}" if np.isfinite(value) else "—" for value in (x, y)))
            self.tree.selection_set(tuple(map(str, self.selected)))
        finally:
            self.refreshing = False
        self._update_editor(values)
        self._highlight()

    def select(self, *indices):
        self.selected = tuple(indices)
        self.refresh()
        if self.selected:
            self.tree.see(str(self.selected[0]))

    def _selection_changed(self, _event=None):
        if self.refreshing:
            return
        self.selected = tuple(int(i) for i in self.tree.selection())
        self._update_editor()
        self._highlight()

    def _update_editor(self, values=None):
        single = len(self.selected) == 1
        self.apply_button.state(["!disabled"] if single else ["disabled"])
        self.delete_button.state(["!disabled"] if self.selected else ["disabled"])
        if single:
            if values is None:
                try:
                    values = self._coordinates(self.app.points)
                except (ValueError, TypeError, np.linalg.LinAlgError):
                    values = np.full((len(self.app.points), 2), np.nan)
            for variable, value in zip((self.x_value, self.y_value), values[self.selected[0]]):
                variable.set(f"{value:.12g}" if np.isfinite(value) else "")
        else:
            self.x_value.set("")
            self.y_value.set("")

    def _highlight(self):
        if self.highlight is not None:
            try:
                self.highlight.remove()
            except (ValueError, NotImplementedError):
                pass
            self.highlight = None
        if self.selected:
            points = np.asarray([self.app.points[i] for i in self.selected])
            self.highlight, = self.app.ax.plot(points[:, 0], points[:, 1], linestyle="none", marker="o",
                                               markersize=12, markerfacecolor="none", markeredgecolor=PALETTE["accent"],
                                               markeredgewidth=2.4, zorder=16)
        self.app.canvas.draw_idle()

    def _focus_editor(self, _event=None):
        self.x_entry.focus_set()
        self.x_entry.selection_range(0, tk.END)

    def _pixels_from_values(self, x, y):
        if not np.isfinite([x, y]).all():
            raise ValueError("Las coordenadas deben ser números finitos.")
        if self.mode.get() == "Píxeles":
            return x, y
        pixels = []
        for value, axis in ((x, "x"), (y, "y")):
            fit = self.app._axis_fit(axis)
            if fit["scale"] == "log":
                if value <= 0:
                    raise ValueError("Una coordenada logarítmica debe ser positiva.")
                value = np.log10(value)
            pixels.append((value - fit["intercept"]) / fit["slope"])
        return tuple(pixels)

    def _inside_image(self, points):
        if self.app.image is None:
            return False
        height, width = self.app.image.shape[:2]
        return all(np.isfinite([x,y]).all() and 0 <= x < width and 0 <= y < height for x,y in points)

    def apply(self):
        if len(self.selected) != 1:
            return
        try:
            point = self._pixels_from_values(float(self.x_value.get()), float(self.y_value.get()))
            if not self._inside_image([point]):
                raise ValueError("El punto debe quedar dentro de la imagen.")
        except (ValueError, TypeError, np.linalg.LinAlgError) as exc:
            self.app.status.set("No se aplicó la edición: " + str(exc))
            return
        self.app._push_undo()
        self.app.points[self.selected[0]] = point
        self.app._redraw_data_points()
        self.app.status.set("Coordenadas actualizadas. Puedes deshacer la edición.")

    def nudge(self, dx, dy):
        if not self.selected:
            return
        moved = [(self.app.points[i][0]+dx, self.app.points[i][1]+dy) for i in self.selected]
        if not self._inside_image(moved):
            self.app.status.set("El desplazamiento saldría de la imagen.")
            return
        self.app._push_undo()
        for i, point in zip(self.selected, moved):
            self.app.points[i] = point
        self.app._redraw_data_points()
        self.app.status.set("Selección desplazada. Puedes deshacer la edición.")

    def delete(self):
        if not self.selected:
            return
        self.app._push_undo()
        for index in sorted(self.selected, reverse=True):
            del self.app.points[index]
        self.selected = ()
        self.app._redraw_data_points()
        self.app.status.set("Selección borrada. Puedes recuperarla con Deshacer.")
