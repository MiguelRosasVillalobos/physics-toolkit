"""
Tkinter graphical interface for FitLab.
"""
from pathlib import Path
import json
from threading import Event, Thread
from queue import Queue, Empty
import tkinter as tk
from tkinter import (
    filedialog,
    messagebox,
    ttk,
)
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import (
    FigureCanvasTkAgg,
    NavigationToolbar2Tk,
)
from phystools.fit import (
    DEFAULT_PRESET,
    PRESET_MODELS,
    ParameterConfig,
    column_index_from_label,
    column_labels,
    fit_model,
    load_table,
    parse_model,
    prepare_xy,
    export_latex,
    export_mathematica,
    export_python,
)
from phystools.gui.theme import (
    PALETTE,
    available_mono_font,
    configure_theme,
)

# ============================================================
# Scrollable sidebar
# ============================================================

class ScrollableFrame(
    ttk.Frame
):
    """
    Scrollable vertical Tkinter frame.
    """

    def __init__(
        self,
        parent,
        width=410,
    ):
        super().__init__(
            parent,
            style="Sidebar.TFrame",
        )
        self.canvas = tk.Canvas(
            self,
            width=width,
            highlightthickness=0,
            background=PALETTE[
                "sidebar"
            ],
        )
        self.scrollbar = (
            ttk.Scrollbar(
                self,
                orient="vertical",
                command=(
                    self.canvas.yview
                ),
            )
        )
        self.inner = ttk.Frame(
            self.canvas,
            style="Sidebar.TFrame",
        )
        self.window_id = (
            self.canvas.create_window(
                (0, 0),
                window=self.inner,
                anchor="nw",
            )
        )
        self.inner.bind(
            "<Configure>",
            self._update_scrollregion,
        )
        self.canvas.bind(
            "<Configure>",
            self._resize_inner,
        )
        self.canvas.configure(
            yscrollcommand=(
                self.scrollbar.set
            )
        )
        self.canvas.pack(
            side=tk.LEFT,
            fill=tk.BOTH,
            expand=True,
        )
        self.scrollbar.pack(
            side=tk.RIGHT,
            fill=tk.Y,
        )

    def _update_scrollregion(
        self,
        event=None,
    ):
        self.canvas.configure(
            scrollregion=(
                self.canvas.bbox(
                    "all"
                )
            )
        )

    def _resize_inner(
        self,
        event,
    ):
        self.canvas.itemconfigure(
            self.window_id,
            width=event.width,
        )

# ============================================================
# Main application
# ============================================================

class CurveFitApp:
    """
    Main FitLab graphical interface.
    """

    def __init__(
        self,
        root,
    ):
        self.root = root

        # ----------------------------------------------------
        # Theme
        # ----------------------------------------------------

        configure_theme(
            self.root
        )

        # ----------------------------------------------------
        # Window
        # ----------------------------------------------------

        self.root.title(
            "FitLab — phystools"
        )
        self.root.geometry(
            "1380x860"
        )
        self.root.minsize(
            1100,
            680,
        )

        # Slightly improve scaling on high-DPI displays.
        try:
            self.root.tk.call(
                "tk",
                "scaling",
                1.1,
            )

        except Exception:
            pass

        # ----------------------------------------------------
        # Application state
        # ----------------------------------------------------

        self.data = None
        self.filename = None
        self.x = None
        self.y = None
        self.parsed_model = None
        self.parameter_rows = {}
        self.fit_result = None
        self.fit_job = None
        self._fit_thread = None
        self._fit_cancel_event = None
        self._fit_result_queue = Queue()
        self._closing = False
        self._setting_expression = (
            False
        )

        # ----------------------------------------------------
        # UI
        # ----------------------------------------------------

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        # ----------------------------------------------------
        # Keyboard shortcuts
        # ----------------------------------------------------

        self.root.bind(
            "<Control-o>",
            lambda event:
                self.load_file(),
        )
        self.root.bind(
            "<Control-Return>",
            lambda event:
                self.fit_data(),
        )

        # ----------------------------------------------------
        # Default model
        # ----------------------------------------------------

        self.model_choice.set(
            DEFAULT_PRESET
        )
        self._load_selected_preset()

    # ========================================================
    # UI
    # ========================================================

    def _build_ui(
        self
    ):
        self.root.columnconfigure(
            0,
            weight=0,
        )
        self.root.columnconfigure(
            1,
            weight=1,
        )
        self.root.rowconfigure(
            0,
            weight=0,
        )
        self.root.rowconfigure(
            1,
            weight=1,
        )

        # ====================================================
        # Header
        # ====================================================

        header = ttk.Frame(
            self.root,
            style="Header.TFrame",
            padding=(
                26,
                16,
            ),
        )
        header.grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="ew",
        )
        ttk.Frame(
            header,
            style="HeaderAccent.TFrame",
            height=4,
        ).grid(
            row=2,
            column=0,
            columnspan=2,
            sticky="ew",
            pady=(10, 0),
        )
        header.columnconfigure(
            0,
            weight=1,
        )
        brand = ttk.Frame(
            header,
            style="Header.TFrame",
        )
        brand.grid(
            row=0,
            column=0,
            sticky="w",
        )
        ttk.Label(
            brand,
            text="FitLab",
            style=(
                "HeaderTitle.TLabel"
            ),
        ).grid(
            row=0,
            column=0,
            sticky="w",
        )
        ttk.Label(
            brand,
            text=(
                "Curve fitting  •  "
                "symbolic models  •  "
                "reproducible analysis"
            ),
            style=(
                "HeaderSubtitle.TLabel"
            ),
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=(
                1,
                0,
            ),
        )
        ttk.Label(
            header,
            text="CURVE FITTING   /   PHYSTOOLS 0.1",
            style="HeaderPill.TLabel",
        ).grid(
            row=0,
            column=1,
            rowspan=2,
            sticky="e",
        )

        # ====================================================
        # Sidebar
        # ====================================================

        sidebar = ScrollableFrame(
            self.root,
            width=410,
        )
        sidebar.grid(
            row=1,
            column=0,
            sticky="nsew",
        )
        controls = sidebar.inner
        controls.columnconfigure(
            0,
            weight=1,
        )

        # ====================================================
        # Plot area
        # ====================================================

        plot_frame = ttk.Frame(
            self.root,
            style="App.TFrame",
            padding=(
                14,
                14,
                14,
                14,
            ),
        )
        plot_frame.grid(
            row=1,
            column=1,
            sticky="nsew",
        )
        plot_frame.rowconfigure(
            1,
            weight=1,
        )
        plot_frame.columnconfigure(
            0,
            weight=1,
        )

        # ====================================================
        # Sidebar components
        # ====================================================

        self._build_data_box(
            controls
        )
        self._build_scaling_box(
            controls
        )
        self._build_labels_box(
            controls
        )
        self._build_model_box(
            controls
        )
        self._build_parameter_box(
            controls
        )
        self._build_fit_box(
            controls
        )
        self._build_export_box(
            controls
        )
        self._build_results_box(
            controls
        )

        # ====================================================
        # Plot
        # ====================================================

        self._build_plot(
            plot_frame
        )

    # ========================================================
    # Data
    # ========================================================

    def _build_data_box(
        self,
        parent,
    ):
        box = ttk.LabelFrame(
            parent,
            text="Data",
            padding=10,
            style="Card.TLabelframe",
        )
        box.grid(
            row=0,
            column=0,
            sticky="ew",
            padx=12,
            pady=(
                12,
                5,
            ),
        )
        box.columnconfigure(
            0,
            weight=1,
        )

        # ----------------------------------------------------
        # Open file
        # ----------------------------------------------------

        ttk.Button(
            box,
            text="Open data file",
            command=self.load_file,
            style="Secondary.TButton",
        ).grid(
            row=0,
            column=0,
            sticky="ew",
        )

        # ----------------------------------------------------
        # File label
        # ----------------------------------------------------

        self.file_label = ttk.Label(
            box,
            text="No file loaded",
            wraplength=340,
            style="Muted.TLabel",
        )
        self.file_label.grid(
            row=1,
            column=0,
            sticky="w",
            pady=(
                7,
                10,
            ),
        )

        # ----------------------------------------------------
        # Columns
        # ----------------------------------------------------

        columns = ttk.Frame(
            box,
            style="Surface.TFrame",
        )
        columns.grid(
            row=2,
            column=0,
            sticky="ew",
        )
        columns.columnconfigure(
            1,
            weight=1,
        )
        ttk.Label(
            columns,
            text="X column",
        ).grid(
            row=0,
            column=0,
            sticky="w",
        )
        self.x_column = (
            tk.StringVar()
        )
        self.x_combo = (
            ttk.Combobox(
                columns,
                textvariable=(
                    self.x_column
                ),
                state="readonly",
                width=18,
            )
        )
        self.x_combo.grid(
            row=0,
            column=1,
            sticky="ew",
            padx=(
                8,
                0,
            ),
        )
        ttk.Label(
            columns,
            text="Y column",
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=(
                7,
                0,
            ),
        )
        self.y_column = (
            tk.StringVar()
        )
        self.y_combo = (
            ttk.Combobox(
                columns,
                textvariable=(
                    self.y_column
                ),
                state="readonly",
                width=18,
            )
        )
        self.y_combo.grid(
            row=1,
            column=1,
            sticky="ew",
            padx=(
                8,
                0,
            ),
            pady=(
                7,
                0,
            ),
        )
        self.x_combo.bind(
            "<<ComboboxSelected>>",
            self.schedule_fit,
        )
        self.y_combo.bind(
            "<<ComboboxSelected>>",
            self.schedule_fit,
        )

    # ========================================================
    # Scaling
    # ========================================================

    def _build_scaling_box(
        self,
        parent,
    ):
        box = ttk.LabelFrame(
            parent,
            text="Unit scaling",
            padding=10,
            style="Card.TLabelframe",
        )
        box.grid(
            row=1,
            column=0,
            sticky="ew",
            padx=12,
            pady=5,
        )
        box.columnconfigure(
            1,
            weight=1,
        )
        self.x_scale = (
            tk.StringVar(
                value="1.0"
            )
        )
        self.y_scale = (
            tk.StringVar(
                value="1.0"
            )
        )
        ttk.Label(
            box,
            text="X scale",
        ).grid(
            row=0,
            column=0,
            sticky="w",
        )
        ttk.Entry(
            box,
            textvariable=(
                self.x_scale
            ),
        ).grid(
            row=0,
            column=1,
            sticky="ew",
            padx=(
                8,
                0,
            ),
        )
        ttk.Label(
            box,
            text="Y scale",
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=(
                7,
                0,
            ),
        )
        ttk.Entry(
            box,
            textvariable=(
                self.y_scale
            ),
        ).grid(
            row=1,
            column=1,
            sticky="ew",
            padx=(
                8,
                0,
            ),
            pady=(
                7,
                0,
            ),
        )
        self.x_scale.trace_add(
            "write",
            lambda *_:
                self.schedule_fit(),
        )
        self.y_scale.trace_add(
            "write",
            lambda *_:
                self.schedule_fit(),
        )

    # ========================================================
    # Plot labels
    # ========================================================

    def _build_labels_box(
        self,
        parent,
    ):
        box = ttk.LabelFrame(
            parent,
            text="Plot labels",
            padding=10,
            style="Card.TLabelframe",
        )
        box.grid(
            row=2,
            column=0,
            sticky="ew",
            padx=12,
            pady=5,
        )
        box.columnconfigure(
            1,
            weight=1,
        )
        self.x_label = (
            tk.StringVar(
                value="x"
            )
        )
        self.y_label = (
            tk.StringVar(
                value="f(x)"
            )
        )
        self.plot_title = (
            tk.StringVar(
                value="Curve fit"
            )
        )
        entries = (
            (
                "X label",
                self.x_label,
            ),
            (
                "Y label",
                self.y_label,
            ),
            (
                "Title",
                self.plot_title,
            ),
        )
        for row, (
            label,
            variable,
        ) in enumerate(entries):
            ttk.Label(
                box,
                text=label,
            ).grid(
                row=row,
                column=0,
                sticky="w",
                pady=(
                    7 if row else 0,
                    0,
                ),
            )
            ttk.Entry(
                box,
                textvariable=variable,
            ).grid(
                row=row,
                column=1,
                sticky="ew",
                padx=(
                    8,
                    0,
                ),
                pady=(
                    7 if row else 0,
                    0,
                ),
            )

        self.x_label.trace_add(
            "write",
            lambda *_:
                self.update_plot_labels(),
        )
        self.y_label.trace_add(
            "write",
            lambda *_:
                self.update_plot_labels(),
        )
        self.plot_title.trace_add(
            "write",
            lambda *_:
                self.update_plot_labels(),
        )

    # ========================================================
    # Model
    # ========================================================

    def _build_model_box(
        self,
        parent,
    ):
        box = ttk.LabelFrame(
            parent,
            text="Model",
            padding=10,
            style="Card.TLabelframe",
        )
        box.grid(
            row=3,
            column=0,
            sticky="ew",
            padx=12,
            pady=5,
        )
        box.columnconfigure(
            0,
            weight=1,
        )
        self.model_choice = (
            tk.StringVar()
        )
        self.model_combo = (
            ttk.Combobox(
                box,
                textvariable=(
                    self.model_choice
                ),
                values=list(
                    PRESET_MODELS.keys()
                ),
                state="readonly",
            )
        )
        self.model_combo.grid(
            row=0,
            column=0,
            sticky="ew",
        )
        self.model_combo.bind(
            "<<ComboboxSelected>>",
            self._on_model_selected,
        )
        ttk.Label(
            box,
            text=(
                "Expression "
                "(use ** for powers)"
            ),
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=(
                9,
                4,
            ),
        )
        self.expression_text = (
            tk.Text(
                box,
                height=4,
                wrap="word",
                font=(
                    available_mono_font(self.root),
                    9,
                ),
                background="#ffffff",
                foreground=(
                    PALETTE["text"]
                ),
                insertbackground=(
                    PALETTE["text"]
                ),
                selectbackground=(
                    PALETTE["accent_soft"]
                ),
                selectforeground=(
                    PALETTE["text"]
                ),
                relief="solid",
                borderwidth=1,
                padx=8,
                pady=7,
            )
        )
        self.expression_text.grid(
            row=2,
            column=0,
            sticky="ew",
        )
        self.expression_text.bind(
            "<KeyRelease>",
            self._on_expression_edited,
        )
        ttk.Button(
            box,
            text="Apply model",
            command=self.apply_model,
            style="Secondary.TButton",
        ).grid(
            row=3,
            column=0,
            sticky="ew",
            pady=(
                8,
                0,
            ),
        )
        self.model_status = ttk.Label(
            box,
            text="",
            style="Status.TLabel",
            wraplength=340,
        )
        self.model_status.grid(
            row=4,
            column=0,
            sticky="w",
            pady=(
                7,
                0,
            ),
        )

    # ========================================================
    # Parameters
    # ========================================================

    def _build_parameter_box(
        self,
        parent,
    ):
        self.parameters_box = (
            ttk.LabelFrame(
                parent,
                text="Parameters",
                padding=10,
                style=(
                    "Card.TLabelframe"
                ),
            )
        )
        self.parameters_box.grid(
            row=4,
            column=0,
            sticky="ew",
            padx=12,
            pady=5,
        )

    # ========================================================
    # Fit controls
    # ========================================================

    def _build_fit_box(self,parent,):
        box = ttk.LabelFrame(
            parent,
            text="Fit",
            padding=10,
            style="Card.TLabelframe",
        )
        box.grid(
            row=5,
            column=0,
            sticky="ew",
            padx=12,
            pady=5,
        )
        box.columnconfigure(
            0,
            weight=1,
        )
        ttk.Button(
            box,
            text="Run fit",
            command=self.fit_data,
            style="Primary.TButton",
        ).grid(
            row=0,
            column=0,
            sticky="ew",
        )
        self.auto_fit = (
            tk.BooleanVar(
                value=True
            )
        )
        ttk.Checkbutton(
            box,
            text=(
                "Automatic refit "
                "after changes"
            ),
            variable=self.auto_fit,
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=(
                8,
                0,
            ),
        )
        ttk.Label(
            box,
            text=(
                "Ctrl + Enter runs the fit"
            ),
            style="Muted.TLabel",
        ).grid(
            row=2,
            column=0,
            sticky="w",
            pady=(
                5,
                0,
            ),
        )
    # ========================================================
    # Export
    # ========================================================

    def _build_export_box(
        self,
        parent,
    ):
        box = ttk.LabelFrame(
            parent,
            text="Export",
            padding=10,
            style="Card.TLabelframe",
        )
        box.grid(
            row=6,
            column=0,
            sticky="ew",
            padx=12,
            pady=5,
        )
        box.columnconfigure(
            1,
            weight=1,
        )

        # ----------------------------------------------------
        # Function name
        # ----------------------------------------------------

        self.export_function_name = tk.StringVar(
            value="F"
        )
        ttk.Label(
            box,
            text="Function",
        ).grid(
            row=0,
            column=0,
            sticky="w",
        )
        ttk.Entry(
            box,
            textvariable=self.export_function_name,
        ).grid(
            row=0,
            column=1,
            sticky="ew",
            padx=(8, 0),
        )

        # ----------------------------------------------------
        # Variable name
        # ----------------------------------------------------

        self.export_variable_name = tk.StringVar(
            value="x"
        )
        ttk.Label(
            box,
            text="Variable",
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=(7, 0),
        )
        ttk.Entry(
            box,
            textvariable=self.export_variable_name,
        ).grid(
            row=1,
            column=1,
            sticky="ew",
            padx=(8, 0),
            pady=(7, 0),
        )

        # ----------------------------------------------------
        # Buttons
        # ----------------------------------------------------

        buttons = ttk.Frame(
            box,
            style="Surface.TFrame",
        )
        buttons.grid(
            row=2,
            column=0,
            columnspan=2,
            sticky="ew",
            pady=(10, 0),
        )
        buttons.columnconfigure(
            0,
            weight=1,
        )
        buttons.columnconfigure(
            1,
            weight=1,
        )
        ttk.Button(
            buttons,
            text="Python",
            command=self.export_python_file,
            style="Secondary.TButton",
        ).grid(
            row=0,
            column=0,
            sticky="ew",
            padx=(0, 3),
        )
        ttk.Button(
            buttons,
            text="Mathematica",
            command=self.export_mathematica_file,
            style="Secondary.TButton",
        ).grid(
            row=0,
            column=1,
            sticky="ew",
            padx=(3, 0),
        )
        ttk.Button(
            buttons,
            text="LaTeX",
            command=self.export_latex_file,
            style="Secondary.TButton",
        ).grid(
            row=1,
            column=0,
            sticky="ew",
            padx=(0, 3),
            pady=(6, 0),
        )
        ttk.Button(
            buttons,
            text="PlotLab function",
            command=self.export_plotlab_function,
            style="Accent.TButton",
        ).grid(
            row=1,
            column=1,
            sticky="ew",
            padx=(3, 0),
            pady=(6, 0),
        )
        ttk.Button(
            buttons,
            text="Export all",
            command=self.export_all_files,
            style="Secondary.TButton",
        ).grid(
            row=2,
            column=0,
            columnspan=2,
            sticky="ew",
            pady=(6, 0),
        )

    # ========================================================
    # Export helpers
    # ========================================================

    def _check_export_ready(
        self,
    ):
        if self.fit_result is None:
            messagebox.showwarning(
                "No fit available",
                "Run a successful fit before exporting.",
            )
            return False

        return True

    def _get_export_names(
        self,
    ):
        function_name = (
            self.export_function_name
            .get()
            .strip()
        )
        variable_name = (
            self.export_variable_name
            .get()
            .strip()
        )
        if not function_name:
            function_name = "F"

        if not variable_name:
            variable_name = "x"

        return (
            function_name,
            variable_name,
        )

    @staticmethod
    def _write_text_file(
        filename,
        text,
    ):
        with open(
            filename,
            "w",
            encoding="utf-8",
        ) as file:
            file.write(
                text
            )

    # ========================================================
    # Generic single-format exporter
    # ========================================================

    def _export_single_file(
        self,
        exporter,
        title,
        extension,
        filetypes,
        success_message,
    ):
        if not self._check_export_ready():
            return

        (
            function_name,
            variable_name,
        ) = self._get_export_names()
        filename = filedialog.asksaveasfilename(
            title=title,
            defaultextension=extension,
            initialfile=(
                f"{function_name}{extension}"
            ),
            filetypes=filetypes,
        )
        if not filename:
            return

        try:
            text = exporter(
                self.fit_result,
                function_name=function_name,
                variable_name=variable_name,
            )
            self._write_text_file(
                filename,
                text,
            )
            self._set_status(
                success_message,
                "success",
            )

        except Exception as exc:
            messagebox.showerror(
                "Export error",
                str(exc),
            )

    # ========================================================
    # Python
    # ========================================================

    def export_python_file(
        self,
    ):
        self._export_single_file(
            exporter=export_python,
            title="Export Python fit",
            extension=".py",
            filetypes=[
                (
                    "Python",
                    "*.py",
                ),
                (
                    "All files",
                    "*.*",
                ),
            ],
            success_message=(
                "Python fit exported"
            ),
        )

    # ========================================================
    # Mathematica
    # ========================================================

    def export_mathematica_file(
        self,
    ):
        self._export_single_file(
            exporter=export_mathematica,
            title="Export Mathematica fit",
            extension=".wl",
            filetypes=[
                (
                    "Wolfram Language",
                    "*.wl",
                ),
                (
                    "Mathematica package",
                    "*.m",
                ),
                (
                    "All files",
                    "*.*",
                ),
            ],
            success_message=(
                "Mathematica fit exported"
            ),
        )

    # ========================================================
    # LaTeX
    # ========================================================

    def export_latex_file(
        self,
    ):
        self._export_single_file(
            exporter=export_latex,
            title="Export LaTeX fit",
            extension=".tex",
            filetypes=[
                (
                    "LaTeX",
                    "*.tex",
                ),
                (
                    "All files",
                    "*.*",
                ),
            ],
            success_message=(
                "LaTeX fit exported"
            ),
        )

    def export_plotlab_function(self):
        """Save the fitted expression in PlotLab's portable function format."""
        if not self._check_export_ready():
            return
        function_name, _variable_name = self._get_export_names()
        filename = filedialog.asksaveasfilename(
            title="Save function for PlotLab",
            defaultextension=".phfunc",
            initialfile=f"{function_name}.phfunc",
            filetypes=[("PlotLab function", "*.phfunc"), ("JSON", "*.json")],
        )
        if not filename:
            return
        try:
            xmin, xmax = float(np.min(self.x)), float(np.max(self.x))
            if not np.isfinite([xmin, xmax]).all() or xmin >= xmax:
                raise ValueError("The fitted data must span a finite x interval.")
            function = {
                "expression": str(self.fit_result.model.expression),
                "parameters": {
                    name: float(value)
                    for name, value in self.fit_result.parameters.items()
                },
                "xmin": xmin,
                "xmax": xmax,
                "samples": 1200,
                "description": "FitLab fitted function",
            }
            payload = {
                "format": "phystools-function",
                "version": 1,
                "name": function_name,
                "function": function,
            }
            with open(filename, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, indent=2, ensure_ascii=False, allow_nan=False)
            self._set_status("PlotLab function saved", "success")
        except Exception as exc:
            messagebox.showerror("Could not save PlotLab function", str(exc))

    # ========================================================
    # Export all
    # ========================================================

    def export_all_files(
        self,
    ):
        if not self._check_export_ready():
            return

        directory = filedialog.askdirectory(
            title="Select export directory"
        )
        if not directory:
            return

        (
            function_name,
            variable_name,
        ) = self._get_export_names()
        try:
            python_text = export_python(
                self.fit_result,
                function_name=function_name,
                variable_name=variable_name,
            )
            mathematica_text = export_mathematica(
                self.fit_result,
                function_name=function_name,
                variable_name=variable_name,
            )
            latex_text = export_latex(
                self.fit_result,
                function_name=function_name,
                variable_name=variable_name,
            )
            base = Path(
                directory
            )
            self._write_text_file(
                base / f"{function_name}.py",
                python_text,
            )
            self._write_text_file(
                base / f"{function_name}.wl",
                mathematica_text,
            )
            self._write_text_file(
                base / f"{function_name}.tex",
                latex_text,
            )
            self._set_status(
                "All fit formats exported",
                "success",
            )
            messagebox.showinfo(
                "Export complete",
                (
                    "Fit exported as:\n\n"
                    f"{function_name}.py\n"
                    f"{function_name}.wl\n"
                    f"{function_name}.tex"
                ),
            )

        except Exception as exc:
            messagebox.showerror(
                "Export error",
                str(exc),
            )
    # ========================================================
    # Results
    # ========================================================

    def _build_results_box(
        self,
        parent,
    ):
        box = ttk.LabelFrame(
            parent,
            text="Fit results",
            padding=10,
            style="Card.TLabelframe",
        )
        box.grid(
            row=7,
            column=0,
            sticky="ew",
            padx=12,
            pady=(
                5,
                12,
            ),
        )
        box.columnconfigure(
            0,
            weight=1,
        )
        self.result_text = tk.Text(
            box,
            width=42,
            height=20,
            font=(
                available_mono_font(self.root),
                9,
            ),
            background=(
                PALETTE[
                    "results_bg"
                ]
            ),
            foreground=(
                PALETTE[
                    "results_fg"
                ]
            ),
            insertbackground="#ffffff",
            selectbackground=(
                PALETTE["accent"]
            ),
            selectforeground="#ffffff",
            relief="flat",
            borderwidth=0,
            padx=12,
            pady=10,
        )
        self.result_text.grid(
            row=0,
            column=0,
            sticky="ew",
        )

    # ========================================================
    # Plot
    # ========================================================

    def _build_plot(
        self,
        plot_frame,
    ):

        # ----------------------------------------------------
        # Plot header
        # ----------------------------------------------------

        plot_header = ttk.Frame(
            plot_frame,
            style="Surface.TFrame",
            padding=(
                14,
                10,
            ),
        )
        plot_header.grid(
            row=0,
            column=0,
            sticky="ew",
            pady=(
                0,
                8,
            ),
        )
        plot_header.columnconfigure(
            0,
            weight=1,
        )
        ttk.Label(
            plot_header,
            text="Fit preview",
            style="PlotTitle.TLabel",
        ).grid(
            row=0,
            column=0,
            sticky="w",
        )
        self.plot_info = ttk.Label(
            plot_header,
            text="No data loaded",
            style="Muted.TLabel",
        )
        self.plot_info.grid(
            row=0,
            column=1,
            sticky="e",
        )

        # ----------------------------------------------------
        # Figure
        # ----------------------------------------------------

        self.figure, self.ax = (
            plt.subplots(
                figsize=(
                    8.5,
                    6.5,
                ),
                facecolor=(
                    PALETTE[
                        "surface"
                    ]
                ),
            )
        )
        self.figure.patch.set_facecolor(
            PALETTE["surface"]
        )
        self._style_axes()
        self.ax.set_xlabel(
            "x"
        )
        self.ax.set_ylabel(
            "f(x)"
        )
        self.ax.set_title(
            "Curve fit"
        )

        # ----------------------------------------------------
        # Canvas
        # ----------------------------------------------------

        self.canvas = (
            FigureCanvasTkAgg(
                self.figure,
                master=plot_frame,
            )
        )
        canvas_widget = (
            self.canvas
            .get_tk_widget()
        )
        canvas_widget.grid(
            row=1,
            column=0,
            sticky="nsew",
        )
        canvas_widget.configure(
            highlightthickness=0
        )

        # ----------------------------------------------------
        # Toolbar
        # ----------------------------------------------------

        toolbar_frame = tk.Frame(
            plot_frame,
            background=(
                PALETTE["surface"]
            ),
        )
        toolbar_frame.grid(
            row=2,
            column=0,
            sticky="ew",
            pady=(
                6,
                0,
            ),
        )
        toolbar = (
            NavigationToolbar2Tk(
                self.canvas,
                toolbar_frame,
            )
        )
        toolbar.update()

        # Try to visually integrate the Matplotlib toolbar.
        try:
            toolbar.configure(
                background=(
                    PALETTE["surface"]
                )
            )
            for child in (
                toolbar.winfo_children()
            ):
                try:
                    child.configure(
                        background=(
                            PALETTE[
                                "surface"
                            ]
                        )
                    )

                except Exception:
                    pass

        except Exception:
            pass

        self.figure.tight_layout(
            pad=2.0
        )
        self.canvas.draw_idle()

    def _style_axes(
        self
    ):
        self.ax.set_facecolor(
            PALETTE["plot_bg"]
        )

        # ----------------------------------------------------
        # Spines
        # ----------------------------------------------------

        for spine in (
            self.ax.spines.values()
        ):
            spine.set_color(
                PALETTE["border"]
            )
            spine.set_linewidth(
                0.9
            )

        # ----------------------------------------------------
        # Ticks
        # ----------------------------------------------------

        self.ax.tick_params(
            axis="both",
            colors=(
                PALETTE["muted"]
            ),
            labelsize=10,
            direction="in",
            top=True,
            right=True,
        )

        # ----------------------------------------------------
        # Labels
        # ----------------------------------------------------

        self.ax.xaxis.label.set_color(
            PALETTE["text"]
        )
        self.ax.yaxis.label.set_color(
            PALETTE["text"]
        )
        self.ax.title.set_color(
            PALETTE["text"]
        )

        # ----------------------------------------------------
        # Grid
        # ----------------------------------------------------

        self.ax.grid(
            True,
            color=(
                PALETTE[
                    "plot_grid"
                ]
            ),
            linewidth=0.8,
            alpha=0.7,
        )

    # ========================================================
    # Status
    # ========================================================

    def _set_status(
        self,
        text,
        kind="normal",
    ):
        styles = {
            "normal":
                "Status.TLabel",

            "success":
                "Status.Success.TLabel",

            "warning":
                "Status.Warning.TLabel",

            "error":
                "Status.Error.TLabel",
        }
        self.model_status.configure(
            text=text,
            style=styles.get(
                kind,
                "Status.TLabel",
            ),
        )

    # ========================================================
    # File handling
    # ========================================================

    def load_file(
        self,
        filename=None,
    ):
        if filename is None:
            filename = (
                filedialog.askopenfilename(
                    title=(
                        "Select data file"
                    ),
                    filetypes=[
                        (
                            "CSV files",
                            "*.csv",
                        ),
                        (
                            "text files",
                            "*.txt",
                        ),
                        (
                            "data files",
                            "*.dat",
                        ),
                        (
                            "all files",
                            "*.*",
                        ),
                    ],
                )
            )
        if not filename:
            return

        try:
            data = load_table(
                filename,
                detect_header=True,
            )

        except Exception as exc:
            messagebox.showerror(
                "Error loading file",
                str(exc),
            )
            return

        self.data = data
        self.filename = filename

        # Display only the file name rather than the entire path.
        self.file_label.configure(
            text=(
                Path(filename).name
            )
        )
        names = column_labels(
            data,
            include_index=True,
        )
        self.x_combo[
            "values"
        ] = names
        self.y_combo[
            "values"
        ] = names
        self.x_column.set(
            names[0]
        )
        self.y_column.set(
            names[1]
        )
        self.plot_info.configure(
            text=(
                f"{len(data)} rows loaded"
            )
        )
        self.schedule_fit(
            force=True
        )

    def _get_scaled_data(
        self
    ):
        if self.data is None:
            raise ValueError(
                "No data file loaded."
            )

        x_index = (
            column_index_from_label(
                self.x_column.get()
            )
        )
        y_index = (
            column_index_from_label(
                self.y_column.get()
            )
        )
        return prepare_xy(
            self.data,
            x_column=x_index,
            y_column=y_index,
            x_scale=float(
                self.x_scale.get()
            ),
            y_scale=float(
                self.y_scale.get()
            ),
        )

    # ========================================================
    # Model handling
    # ========================================================

    def _on_model_selected(
        self,
        event=None,
    ):
        self._load_selected_preset()

    def _load_selected_preset(
        self
    ):
        name = (
            self.model_choice.get()
        )
        preset = (
            PRESET_MODELS[
                name
            ]
        )
        self._setting_expression = (
            True
        )
        self.expression_text.delete(
            "1.0",
            tk.END,
        )
        self.expression_text.insert(
            "1.0",
            preset["expression"],
        )
        self._setting_expression = (
            False
        )
        self.apply_model(
            use_preset_defaults=True
        )

    def _on_expression_edited(
        self,
        event=None,
    ):
        if self._setting_expression:
            return

        if (
            self.model_choice.get()
            != "custom"
        ):
            self.model_choice.set(
                "custom"
            )

        self._set_status(
            (
                "Expression changed — "
                "apply the model"
            ),
            "warning",
        )

    def apply_model(
        self,
        use_preset_defaults=False,
    ):
        expression_string = (
            self.expression_text
            .get(
                "1.0",
                tk.END,
            )
            .strip()
        )
        old_values = (
            self
            ._collect_parameter_state()
        )
        try:
            parsed_model = (
                parse_model(
                    expression_string
                )
            )

        except ValueError as exc:
            self._set_status(
                str(exc),
                "error",
            )
            return

        self.parsed_model = (
            parsed_model
        )
        defaults = {}
        if use_preset_defaults:
            defaults = (
                PRESET_MODELS[
                    self
                    .model_choice
                    .get()
                ]
                .get(
                    "defaults",
                    {},
                )
            )

        self._build_parameter_table(
            old_values,
            defaults,
        )
        if (
            parsed_model.parameter_names
        ):
            names = ", ".join(
                parsed_model
                .parameter_names
            )
            self._set_status(
                f"Parameters: {names}",
                "normal",
            )

        else:
            self._set_status(
                (
                    "Model has no "
                    "free parameters"
                ),
                "normal",
            )

        self.schedule_fit(
            force=True
        )

    # ========================================================
    # Parameter table
    # ========================================================

    def _build_parameter_table(
        self,
        old_values,
        defaults,
    ):
        for widget in (
            self.parameters_box
            .winfo_children()
        ):
            widget.destroy()

        headers = (
            "parameter",
            "initial/value",
            "fixed",
            "min",
            "max",
        )
        for column, text in (
            enumerate(headers)
        ):
            ttk.Label(
                self.parameters_box,
                text=text,
                font=(
                    "TkDefaultFont",
                    9,
                    "bold",
                ),
            ).grid(
                row=0,
                column=column,
                padx=3,
                pady=(
                    0,
                    6,
                ),
                sticky="w",
            )

        self.parameter_rows = {}
        if self.parsed_model is None:
            return

        for row_index, name in (
            enumerate(
                self.parsed_model
                .parameter_names,
                start=1,
            )
        ):

            # -----------------------------------------------
            # Recover previous state
            # -----------------------------------------------

            if name in old_values:
                state = (
                    old_values[
                        name
                    ]
                )

            # -----------------------------------------------
            # Preset defaults
            # -----------------------------------------------

            elif name in defaults:
                (
                    value,
                    lower,
                    upper,
                    fixed,
                ) = defaults[name]
                state = {
                    "value":
                        str(value),

                    "lower":
                        str(lower),

                    "upper":
                        str(upper),

                    "fixed":
                        bool(fixed),
                }

            # -----------------------------------------------
            # Generic defaults
            # -----------------------------------------------

            else:
                state = {
                    "value":
                        "1.0",

                    "lower":
                        "",

                    "upper":
                        "",

                    "fixed":
                        False,
                }

            value_var = tk.StringVar(
                value=state[
                    "value"
                ]
            )
            fixed_var = (
                tk.BooleanVar(
                    value=state[
                        "fixed"
                    ]
                )
            )
            lower_var = tk.StringVar(
                value=state[
                    "lower"
                ]
            )
            upper_var = tk.StringVar(
                value=state[
                    "upper"
                ]
            )

            # -----------------------------------------------
            # Parameter name
            # -----------------------------------------------

            ttk.Label(
                self.parameters_box,
                text=name,
            ).grid(
                row=row_index,
                column=0,
                padx=3,
                pady=3,
                sticky="w",
            )

            # -----------------------------------------------
            # Initial value
            # -----------------------------------------------

            ttk.Entry(
                self.parameters_box,
                textvariable=value_var,
                width=11,
            ).grid(
                row=row_index,
                column=1,
                padx=3,
                pady=3,
            )

            # -----------------------------------------------
            # Fixed
            # -----------------------------------------------

            ttk.Checkbutton(
                self.parameters_box,
                variable=fixed_var,
                command=(
                    self.schedule_fit
                ),
            ).grid(
                row=row_index,
                column=2,
                padx=3,
                pady=3,
            )

            # -----------------------------------------------
            # Lower bound
            # -----------------------------------------------

            ttk.Entry(
                self.parameters_box,
                textvariable=lower_var,
                width=9,
            ).grid(
                row=row_index,
                column=3,
                padx=3,
                pady=3,
            )

            # -----------------------------------------------
            # Upper bound
            # -----------------------------------------------

            ttk.Entry(
                self.parameters_box,
                textvariable=upper_var,
                width=9,
            ).grid(
                row=row_index,
                column=4,
                padx=3,
                pady=3,
            )

            # -----------------------------------------------
            # Automatic fitting
            # -----------------------------------------------

            value_var.trace_add(
                "write",
                lambda *_:
                    self.schedule_fit(),
            )
            lower_var.trace_add(
                "write",
                lambda *_:
                    self.schedule_fit(),
            )
            upper_var.trace_add(
                "write",
                lambda *_:
                    self.schedule_fit(),
            )
            self.parameter_rows[
                name
            ] = {
                "value_var":
                    value_var,

                "fixed_var":
                    fixed_var,

                "lower_var":
                    lower_var,

                "upper_var":
                    upper_var,
            }

    def _collect_parameter_state(
        self
    ):
        state = {}
        for name, row in (
            self.parameter_rows.items()
        ):
            state[name] = {
                "value":
                    row[
                        "value_var"
                    ].get(),

                "fixed":
                    bool(
                        row[
                            "fixed_var"
                        ].get()
                    ),

                "lower":
                    row[
                        "lower_var"
                    ].get(),

                "upper":
                    row[
                        "upper_var"
                    ].get(),
            }

        return state

    @staticmethod
    def _parse_bound(
        text,
        lower=True,
    ):
        text = text.strip()
        if text == "":
            if lower:
                return -np.inf

            return np.inf

        return float(text)

    def _read_parameter_configuration(
        self
    ):
        configuration = {}
        if self.parsed_model is None:
            return configuration

        for name in (
            self.parsed_model
            .parameter_names
        ):
            row = (
                self.parameter_rows[
                    name
                ]
            )
            value = float(
                row[
                    "value_var"
                ].get()
            )
            fixed = bool(
                row[
                    "fixed_var"
                ].get()
            )
            lower = (
                self._parse_bound(
                    row[
                        "lower_var"
                    ].get(),
                    lower=True,
                )
            )
            upper = (
                self._parse_bound(
                    row[
                        "upper_var"
                    ].get(),
                    lower=False,
                )
            )
            configuration[
                name
            ] = ParameterConfig(
                value=value,
                fixed=fixed,
                lower=lower,
                upper=upper,
            )

        return configuration

    # ========================================================
    # Fit scheduling
    # ========================================================

    def schedule_fit(
        self,
        event=None,
        force=False,
    ):
        if (
            not force
            and not self.auto_fit.get()
        ):
            return

        if self.fit_job is not None:
            try:
                self.root.after_cancel(
                    self.fit_job
                )

            except Exception:
                pass

        self.fit_job = (
            self.root.after(
                350,
                self.fit_data,
            )
        )

    # ========================================================
    # Fit
    # ========================================================

    def fit_data(
        self
    ):
        self.fit_job = None
        if (
            self.data is None
            or self.parsed_model
            is None
        ):
            return

        if self._fit_thread is not None and self._fit_thread.is_alive():
            self._fit_cancel_event.set()

        try:
            x, y = (
                self._get_scaled_data()
            )
            parameter_config = (
                self
                ._read_parameter_configuration()
            )
            model = self.parsed_model
            cancel_event = Event()
            self._fit_cancel_event = cancel_event
            self._set_status("Fitting…", "warning")

            def run_fit():
                try:
                    result = fit_model(
                        x=x,
                        y=y,
                        model=model,
                        parameters=parameter_config,
                        cancel_event=cancel_event,
                    )
                    self._fit_result_queue.put(("success", result, x, y))
                except InterruptedError:
                    self._fit_result_queue.put(("cancelled", None, None, None))
                except Exception as exc:
                    self._fit_result_queue.put(("error", exc, None, None))

            self._fit_thread = Thread(target=run_fit, daemon=True)
            self._fit_thread.start()
            self.root.after(50, self._poll_fit_result)

        except ValueError as exc:
            if not self.auto_fit.get():
                messagebox.showerror(
                    "Fit error",
                    str(exc),
                )

            else:
                self._set_status(
                    (
                        "Fit pending/error: "
                        f"{exc}"
                    ),
                    "warning",
                )

        except Exception as exc:
            self.result_text.delete("1.0", tk.END)
            self.result_text.insert(tk.END, f"FIT FAILED\n\n{exc}")
            self._set_status(f"Fit failed: {exc}", "error")

    def _poll_fit_result(self):
        if self._closing:
            return
        try:
            status, payload, x, y = self._fit_result_queue.get_nowait()
        except Empty:
            self.root.after(50, self._poll_fit_result)
            return
        self._fit_thread = None
        if status == "cancelled":
            self._set_status("Fit cancelled", "warning")
        elif status == "success":
            self.x, self.y = x, y
            self.fit_result = payload
            self._display_results(payload)
            self._update_plot(payload)
            self._set_status("Fit successful", "success")
        else:
            self.result_text.delete("1.0", tk.END)
            self.result_text.insert(tk.END, f"FIT FAILED\n\n{payload}")
            self._set_status(f"Fit failed: {payload}", "error")

    def close(self):
        self._closing = True
        if self.fit_job is not None:
            try:
                self.root.after_cancel(self.fit_job)
            except Exception:
                pass
        if self._fit_cancel_event is not None:
            self._fit_cancel_event.set()
        plt.close("all")
        self.root.destroy()

    # ========================================================
    # Results
    # ========================================================

    def _display_results(self,result,):
        self.result_text.delete(
            "1.0",
            tk.END,
        )
        text = (
            result.summary_text(
                x_scale=float(
                    self.x_scale.get()
                ),
                y_scale=float(
                    self.y_scale.get()
                ),
            )
        )
        self.result_text.insert(
            "1.0",
            text,
        )

# ========================================================
# Export helpers
# ========================================================

        def _check_export_ready(
            self
        ):
            if self.fit_result is None:
                messagebox.showwarning(
                    "No fit available",
                    (
                        "Run a successful fit "
                        "before exporting."
                    ),
                )
                return False

            return True

        def _get_export_names(
            self
        ):
            function_name = (
                self.export_function_name
                .get()
                .strip()
            )
            variable_name = (
                self.export_variable_name
                .get()
                .strip()
            )
            if not function_name:
                function_name = "F"

            if not variable_name:
                variable_name = "x"

            return (
                function_name,
                variable_name,
            )

        @staticmethod
        def _write_text_file(
            filename,
            text,
        ):
            with open(
                filename,
                "w",
                encoding="utf-8",
            ) as file:
                file.write(
                    text
                )

# ========================================================
# Python export
# ========================================================

        def export_python_file(
            self
        ):
            if not self._check_export_ready():
                return

            (
                function_name,
                variable_name,
            ) = self._get_export_names()
            filename = (
                filedialog.asksaveasfilename(
                    title="Export Python fit",
                    defaultextension=".py",
                    initialfile=(
                        f"{function_name}.py"
                    ),
                    filetypes=[
                        (
                            "Python",
                            "*.py",
                        ),
                        (
                            "All files",
                            "*.*",
                        ),
                    ],
                )
            )
            if not filename:
                return

            try:
                text = export_python(
                    self.fit_result,
                    function_name=(
                        function_name
                    ),
                    variable_name=(
                        variable_name
                    ),
                )
                self._write_text_file(
                    filename,
                    text,
                )
                self._set_status(
                    "Python fit exported",
                    "success",
                )

            except Exception as exc:
                messagebox.showerror(
                    "Export error",
                    str(exc),
                )

# ========================================================
# Mathematica export
# ========================================================

        def export_mathematica_file(
            self
        ):
            if not self._check_export_ready():
                return

            (
                function_name,
                variable_name,
            ) = self._get_export_names()
            filename = (
                filedialog.asksaveasfilename(
                    title=(
                        "Export Mathematica fit"
                    ),
                    defaultextension=".wl",
                    initialfile=(
                        f"{function_name}.wl"
                    ),
                    filetypes=[
                        (
                            "Wolfram Language",
                            "*.wl",
                        ),
                        (
                            "Mathematica package",
                            "*.m",
                        ),
                        (
                            "All files",
                            "*.*",
                        ),
                    ],
                )
            )
            if not filename:
                return

            try:
                text = export_mathematica(
                    self.fit_result,
                    function_name=(
                        function_name
                    ),
                    variable_name=(
                        variable_name
                    ),
                )
                self._write_text_file(
                    filename,
                    text,
                )
                self._set_status(
                    "Mathematica fit exported",
                    "success",
                )

            except Exception as exc:
                messagebox.showerror(
                    "Export error",
                    str(exc),
                )

# ========================================================
# LaTeX export
# ========================================================

        def export_latex_file(
            self
        ):
            if not self._check_export_ready():
                return

            (
                function_name,
                variable_name,
            ) = self._get_export_names()
            filename = (
                filedialog.asksaveasfilename(
                    title="Export LaTeX fit",
                    defaultextension=".tex",
                    initialfile=(
                        f"{function_name}.tex"
                    ),
                    filetypes=[
                        (
                            "LaTeX",
                            "*.tex",
                        ),
                        (
                            "All files",
                            "*.*",
                        ),
                    ],
                )
            )
            if not filename:
                return

            try:
                text = export_latex(
                    self.fit_result,
                    function_name=(
                        function_name
                    ),
                    variable_name=(
                        variable_name
                    ),
                )
                self._write_text_file(
                    filename,
                    text,
                )
                self._set_status(
                    "LaTeX fit exported",
                    "success",
                )

            except Exception as exc:
                messagebox.showerror(
                    "Export error",
                    str(exc),
                )

# ========================================================
# Export all formats
# ========================================================
        def export_all_files(
            self
        ):
            if not self._check_export_ready():
                return

            directory = filedialog.askdirectory(
                title="Select export directory"
            )
            if not directory:
                return

            (
                function_name,
                variable_name,
            ) = self._get_export_names()
            try:

                # ----------------------------------------------------
                # Generate exports
                # ----------------------------------------------------

                python_text = export_python(
                    self.fit_result,
                    function_name=function_name,
                    variable_name=variable_name,
                )
                mathematica_text = export_mathematica(
                    self.fit_result,
                    function_name=function_name,
                    variable_name=variable_name,
                )
                latex_text = export_latex(
                    self.fit_result,
                    function_name=function_name,
                    variable_name=variable_name,
                )

                # ----------------------------------------------------
                # Output directory
                # ----------------------------------------------------

                base = Path(
                    directory
                )

                # ----------------------------------------------------
                # Write files
                # ----------------------------------------------------

                self._write_text_file(
                    base / f"{function_name}.py",
                    python_text,
                )
                self._write_text_file(
                    base / f"{function_name}.wl",
                    mathematica_text,
                )
                self._write_text_file(
                    base / f"{function_name}.tex",
                    latex_text,
                )

                # ----------------------------------------------------
                # Success
                # ----------------------------------------------------

                self._set_status(
                    "All fit formats exported",
                    "success",
                )
                messagebox.showinfo(
                    "Export complete",
                    (
                        "Fit exported as:\n\n"
                        f"{function_name}.py\n"
                        f"{function_name}.wl\n"
                        f"{function_name}.tex"
                    ),
                )

            except Exception as exc:
                messagebox.showerror(
                    "Export error",
                    str(exc),
                )
# ========================================================
    # Plot updating
    # ========================================================

    def _update_plot(
        self,
        result,
    ):
        if (
            self.x is None
            or self.y is None
        ):
            return

        x = self.x
        y = self.y
        xmin = np.min(x)
        xmax = np.max(x)
        dx = (
            xmax - xmin
        )
        if dx == 0:
            dx = max(
                abs(xmin),
                1.0,
            )

        x_plot = np.linspace(
            xmin - 0.03 * dx,
            xmax + 0.03 * dx,
            1200,
        )
        y_plot = (
            result.evaluate(
                x_plot
            )
        )
        finite = np.isfinite(
            y_plot
        )

        # ----------------------------------------------------
        # Clear and re-style
        # ----------------------------------------------------

        self.ax.clear()
        self._style_axes()

        # ----------------------------------------------------
        # Data
        # ----------------------------------------------------

        self.ax.scatter(
            x,
            y,
            s=48,
            color="#334155",
            edgecolors="#ffffff",
            linewidths=0.7,
            label="Data",
            zorder=3,
        )

        # ----------------------------------------------------
        # Fit
        # ----------------------------------------------------

        if np.any(
            finite
        ):
            self.ax.plot(
                x_plot[
                    finite
                ],
                y_plot[
                    finite
                ],
                color=(
                    PALETTE[
                        "accent"
                    ]
                ),
                linewidth=2.4,
                label="Fit",
                zorder=2,
            )

        # ----------------------------------------------------
        # Labels
        # ----------------------------------------------------

        self.ax.set_xlabel(
            self.x_label.get(),
            fontsize=12,
        )
        self.ax.set_ylabel(
            self.y_label.get(),
            fontsize=12,
        )
        self.ax.set_title(
            self.plot_title.get(),
            fontsize=13,
            pad=12,
        )

        # ----------------------------------------------------
        # Legend
        # ----------------------------------------------------

        legend = self.ax.legend(
            frameon=False,
            fontsize=10,
        )
        if legend is not None:
            for text in (
                legend.get_texts()
            ):
                text.set_color(
                    PALETTE[
                        "text"
                    ]
                )

        # ----------------------------------------------------
        # Plot information
        # ----------------------------------------------------

        stats = (
            result.statistics
        )
        if np.isfinite(
            stats.r2
        ):
            r2_text = (
                f"{stats.r2:.5f}"
            )

        else:
            r2_text = "—"

        self.plot_info.configure(
            text=(
                f"{len(x)} points"
                f"   •   R² {r2_text}"
                f"   •   RMSE "
                f"{stats.rmse:.3g}"
            )
        )

        # ----------------------------------------------------
        # Draw
        # ----------------------------------------------------

        self.figure.tight_layout(
            pad=2.0
        )
        self.canvas.draw_idle()

    # ========================================================
    # Update only labels
    # ========================================================

    def update_plot_labels(
        self
    ):
        if not hasattr(
            self,
            "ax",
        ):
            return

        self.ax.set_xlabel(
            self.x_label.get(),
            fontsize=12,
        )
        self.ax.set_ylabel(
            self.y_label.get(),
            fontsize=12,
        )
        self.ax.set_title(
            self.plot_title.get(),
            fontsize=13,
            pad=12,
        )
        self.figure.tight_layout(
            pad=2.0
        )
        self.canvas.draw_idle()

# ============================================================
# Main
# ============================================================

def main():
    root = tk.Tk()
    app = CurveFitApp(root)
    import sys
    if len(sys.argv) > 1:
        root.after(250, app.load_file, sys.argv[1])
    root.mainloop()

if __name__ == "__main__":
    main()
