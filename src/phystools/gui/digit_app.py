"""Local image plot digitizer with visible, draggable calibration anchors."""
from pathlib import Path
import csv
import io
import json
import subprocess
import sys
import zipfile
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import matplotlib.image as mpimg
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
import numpy as np
import pandas as pd

from phystools.gui.theme import PALETTE, configure_theme


class DigitLab:
    ANCHOR_NAMES = ("X1", "X2", "Y1", "Y2")
    ANCHOR_COLORS = ("#1769aa", "#00a89d", "#ee795d", "#8b5cf6")
    ZOOM_RADIUS = 55

    def __init__(self, root):
        self.root = root
        configure_theme(root)
        root.title("DigitLab — phystools")
        root.geometry("1380x860")
        root.minsize(1050, 680)
        self.image = None
        self.image_path = None
        self.series_data = {"series1": []}
        self.points = self.series_data["series1"]
        self.anchors = [None] * 4
        self.extra_anchors = {"x": [], "y": []}
        self.pending_extra_reference = None
        self.anchor_values = [tk.StringVar(value=v) for v in ("0", "1", "0", "1")]
        self.anchor_markers = []
        self.point_artist = None
        self.dragging_anchor = None
        self.dragging_data = None
        self.pending_anchor = None
        self.undo_stack = []
        self.redo_stack = []
        self.auto_points_artist = None
        self.last_export_path = None
        self.mode = tk.StringVar(value="points")
        self.zoom_enabled = tk.BooleanVar(value=True)
        self.x_scale = tk.StringVar(value="linear")
        self.y_scale = tk.StringVar(value="linear")
        self.csv_delimiter = tk.StringVar(value=",")
        self.include_header = tk.BooleanVar(value=True)
        self.include_sigma = tk.BooleanVar(value=False)
        self.sigma_value = tk.StringVar(value="")
        self.series_name = tk.StringVar(value="series1")
        self.x_column_name = tk.StringVar(value="x")
        self.y_column_name = tk.StringVar(value="y")
        self.x_unit = tk.StringVar(value="")
        self.y_unit = tk.StringVar(value="")
        self._build()
        self._update_anchor_table()
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def _build(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)
        header = ttk.Frame(self.root, style="Header.TFrame", padding=(22, 14))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="DigitLab", style="HeaderTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(header, text="Image data extraction  •  phystools", style="HeaderSubtitle.TLabel").grid(row=1, column=0, sticky="w")
        ttk.Label(header, text="DIGITIZE   /   CALIBRATE   /   EXPORT", style="HeaderPill.TLabel").grid(row=0, column=1, rowspan=2, sticky="e")
        ttk.Frame(header, style="HeaderAccent.TFrame", height=4).grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))

        body = ttk.Frame(self.root, padding=12)
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=0, minsize=300)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        side_outer = ttk.Frame(body, style="Sidebar.TFrame", padding=4)
        side_outer.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        side_canvas = tk.Canvas(side_outer, width=300, highlightthickness=0, background=PALETTE["sidebar"])
        side_scroll = ttk.Scrollbar(side_outer, orient="vertical", command=side_canvas.yview)
        side_canvas.configure(yscrollcommand=side_scroll.set)
        side_canvas.pack(side="left", fill="both", expand=True)
        side_scroll.pack(side="right", fill="y")
        side = ttk.Frame(side_canvas, style="Sidebar.TFrame", padding=10)
        side_window = side_canvas.create_window((0, 0), window=side, anchor="nw")
        side.columnconfigure(0, weight=1)
        side.bind("<Configure>", lambda _e: side_canvas.configure(scrollregion=side_canvas.bbox("all")))
        side_canvas.bind("<Configure>", lambda e: side_canvas.itemconfigure(side_window, width=e.width))
        ttk.Button(side, text="Abrir imagen…", command=self.open_image, style="Accent.TButton").grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(side, text="CALIBRACIÓN", style="Section.TLabel").grid(row=1, column=0, sticky="w", pady=(2, 6))
        ttk.Label(side, text="Selecciona cada referencia y haz clic\nsobre su ubicación en la figura.", wraplength=270).grid(row=2, column=0, sticky="w", pady=(0, 8))
        self.anchor_rows = ttk.Frame(side, style="Sidebar.TFrame")
        self.anchor_rows.grid(row=3, column=0, sticky="ew")
        self.anchor_rows.columnconfigure(2, weight=1)
        for i, name in enumerate(self.ANCHOR_NAMES):
            ttk.Radiobutton(self.anchor_rows, text=name, variable=self.mode, value=f"anchor:{i}", command=self._update_anchor_table).grid(row=i, column=0, sticky="w", pady=3)
            ttk.Label(self.anchor_rows, text="valor").grid(row=i, column=1, padx=(6, 4))
            entry = ttk.Entry(self.anchor_rows, textvariable=self.anchor_values[i], width=12)
            entry.grid(row=i, column=2, sticky="ew", pady=3)
            entry.bind("<KeyRelease>", lambda _e: self._update_anchor_table())
            self.anchor_value_entries = getattr(self, "anchor_value_entries", []) + [entry]
        self.anchor_table = ttk.Label(side, text="", style="Muted.TLabel", justify="left")
        self.anchor_table.grid(row=4, column=0, sticky="w", pady=(8, 6))
        scale_row = ttk.Frame(side, style="Sidebar.TFrame")
        scale_row.grid(row=5, column=0, sticky="ew", pady=(3, 5))
        ttk.Label(scale_row, text="Escala X").grid(row=0, column=0, sticky="w")
        x_scale_combo = ttk.Combobox(scale_row, textvariable=self.x_scale, values=("linear", "log"), state="readonly", width=8)
        x_scale_combo.grid(row=0, column=1, padx=(4, 10))
        x_scale_combo.bind("<<ComboboxSelected>>", lambda _e: self._update_anchor_table())
        ttk.Label(scale_row, text="Y").grid(row=0, column=2, sticky="w")
        y_scale_combo = ttk.Combobox(scale_row, textvariable=self.y_scale, values=("linear", "log"), state="readonly", width=8)
        y_scale_combo.grid(row=0, column=3, padx=4)
        y_scale_combo.bind("<<ComboboxSelected>>", lambda _e: self._update_anchor_table())
        ref_buttons = ttk.Frame(side, style="Sidebar.TFrame")
        ref_buttons.grid(row=6, column=0, sticky="ew", pady=3)
        ttk.Button(ref_buttons, text="Colocar siguiente referencia", command=self.select_next_anchor).grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 3))
        ttk.Button(ref_buttons, text="+ Ref X", command=lambda: self.add_axis_reference("x")).grid(row=1, column=0, sticky="ew", padx=(0, 2))
        ttk.Button(ref_buttons, text="+ Ref Y", command=lambda: self.add_axis_reference("y")).grid(row=1, column=1, sticky="ew", padx=(2, 0))
        ttk.Separator(side).grid(row=7, column=0, sticky="ew", pady=10)
        ttk.Label(side, text="DIGITALIZACIÓN", style="Section.TLabel").grid(row=8, column=0, sticky="w", pady=(0, 6))
        ttk.Radiobutton(side, text="Añadir puntos de datos", variable=self.mode, value="points").grid(row=9, column=0, sticky="w", pady=2)
        self.series_choice = ttk.Combobox(side, textvariable=self.series_name, state="readonly", values=["series1"])
        self.series_choice.grid(row=10, column=0, sticky="ew", pady=2)
        self.series_choice.bind("<<ComboboxSelected>>", self.switch_series)
        ttk.Button(side, text="Nueva serie…", command=self.add_series).grid(row=11, column=0, sticky="ew", pady=2)
        ttk.Checkbutton(side, text="Lupa y vista previa", variable=self.zoom_enabled).grid(row=12, column=0, sticky="w", pady=2)
        ttk.Label(side, text="Haz clic sobre la curva para digitalizarla punto a punto.", wraplength=270, style="Muted.TLabel").grid(row=13, column=0, sticky="w", pady=(7, 2))
        self.point_count = ttk.Label(side, text="Puntos: 0", style="Muted.TLabel")
        self.point_count.grid(row=17, column=0, sticky="w", pady=(5, 8))
        edit_row = ttk.Frame(side, style="Sidebar.TFrame")
        edit_row.grid(row=18, column=0, sticky="ew")
        ttk.Button(edit_row, text="Deshacer", command=self.undo_point).pack(side="left", fill="x", expand=True, padx=(0, 3))
        ttk.Button(edit_row, text="Rehacer", command=self.redo_point).pack(side="left", fill="x", expand=True, padx=3)
        ttk.Button(side, text="Borrar puntos", command=self.clear_points).grid(row=19, column=0, sticky="ew", pady=3)
        ttk.Button(side, text="Exportar CSV…", command=self.export_csv, style="Accent.TButton").grid(row=20, column=0, sticky="ew", pady=(8, 3))
        csv_options = ttk.LabelFrame(side, text="Opciones de CSV", padding=6, style="Card.TLabelframe")
        csv_options.grid(row=21, column=0, sticky="ew", pady=4)
        ttk.Label(csv_options, text="Separador").grid(row=0, column=0, sticky="w")
        ttk.Combobox(csv_options, textvariable=self.csv_delimiter, values=(",", ";", "\\t"), state="readonly", width=5).grid(row=0, column=1, padx=4)
        ttk.Checkbutton(csv_options, text="Encabezado", variable=self.include_header).grid(row=1, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(csv_options, text="Añadir σy constante", variable=self.include_sigma).grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Entry(csv_options, textvariable=self.sigma_value, width=9).grid(row=3, column=0, sticky="w")
        ttk.Label(csv_options, text="valor de σy").grid(row=3, column=1, sticky="w")
        ttk.Label(csv_options, text="Columna X / unidad").grid(row=4, column=0, sticky="w")
        ttk.Entry(csv_options, textvariable=self.x_column_name, width=8).grid(row=4, column=1, sticky="ew")
        ttk.Entry(csv_options, textvariable=self.x_unit, width=8).grid(row=4, column=2, sticky="ew")
        ttk.Label(csv_options, text="Columna Y / unidad").grid(row=5, column=0, sticky="w")
        ttk.Entry(csv_options, textvariable=self.y_column_name, width=8).grid(row=5, column=1, sticky="ew")
        ttk.Entry(csv_options, textvariable=self.y_unit, width=8).grid(row=5, column=2, sticky="ew")
        ttk.Button(side, text="Abrir CSV en FitLab", command=self.open_in_fitlab).grid(row=22, column=0, sticky="ew", pady=3)
        ttk.Button(side, text="Guardar proyecto…", command=self.save_project).grid(row=23, column=0, sticky="ew", pady=(10, 3))
        ttk.Button(side, text="Abrir proyecto…", command=self.load_project).grid(row=24, column=0, sticky="ew", pady=3)
        ttk.Label(side, text="Arrastra los marcadores para ajustar la calibración. Clic derecho sobre un punto para borrarlo.", wraplength=270, style="Muted.TLabel").grid(row=25, column=0, sticky="w", pady=(8, 0))

        viewer = ttk.Frame(body, style="Card.TFrame", padding=8)
        viewer.grid(row=0, column=1, sticky="nsew")
        viewer.columnconfigure(0, weight=1)
        viewer.rowconfigure(0, weight=1)
        self.fig, self.ax = plt.subplots(figsize=(9, 6))
        self.fig.patch.set_facecolor(PALETTE["surface"])
        self.ax.set_axis_off()
        self.canvas = FigureCanvasTkAgg(self.fig, master=viewer)
        self.canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew")
        toolbar_frame = ttk.Frame(viewer)
        toolbar_frame.grid(row=1, column=0, sticky="ew")
        self.toolbar = NavigationToolbar2Tk(self.canvas, toolbar_frame, pack_toolbar=False)
        self.toolbar.update()
        self.toolbar.pack(side="left", fill="x")
        self.status = tk.StringVar(value="Abre una figura para comenzar.")
        ttk.Label(self.root, textvariable=self.status, style="Status.TLabel", anchor="w", padding=(14, 7)).grid(row=2, column=0, sticky="ew")

        self.zoom_ax = self.fig.add_axes([0.70, 0.69, 0.24, 0.24], zorder=20)
        self.zoom_ax.set_visible(False)
        self.zoom_ax.set_xticks([])
        self.zoom_ax.set_yticks([])
        for spine in self.zoom_ax.spines.values():
            spine.set_color(PALETTE["accent"])
            spine.set_linewidth(1.7)
        self.zoom_image = None
        self.zoom_crosshair = None
        self.zoom_preview = None
        self._button_press_cid = self.canvas.mpl_connect("button_press_event", self.on_press)
        self._motion_cid = self.canvas.mpl_connect("motion_notify_event", self.on_motion)
        self._button_release_cid = self.canvas.mpl_connect("button_release_event", self.on_release)
        self._key_cid = self.canvas.mpl_connect("key_press_event", self._on_key)

    def _on_key(self, event):
        if event.key in ("ctrl+z", "cmd+z"):
            self.undo_point()
        elif event.key in ("ctrl+y", "cmd+shift+z"):
            self.redo_point()

    def add_series(self):
        name = simpledialog.askstring("Nueva serie", "Nombre de la serie:", initialvalue=f"series{len(self.series_data) + 1}", parent=self.root)
        if not name:
            return
        name = name.strip()
        if name in self.series_data:
            messagebox.showerror("Nombre repetido", "Ya existe una serie con ese nombre.", parent=self.root)
            return
        self.series_data[self.series_name.get()] = list(self.points)
        self.series_data[name] = []
        self.series_name.set(name)
        self.points = self.series_data[name]
        self.series_choice.configure(values=list(self.series_data))
        self._redraw_data_points()
        self.status.set(f"Serie {name} creada.")

    def switch_series(self, _event=None):
        current = self.series_name.get()
        if current not in self.series_data:
            return
        self.points = self.series_data[current]
        self.undo_stack.clear()
        self.redo_stack.clear()
        self._redraw_data_points()
        self.status.set(f"Serie activa: {current}.")

    def _update_anchor_table(self):
        lines = []
        for i, name in enumerate(self.ANCHOR_NAMES):
            value = self.anchor_values[i].get().strip() or "—"
            loc = self.anchors[i]
            position = f"px ({loc[0]:.1f}, {loc[1]:.1f})" if loc else "sin colocar"
            lines.append(f"{name} = {value}    ·    {position}")
        if all(point is not None for point in self.anchors):
            for axis in ("x", "y"):
                for index, ref in enumerate(self.extra_anchors[axis], start=1):
                    lines.append(f"{axis.upper()}+{index} = {ref['value']:g} · {ref['pixel']:.1f} px")
            try:
                xfit = self._axis_fit("x")
                yfit = self._axis_fit("y")
                xunit = " dex/px" if self.x_scale.get() == "log" else "/px"
                yunit = " dex/px" if self.y_scale.get() == "log" else "/px"
                x_warning = " ⚠ revisa referencias" if xfit["count"] > 2 and xfit["rms"] > 0.01 * xfit["value_range"] else ""
                y_warning = " ⚠ revisa referencias" if yfit["count"] > 2 and yfit["rms"] > 0.01 * yfit["value_range"] else ""
                lines.append(f"X: {xfit['count']} refs · residuo RMS {xfit['rms']:.3g} · 1 px ≈ {abs(xfit['slope']):.3g}{xunit}{x_warning}")
                lines.append(f"Y: {yfit['count']} refs · residuo RMS {yfit['rms']:.3g} · 1 px ≈ {abs(yfit['slope']):.3g}{yunit}{y_warning}")
            except (ValueError, ZeroDivisionError):
                lines.append("Revisa referencias: valores no numéricos o puntos coincidentes.")
        self.anchor_table.configure(text="\n".join(lines))
        self._draw_anchors()

    def _axis_fit(self, axis):
        values = [float(self.anchor_values[i].get()) for i in ((0, 1) if axis == "x" else (2, 3))]
        pixels = [self.anchors[i][0 if axis == "x" else 1] for i in ((0, 1) if axis == "x" else (2, 3))]
        for ref in self.extra_anchors[axis]:
            pixels.append(ref["pixel"])
            values.append(ref["value"])
        scale = self.x_scale.get() if axis == "x" else self.y_scale.get()
        if scale == "log":
            if any(value <= 0 for value in values):
                raise ValueError("Log references must be positive")
            values = np.log10(values)
        pixels = np.asarray(pixels, dtype=float)
        values = np.asarray(values, dtype=float)
        if len(pixels) < 2 or np.ptp(pixels) < 1:
            raise ValueError("Calibration points are too close")
        if np.ptp(values) == 0:
            raise ValueError("Los valores de referencia de cada eje deben ser distintos.")
        slope, intercept = np.polyfit(pixels, values, 1)
        residuals = values - (slope * pixels + intercept)
        rms = float(np.sqrt(np.mean(residuals ** 2)))
        return {"slope": float(slope), "intercept": float(intercept), "rms": rms, "count": len(pixels), "scale": scale, "value_range": float(np.ptp(values))}

    def _pixel_to_calibrated(self, pixels, axis):
        fit = self._axis_fit(axis)
        values = fit["slope"] * np.asarray(pixels, dtype=float) + fit["intercept"]
        return 10 ** values if fit["scale"] == "log" else values

    def select_next_anchor(self):
        missing = next((i for i, p in enumerate(self.anchors) if p is None), None)
        if missing is None:
            self.status.set("Las cuatro referencias ya están colocadas. Puedes moverlas arrastrando sus marcadores.")
            return
        self.mode.set(f"anchor:{missing}")
        self.status.set(f"Colocando {self.ANCHOR_NAMES[missing]}: haz clic en su posición de la imagen.")
        self._update_anchor_table()

    def add_axis_reference(self, axis):
        if not all(point is not None for point in self.anchors):
            messagebox.showinfo("Calibración", "Coloca primero X1, X2, Y1 e Y2.", parent=self.root)
            return
        value = simpledialog.askfloat(f"Referencia adicional {axis.upper()}", f"Valor conocido para esta referencia del eje {axis.upper()}:", parent=self.root)
        if value is None:
            return
        if ((self.x_scale.get() == "log" and axis == "x") or (self.y_scale.get() == "log" and axis == "y")) and value <= 0:
            messagebox.showerror("Valor inválido", "Las referencias de una escala logarítmica deben ser positivas.", parent=self.root)
            return
        self.pending_extra_reference = (axis, float(value))
        self.mode.set("extra_reference")
        self.status.set(f"Haz clic sobre la marca del eje {axis.upper()} que corresponde a {value:g}.")

    def open_image(self):
        path = filedialog.askopenfilename(title="Abrir figura", filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.tif *.tiff *.bmp"), ("Todos los archivos", "*.*")])
        if not path:
            return
        try:
            self.image = mpimg.imread(path)
        except Exception as exc:
            messagebox.showerror("No se pudo abrir", str(exc), parent=self.root)
            return
        self.image_path = Path(path)
        self.points.clear()
        self.series_data = {"series1": self.points}
        self.extra_anchors = {"x": [], "y": []}
        self.series_name.set("series1")
        self.series_choice.configure(values=["series1"])
        self.undo_stack.clear(); self.redo_stack.clear()
        self.anchors = [None] * 4
        self.ax.clear()
        self.ax.imshow(self.image, origin="upper")
        self.ax.set_title(self.image_path.name, loc="left", color=PALETTE["text"], fontsize=11, pad=10)
        self.ax.set_axis_off()
        self.mode.set("anchor:0")
        self._redraw_data_points()
        self.canvas.draw_idle()
        self._update_anchor_table()
        self.status.set("Imagen cargada. Coloca X1, X2, Y1 y Y2; arrastra sus marcadores para ajustarlos.")

    def on_press(self, event):
        if event.inaxes is not self.ax or event.xdata is None:
            return
        # Drag an existing calibration point when the pointer is close to it.
        if event.button == 1 and self.mode.get() == "points":
            hit = self._nearest_anchor(event.xdata, event.ydata)
            if hit is not None:
                self.dragging_anchor = hit
                return
        mode = self.mode.get()
        if mode.startswith("anchor:"):
            index = int(mode.split(":")[1])
            self.anchors[index] = (float(event.xdata), float(event.ydata))
            self._update_anchor_table()
            self.status.set(f"{self.ANCHOR_NAMES[index]} colocado. Puedes arrastrar el marcador o editar su valor.")
            next_missing = next((i for i, p in enumerate(self.anchors) if p is None), None)
            if next_missing is not None:
                self.mode.set(f"anchor:{next_missing}")
            else:
                self.mode.set("points")
                self.status.set("Calibración completa. Haz clic para añadir datos; arrastra los marcadores para ajustar referencias.")
            return
        if mode == "extra_reference" and self.pending_extra_reference:
            axis, value = self.pending_extra_reference
            pixel = float(event.xdata if axis == "x" else event.ydata)
            self.extra_anchors[axis].append({"pixel": pixel, "value": value})
            self.pending_extra_reference = None
            self.mode.set("points" if all(p is not None for p in self.anchors) else "anchor:0")
            self._update_anchor_table()
            self.status.set(f"Referencia adicional del eje {axis.upper()} añadida; el ajuste y su residuo se actualizaron.")
            return
        if mode == "points" and all(p is not None for p in self.anchors):
            if event.button == 3:
                self._delete_nearest_data_point(event.xdata, event.ydata)
                return
            hit = self._nearest_data_point(event.xdata, event.ydata)
            if hit is not None and event.button == 1:
                self.dragging_data = hit
                self._push_undo()
                return
            self._push_undo()
            self.points.append((float(event.xdata), float(event.ydata)))
            self._redraw_data_points()
            self.status.set(f"Punto {len(self.points)} añadido. Haz clic de nuevo para continuar.")
        elif mode == "points":
            self.status.set("Coloca las cuatro referencias X1, X2, Y1 e Y2 antes de digitalizar.")

    def on_motion(self, event):
        if self.dragging_anchor is not None and event.inaxes is self.ax and event.xdata is not None:
            kind, *key = self.dragging_anchor
            if kind == "base":
                index = key[0]
                self.anchors[index] = (float(event.xdata), float(event.ydata))
            else:
                axis, index = key
                self.extra_anchors[axis][index]["pixel"] = float(event.xdata if axis == "x" else event.ydata)
            self._update_anchor_table()
            return
        if self.dragging_data is not None and event.inaxes is self.ax and event.xdata is not None:
            self.points[self.dragging_data] = (float(event.xdata), float(event.ydata))
            self._redraw_data_points()
            return
        if event.inaxes is self.ax and event.xdata is not None and self.zoom_enabled.get() and self.image is not None:
            self._update_zoom(event.xdata, event.ydata)
        elif self.zoom_ax.get_visible():
            self.zoom_ax.set_visible(False)
            self.canvas.draw_idle()

    def on_release(self, _event):
        if self.dragging_anchor is not None:
            kind, *key = self.dragging_anchor
            name = self.ANCHOR_NAMES[key[0]] if kind == "base" else f"referencia adicional {key[0].upper()}"
            self.dragging_anchor = None
            self.status.set(f"{name} ajustado. La calibración se actualizó.")
        if self.dragging_data is not None:
            self.dragging_data = None
            self.status.set("Punto ajustado.")

    def _nearest_anchor(self, x, y):
        best, distance = None, float("inf")
        for i, point in enumerate(self.anchors):
            if point is None:
                continue
            dx = (point[0] - x) * self.ax.bbox.width / (self.ax.get_xlim()[1] - self.ax.get_xlim()[0])
            dy = (point[1] - y) * self.ax.bbox.height / (self.ax.get_ylim()[0] - self.ax.get_ylim()[1])
            d = (dx * dx + dy * dy) ** 0.5
            if d < distance:
                best, distance = ("base", i), d
        for axis in ("x", "y"):
            for i, ref in enumerate(self.extra_anchors[axis]):
                px, py = (ref["pixel"], self.anchors[0][1]) if axis == "x" else (self.anchors[2][0], ref["pixel"])
                dx = (px - x) * self.ax.bbox.width / (self.ax.get_xlim()[1] - self.ax.get_xlim()[0])
                dy = (py - y) * self.ax.bbox.height / (self.ax.get_ylim()[0] - self.ax.get_ylim()[1])
                d = (dx * dx + dy * dy) ** 0.5
                if d < distance:
                    best, distance = ("extra", axis, i), d
        return best if distance <= 12 else None

    def _draw_anchors(self):
        if not hasattr(self, "ax"):
            return
        for artist in self.anchor_markers:
            try:
                artist.remove()
            except ValueError:
                pass
        self.anchor_markers.clear()
        if self.image is not None:
            for i, point in enumerate(self.anchors):
                if point is None:
                    continue
                marker, = self.ax.plot(point[0], point[1], marker="o", markersize=9, markerfacecolor=self.ANCHOR_COLORS[i], markeredgecolor="white", markeredgewidth=1.5, linestyle="none", zorder=12, picker=True)
                label = self.ax.annotate(self.ANCHOR_NAMES[i], point, xytext=(7, 7), textcoords="offset points", color="white", fontsize=9, fontweight="bold", bbox={"boxstyle": "round,pad=0.2", "fc": self.ANCHOR_COLORS[i], "ec": "white", "lw": 0.5}, zorder=13)
                self.anchor_markers.extend((marker, label))
            if all(point is not None for point in self.anchors):
                for axis, refs in self.extra_anchors.items():
                    for index, ref in enumerate(refs):
                        point = (ref["pixel"], self.anchors[0][1]) if axis == "x" else (self.anchors[2][0], ref["pixel"])
                        color = PALETTE["accent"] if axis == "x" else PALETTE["teal"]
                        marker, = self.ax.plot(point[0], point[1], marker="D", markersize=7, markerfacecolor=color, markeredgecolor="white", markeredgewidth=1.2, linestyle="none", zorder=12, picker=True)
                        label = self.ax.annotate(f"{axis.upper()}+{index + 1}", point, xytext=(7, -11), textcoords="offset points", color="white", fontsize=8, fontweight="bold", bbox={"boxstyle": "round,pad=0.2", "fc": color, "ec": "white", "lw": 0.5}, zorder=13)
                        self.anchor_markers.extend((marker, label))
        self.canvas.draw_idle()

    def _update_zoom(self, x, y):
        height, width = self.image.shape[:2]
        cx, cy = int(round(x)), int(round(y))
        left, right = max(0, cx - self.ZOOM_RADIUS), min(width, cx + self.ZOOM_RADIUS + 1)
        top, bottom = max(0, cy - self.ZOOM_RADIUS), min(height, cy + self.ZOOM_RADIUS + 1)
        crop = self.image[top:bottom, left:right]
        if crop.size == 0:
            return
        self.zoom_ax.clear()
        self.zoom_ax.imshow(crop, origin="upper", extent=(left, right, bottom, top), interpolation="nearest")
        self.zoom_ax.set_xlim(cx - 18, cx + 18)
        self.zoom_ax.set_ylim(cy + 18, cy - 18)
        self.zoom_ax.axvline(x, color="white", lw=0.8, alpha=0.9)
        self.zoom_ax.axhline(y, color="white", lw=0.8, alpha=0.9)
        self.zoom_ax.plot(x, y, marker="+", color=PALETTE["coral"], markersize=12, markeredgewidth=2)
        self.zoom_ax.set_title(f"Vista previa  ·  ({cx}, {cy}) px", fontsize=8, color=PALETTE["text"], pad=2)
        self.zoom_ax.set_visible(True)
        for spine in self.zoom_ax.spines.values():
            spine.set_color(PALETTE["accent"])
            spine.set_linewidth(1.7)
        self.canvas.draw_idle()

    def _redraw_data_points(self):
        for old_artist in getattr(self, "point_artists", []):
            try:
                old_artist.remove()
            except ValueError:
                pass
        self.series_data[self.series_name.get()] = self.points
        colors = (PALETTE["coral"], PALETTE["accent"], PALETTE["teal"], "#8b5cf6", "#d97706", "#be123c")
        self.point_artists = []
        for index, (name, points) in enumerate(self.series_data.items()):
            if points:
                p = np.asarray(points)
                artist, = self.ax.plot(p[:, 0], p[:, 1], "o", color=colors[index % len(colors)], markeredgecolor="white", markeredgewidth=0.8, markersize=6, linestyle="none", zorder=10, label=name)
                self.point_artists.append(artist)
        self.point_artist = self.point_artists[-1] if self.point_artists else None
        if self.ax.get_legend() is not None:
            self.ax.get_legend().remove()
        if len([1 for values in self.series_data.values() if values]) > 1:
            self.ax.legend(loc="best", fontsize=8, framealpha=0.9)
        if hasattr(self, "point_count"):
            self.point_count.configure(text=f"{self.series_name.get()}: {len(self.points)} puntos  ·  {len(self.series_data)} series")
        self.canvas.draw_idle()

    def undo_point(self):
        if self.undo_stack:
            self.redo_stack.append({k: list(v) for k, v in self.series_data.items()})
            self.series_data = self.undo_stack.pop()
            self.points = self.series_data[self.series_name.get()]
            self._redraw_data_points()
            self.status.set("Se deshizo la última edición.")

    def redo_point(self):
        if self.redo_stack:
            self.undo_stack.append({k: list(v) for k, v in self.series_data.items()})
            self.series_data = self.redo_stack.pop()
            self.points = self.series_data[self.series_name.get()]
            self._redraw_data_points()
            self.status.set("Se rehízo la edición.")

    def _push_undo(self):
        self.series_data[self.series_name.get()] = self.points
        self.undo_stack.append({k: list(v) for k, v in self.series_data.items()})
        self.undo_stack = self.undo_stack[-100:]
        self.redo_stack.clear()

    def _nearest_data_point(self, x, y):
        if not self.points:
            return None
        pts = np.asarray(self.points)
        sx = self.ax.bbox.width / abs(self.ax.get_xlim()[1] - self.ax.get_xlim()[0])
        sy = self.ax.bbox.height / abs(self.ax.get_ylim()[0] - self.ax.get_ylim()[1])
        dist = np.hypot((pts[:, 0] - x) * sx, (pts[:, 1] - y) * sy)
        i = int(np.argmin(dist))
        return i if dist[i] <= 9 else None

    def _delete_nearest_data_point(self, x, y):
        i = self._nearest_data_point(x, y)
        if i is None:
            return
        self._push_undo()
        self.points.pop(i)
        self._redraw_data_points()
        self.status.set("Punto borrado. Usa Deshacer para recuperarlo.")

    def clear_points(self):
        if self.points:
            self._push_undo()
        self.points.clear()
        self._redraw_data_points()
        self.status.set("Puntos de datos borrados. La calibración se conserva.")

    def save_project(self):
        if self.image is None:
            messagebox.showinfo("Guardar proyecto", "Abre una imagen antes de guardar el proyecto.", parent=self.root)
            return
        path = filedialog.asksaveasfilename(parent=self.root, title="Guardar proyecto DigitLab", defaultextension=".digitlab", initialfile=f"{self.image_path.stem if self.image_path else 'digitlab'}.digitlab", filetypes=[("Proyecto DigitLab", "*.digitlab")])
        if not path:
            return
        state = {
            "version": 1,
            "image_name": self.image_path.name if self.image_path else "figure.png",
            "points": self.points,
            "series_data": self.series_data,
            "active_series": self.series_name.get(),
            "anchors": self.anchors,
            "extra_anchors": self.extra_anchors,
            "anchor_values": [value.get() for value in self.anchor_values],
            "x_scale": self.x_scale.get(), "y_scale": self.y_scale.get(),
            "csv_delimiter": self.csv_delimiter.get(), "include_header": self.include_header.get(),
            "include_sigma": self.include_sigma.get(), "sigma_value": self.sigma_value.get(),
            "x_column_name": self.x_column_name.get(), "y_column_name": self.y_column_name.get(),
            "x_unit": self.x_unit.get(), "y_unit": self.y_unit.get(),
        }
        try:
            buffer = io.BytesIO()
            np.save(buffer, self.image, allow_pickle=False)
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("project.json", json.dumps(state, ensure_ascii=False, indent=2))
                archive.writestr("image.npy", buffer.getvalue())
            self.status.set(f"Proyecto guardado: {path}")
        except Exception as exc:
            messagebox.showerror("No se pudo guardar", str(exc), parent=self.root)

    def load_project(self):
        path = filedialog.askopenfilename(parent=self.root, title="Abrir proyecto DigitLab", filetypes=[("Proyecto DigitLab", "*.digitlab"), ("Todos los archivos", "*.*")])
        if not path:
            return
        try:
            with zipfile.ZipFile(path) as archive:
                state = json.loads(archive.read("project.json"))
                self.image = np.load(io.BytesIO(archive.read("image.npy")), allow_pickle=False)
            self.image_path = Path(state.get("image_name", "figure.png"))
            stored_series = state.get("series_data") or {"series1": state.get("points", [])}
            self.series_data = {str(name): [tuple(map(float, p)) for p in points] for name, points in stored_series.items()}
            if not self.series_data:
                self.series_data = {"series1": []}
            active = state.get("active_series", next(iter(self.series_data)))
            if active not in self.series_data:
                active = next(iter(self.series_data))
            self.series_name.set(active)
            self.series_choice.configure(values=list(self.series_data))
            self.points = self.series_data[active]
            anchors = state.get("anchors", [None] * 4)
            self.anchors = [tuple(map(float, p)) if p is not None else None for p in anchors]
            self.extra_anchors = {
                axis: [{"pixel": float(ref["pixel"]), "value": float(ref["value"])} for ref in state.get("extra_anchors", {}).get(axis, [])]
                for axis in ("x", "y")
            }
            for var, value in zip(self.anchor_values, state.get("anchor_values", ("0", "1", "0", "1"))):
                var.set(value)
            self.x_scale.set(state.get("x_scale", "linear")); self.y_scale.set(state.get("y_scale", "linear"))
            self.csv_delimiter.set(state.get("csv_delimiter", ",")); self.include_header.set(state.get("include_header", True))
            self.include_sigma.set(state.get("include_sigma", False)); self.sigma_value.set(state.get("sigma_value", ""))
            self.x_column_name.set(state.get("x_column_name", "x")); self.y_column_name.set(state.get("y_column_name", "y"))
            self.x_unit.set(state.get("x_unit", "")); self.y_unit.set(state.get("y_unit", ""))
            self.ax.clear()
            self.ax.imshow(self.image, origin="upper")
            self.ax.set_title(self.image_path.name, loc="left", color=PALETTE["text"], fontsize=11, pad=10)
            self.ax.set_axis_off()
            self.mode.set("points")
            self.undo_stack.clear(); self.redo_stack.clear()
            self._redraw_data_points()
            self._update_anchor_table()
            self.status.set(f"Proyecto cargado: {Path(path).name}")
        except Exception as exc:
            messagebox.showerror("Proyecto inválido", str(exc), parent=self.root)

    def open_in_fitlab(self):
        if self.last_export_path is None or not self.last_export_path.exists():
            self.export_csv()
        if self.last_export_path is None or not self.last_export_path.exists():
            return
        try:
            subprocess.Popen([sys.executable, "-m", "phystools.gui.fit_app", str(self.last_export_path)])
        except OSError as exc:
            messagebox.showerror("No se pudo iniciar FitLab", f"Abre FitLab y carga este archivo:\n{self.last_export_path}\n\nDetalle: {exc}", parent=self.root)

    def export_csv(self):
        if not all(p is not None for p in self.anchors) or not self.points:
            messagebox.showinfo("Exportar CSV", "Coloca las cuatro referencias y selecciona al menos un punto de datos.", parent=self.root)
            return
        try:
            values = [float(v.get()) for v in self.anchor_values]
        except ValueError:
            messagebox.showerror("Valores inválidos", "X1, X2, Y1 e Y2 deben ser números.", parent=self.root)
            return
        x1, x2, y1, y2 = values
        (px1, _), (px2, _), (_, py1), (_, py2) = self.anchors
        if abs(px1 - px2) < 1 or abs(py1 - py2) < 1:
            messagebox.showerror("Calibración inválida", "Las referencias X1/X2 y Y1/Y2 deben estar en posiciones distintas.", parent=self.root)
            return
        if self.x_scale.get() == "log" and (x1 <= 0 or x2 <= 0):
            messagebox.showerror("Calibración inválida", "Los valores X1 y X2 deben ser positivos para una escala logarítmica.", parent=self.root)
            return
        if self.y_scale.get() == "log" and (y1 <= 0 or y2 <= 0):
            messagebox.showerror("Calibración inválida", "Los valores Y1 y Y2 deben ser positivos para una escala logarítmica.", parent=self.root)
            return
        try:
            self._axis_fit("x")
            self._axis_fit("y")
        except (ValueError, np.linalg.LinAlgError) as exc:
            messagebox.showerror("Calibración inválida", str(exc), parent=self.root)
            return
        path = filedialog.asksaveasfilename(title="Guardar datos digitalizados", defaultextension=".csv", initialfile=(self.image_path.stem if self.image_path else "digitized") + ".csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        p = np.asarray(self.points)
        x = self._pixel_to_calibrated(p[:, 0], "x")
        y = self._pixel_to_calibrated(p[:, 1], "y")
        order = np.argsort(x)
        x_name = self.x_column_name.get().strip() or "x"
        y_name = self.y_column_name.get().strip() or "y"
        if self.x_unit.get().strip():
            x_name += f" ({self.x_unit.get().strip()})"
        if self.y_unit.get().strip():
            y_name += f" ({self.y_unit.get().strip()})"
        df = pd.DataFrame({x_name: x[order], y_name: y[order]})
        if self.include_sigma.get():
            try:
                sigma = float(self.sigma_value.get())
                if sigma < 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Incertidumbre inválida", "Introduce una incertidumbre constante no negativa.", parent=self.root)
                return
            df["sigma_y"] = sigma
        delimiter = "\t" if self.csv_delimiter.get() == "\\t" else self.csv_delimiter.get()
        df.to_csv(path, index=False, sep=delimiter, header=self.include_header.get())
        self.last_export_path = Path(path)
        self.status.set(f"CSV guardado: {path}")

    def close(self):
        """Release Matplotlib resources and explicitly stop the Tk event loop."""
        self.canvas.mpl_disconnect(self._button_press_cid)
        self.canvas.mpl_disconnect(self._motion_cid)
        self.canvas.mpl_disconnect(self._button_release_cid)
        self.canvas.mpl_disconnect(self._key_cid)
        plt.close(self.fig)
        self.root.quit()
        self.root.destroy()


def main():
    root = tk.Tk()
    DigitLab(root)
    root.mainloop()


if __name__ == "__main__":
    main()
