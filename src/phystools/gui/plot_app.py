"""
Tkinter graphical interface for PlotLab.

PlotLab provides an interactive interface over the reusable
phystools.plotting engine.
"""
from dataclasses import asdict, dataclass, field, replace
import ast
import json
import math
import textwrap
from pathlib import Path
from uuid import uuid4
import tkinter as tk
from tkinter import (
    colorchooser,
    filedialog,
    messagebox,
    simpledialog,
    ttk,
)
import numpy as np
import pandas as pd
import sympy as sp
import matplotlib.pyplot as plt
from matplotlib.backends.backend_agg import FigureCanvasAgg
from scipy.integrate import quad
from scipy.optimize import brentq
from matplotlib.widgets import RectangleSelector
from mpl_toolkits.axes_grid1.inset_locator import inset_axes, mark_inset
from matplotlib.colors import is_color_like, to_hex
from matplotlib.patches import Rectangle
from cycler import cycler
from matplotlib.backends.backend_tkagg import (
    FigureCanvasTkAgg,
    NavigationToolbar2Tk,
)
from phystools.fit import (
    column_labels,
    load_table,
    prepare_xy,
)
from phystools.plotting import (
    DEFAULT_STYLE,
    PlotConfig,
    PlotSeries,
    draw_plot,
    export_figure,
    get_style,
    evaluate_function,
    parse_function,
    style_names,
)
from phystools.plotting.styles import LINE_COLOR_PRESETS, PRESET_FORMATS, STYLE_PRESETS, save_custom_style
from phystools.plotting.engine import find_ghostscript, parse_pdf_background_color
from phystools.plotting.panels import panel_config, validate_shared_axes
from phystools.plotting.transforms import prepare_series_data
from phystools.gui.theme import (
    PALETTE,
    configure_theme,
)
from phystools.gui.plot_style_dialogs import LegendOrderDialog, PlotColorsDialog
from phystools.gui.plot_annotations import (
    TextAnnotationDialog, draw_annotation_text, set_text_position,
)

from phystools.gui.widgets import (build_header, build_workspace, add_control_tab, style_toolbar, fit_dialog_to_parent)

# ============================================================
# Internal record
# ============================================================

@dataclass
class SeriesRecord:
    """
    GUI-side representation of one loaded dataset.

    The raw dataframe remains stored here so the user can switch
    x/y columns without reopening the file.
    """
    filename: str
    data: object | None
    x_column: int
    y_column: int
    series: PlotSeries
    function: "FunctionSpec | None" = None
    calculation_expression: str | None = None
    subplot_index: int = 0
    series_id: str = field(default_factory=lambda: uuid4().hex)


@dataclass
class FunctionSpec:
    expression: str
    parameters: dict[str, float]
    xmin: float
    xmax: float
    samples: int
    description: str = ""


def evaluate_column_expression(data, expression):
    """Evaluate arithmetic over named table columns without eval()."""
    tree = ast.parse(expression, mode="eval")
    aliases = {}
    columns = {}
    for index, label in enumerate(data.columns):
        values = pd.to_numeric(data.iloc[:, index], errors="coerce").to_numpy(dtype=float)
        for alias in (f"col{index + 1}", f"columna_{index + 1}", f"column_{index + 1}"):
            aliases[alias] = values
        name = str(label).strip()
        if name.isidentifier():
            aliases[name] = values
        columns[name] = index
    functions = {
        "abs": np.abs, "sqrt": np.sqrt, "exp": np.exp, "log": np.log,
        "log10": np.log10, "sin": np.sin, "cos": np.cos, "tan": np.tan,
    }
    binary = {
        ast.Add: np.add, ast.Sub: np.subtract, ast.Mult: np.multiply,
        ast.Div: np.divide, ast.Pow: np.power, ast.Mod: np.mod,
    }
    unary = {ast.UAdd: lambda x: x, ast.USub: np.negative}

    def visit(node):
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.Name):
            if node.id not in aliases:
                raise ValueError(f"Unknown column or name '{node.id}'. Use col1, columna_2, etc.")
            return aliases[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in binary:
            with np.errstate(all="ignore"):
                return binary[type(node.op)](visit(node.left), visit(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in unary:
            return unary[type(node.op)](visit(node.operand))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in functions and not node.keywords:
            return functions[node.func.id](*(visit(arg) for arg in node.args))
        raise ValueError("Use column names, + - * / **, parentheses, and functions abs/sqrt/exp/log/log10/sin/cos/tan.")

    result = np.asarray(visit(tree), dtype=float)
    if result.ndim == 0:
        result = np.full(len(data), float(result))
    if result.shape != (len(data),):
        raise ValueError("The calculated expression must produce one value per data row.")
    if not np.isfinite(result).any():
        raise ValueError("The calculated expression has no finite values.")
    return result

def compose_function_specs(expression, function_specs):
    """Expand f1...fN aliases into a standalone expression with renamed parameters."""
    template = parse_function(expression)
    aliases = {symbol.name: symbol for symbol in template.parameter_symbols}
    allowed = {f"f{index + 1}" for index in range(len(function_specs))}
    unknown = set(aliases) - allowed
    if unknown:
        raise ValueError(f"Unknown function aliases: {', '.join(sorted(unknown))}. Use x, f1...f{len(function_specs)}, arithmetic operators, and supported math functions.")

    parameters = {}
    replacements = {}
    for alias, spec in function_specs.items():
        if alias not in aliases:
            continue
        source_model = parse_function(spec.expression)
        source_parameters = {}
        for symbol in source_model.parameter_symbols:
            renamed = sp.Symbol(f"{alias}_{symbol.name}")
            source_parameters[symbol] = renamed
            parameters[renamed.name] = spec.parameters[symbol.name]
        replacements[aliases[alias]] = source_model.expression.xreplace(source_parameters)
    if not replacements:
        raise ValueError("Use at least one function alias such as f1 in the expression.")

    combined_expression = template.expression.xreplace(replacements)
    expression_text = sp.sstr(combined_expression)
    combined_model = parse_function(expression_text)
    if set(combined_model.parameter_names) != set(parameters):
        raise ValueError("The combined expression contains an unresolved function or parameter.")
    return expression_text, parameters, combined_model


class CalculatedSeriesDialog(tk.Toplevel):
    def __init__(self, parent, data, initial_expression="", name=""):
        super().__init__(parent)
        self.title("Calculated series")
        self.transient(parent)
        self.result = None
        self.data = data
        self.labels = column_labels(data)
        self.expression = tk.StringVar(self, initial_expression or "columna_3 / columna_2")
        self.name = tk.StringVar(self, name or "Calculated series")
        self.x_column = tk.StringVar(self, self.labels[0])
        body = ttk.Frame(self, padding=18)
        body.grid(sticky="nsew")
        body.columnconfigure(1, weight=1)
        ttk.Label(body, text="Series name").grid(row=0, column=0, sticky="w", padx=(0, 10), pady=5)
        ttk.Entry(body, textvariable=self.name).grid(row=0, column=1, sticky="ew", pady=5)
        ttk.Label(body, text="Y formula").grid(row=1, column=0, sticky="w", padx=(0, 10), pady=5)
        ttk.Entry(body, textvariable=self.expression).grid(row=1, column=1, sticky="ew", pady=5)
        ttk.Label(body, text="X column").grid(row=2, column=0, sticky="w", padx=(0, 10), pady=5)
        ttk.Combobox(body, textvariable=self.x_column, values=self.labels, state="readonly").grid(row=2, column=1, sticky="ew", pady=5)
        ttk.Label(body, text="Use col1 / columna_1 aliases or simple column names. Example: columna_3 / columna_2", style="Muted.TLabel", wraplength=430).grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 10))
        buttons = ttk.Frame(body)
        buttons.grid(row=4, column=0, columnspan=2, sticky="e")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="Add calculated series", style="Primary.TButton", command=self._accept).pack(side="right")
        self.grab_set()
        self.resizable(False, False)

    def _accept(self):
        try:
            expression = self.expression.get().strip()
            values = evaluate_column_expression(self.data, expression)
            x_index = self.labels.index(self.x_column.get())
            x = pd.to_numeric(self.data.iloc[:, x_index], errors="coerce").to_numpy(dtype=float)
            if not np.isfinite(x).any():
                raise ValueError("The selected X column has no finite values.")
        except Exception as exc:
            messagebox.showerror("Invalid calculated series", str(exc), parent=self)
            return
        self.result = {"expression": expression, "name": self.name.get().strip() or expression, "x": x, "y": values, "x_column": x_index}
        self.destroy()


class ColumnSelectionDialog(tk.Toplevel):
    """Choose one x column and any number of y columns."""

    def __init__(self, parent, data, *, allow_header=True, filename=None):
        super().__init__(parent)
        self.withdraw()
        self.configure(background=PALETTE["surface"])
        self.title(f"Choose columns — {Path(filename).name}" if filename else "Choose data columns")
        self.transient(parent)
        self.result = None
        self.raw_data = data
        self.allow_header = allow_header
        self.has_header = tk.BooleanVar(self, False)
        self.x_index = tk.IntVar(self, 0)
        self.y_indices = []
        content = ttk.Frame(self, padding=(12, 0, 12, 0))
        content.grid(row=1, column=0, sticky="nsew")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.column_canvas = tk.Canvas(content, width=480, height=340, highlightthickness=0)
        scrollbar = ttk.Scrollbar(content, orient="vertical", command=self.column_canvas.yview)
        horizontal_scrollbar = ttk.Scrollbar(content, orient="horizontal", command=self.column_canvas.xview)
        self.column_frame = ttk.Frame(self.column_canvas)
        self.column_window = self.column_canvas.create_window((0, 0), window=self.column_frame, anchor="nw")
        self.column_canvas.configure(yscrollcommand=scrollbar.set, xscrollcommand=horizontal_scrollbar.set)
        self.column_canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        horizontal_scrollbar.grid(row=1, column=0, sticky="ew")
        content.columnconfigure(0, weight=1)
        content.rowconfigure(0, weight=1)
        self.column_frame.bind(
            "<Configure>",
            lambda _event: self.column_canvas.configure(scrollregion=self.column_canvas.bbox("all")),
        )
        self.column_canvas.bind("<Configure>", self._resize_columns)
        self.column_frame.columnconfigure(2, weight=1)

        ttk.Label(
            self,
            text="Select X and Y columns. Double-click a preview heading to rename it.",
            padding=(12, 12, 12, 4),
            wraplength=500,
        ).grid(row=0, column=0, sticky="w")
        preview_box = ttk.Frame(self, padding=(12, 0, 12, 8), width=1, height=170)
        preview_box.grid(row=2, column=0, sticky="ew")
        preview_box.pack_propagate(False)
        ttk.Label(preview_box, text="DATA PREVIEW", style="Section.TLabel").pack(anchor="w", pady=(0, 4))
        self.preview_tree = ttk.Treeview(preview_box, show="headings", height=5)
        preview_xscroll = ttk.Scrollbar(preview_box, orient="horizontal", command=self.preview_tree.xview)
        self.preview_tree.configure(xscrollcommand=preview_xscroll.set)
        preview_xscroll.pack(side="bottom", fill="x")
        self.preview_tree.pack(fill="both", expand=True)
        self.preview_tree.bind("<Double-1>", self._rename_preview_column)
        if allow_header:
            ttk.Checkbutton(
                self,
                text="First row contains column names",
                variable=self.has_header,
                command=self._render_columns,
            ).grid(row=3, column=0, sticky="w", padx=12, pady=(0, 8))

        buttons = ttk.Frame(self, padding=(12, 8, 12, 12))
        buttons.grid(row=4, column=0, sticky="ew")
        buttons.columnconfigure(0, weight=1)
        ttk.Button(buttons, text="Cancelar", command=self.destroy).grid(row=0, column=1, padx=(0, 8))
        ttk.Button(buttons, text="Importar seleccionadas", command=self._accept, style="Primary.TButton").grid(row=0, column=2)
        self._render_columns()
        self.bind("<Escape>", lambda _event: self.destroy())
        self.resizable(True, True)
        fit_dialog_to_parent(self, parent)
        self.grab_set()

    def _resize_columns(self, event):
        self.column_canvas.itemconfigure(self.column_window, width=event.width)
        for widget in self.column_frame.winfo_children():
            if isinstance(widget, ttk.Label) and int(widget.grid_info()["column"]) == 2:
                widget.configure(wraplength=max(120, event.width - 110))

    def _data_and_labels(self):
        if self.has_header.get():
            labels = [str(value).strip() or f"column {i + 1}" for i, value in enumerate(self.raw_data.iloc[0])]
            data = self.raw_data.iloc[1:].copy().reset_index(drop=True)
            used = set()
            for index, label in enumerate(labels):
                candidate = label
                suffix = 2
                while candidate in used:
                    candidate = f"{label} ({suffix})"
                    suffix += 1
                labels[index] = candidate
                used.add(candidate)
        else:
            data = self.raw_data.copy()
            labels = column_labels(data)
        data.columns = labels
        return data, labels

    def _render_columns(self):
        for child in self.column_frame.winfo_children():
            child.destroy()
        data, labels = self._data_and_labels()
        self.y_indices = [tk.BooleanVar(self, i == 1) for i in range(len(labels))]
        ttk.Label(self.column_frame, text="X", style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(self.column_frame, text="Y", style="Muted.TLabel").grid(row=0, column=1, sticky="w", padx=12)
        ttk.Label(self.column_frame, text="Column", style="Muted.TLabel").grid(row=0, column=2, sticky="w")
        for index, label in enumerate(labels):
            ttk.Radiobutton(self.column_frame, variable=self.x_index, value=index).grid(
                row=index + 1, column=0, sticky="w", pady=2,
            )
            ttk.Checkbutton(self.column_frame, variable=self.y_indices[index]).grid(
                row=index + 1, column=1, sticky="w", padx=12, pady=2,
            )
            ttk.Label(self.column_frame, text=label, wraplength=360, justify="left").grid(
                row=index + 1, column=2, sticky="w", pady=2,
            )
        self.column_data = data
        self.column_labels = labels
        self._render_preview(data, labels)
        self.column_canvas.configure(scrollregion=self.column_canvas.bbox("all"))

    def _render_preview(self, data, labels):
        self.preview_tree.delete(*self.preview_tree.get_children())
        self.preview_tree.configure(columns=tuple(f"c{i}" for i in range(len(labels))))
        for index, label in enumerate(labels):
            self.preview_tree.heading(f"c{index}", text=label)
            self.preview_tree.column(f"c{index}", width=140, minwidth=80, stretch=False)
        for row in data.head(5).itertuples(index=False, name=None):
            self.preview_tree.insert("", "end", values=tuple(str(value) for value in row))

    def _rename_preview_column(self, event):
        if self.preview_tree.identify_region(event.x, event.y) != "heading":
            return
        column = self.preview_tree.identify_column(event.x)
        try:
            index = int(column[1:]) - 1
        except (ValueError, IndexError):
            return
        if not 0 <= index < len(self.column_labels):
            return
        old_name = self.column_labels[index]
        new_name = simpledialog.askstring("Rename column", "Column name:", initialvalue=old_name, parent=self)
        if not new_name or not new_name.strip():
            return
        new_name = new_name.strip()
        if new_name in self.column_labels and new_name != old_name:
            messagebox.showerror("Duplicate column", "Column names must be unique.", parent=self)
            return
        labels = list(self.column_labels)
        labels[index] = new_name
        self.column_labels = labels
        self.column_data.columns = labels
        self._render_preview(self.column_data, labels)

    def _accept(self):
        x_index = self.x_index.get()
        y_indices = [i for i, variable in enumerate(self.y_indices) if variable.get() and i != x_index]
        if not y_indices:
            messagebox.showerror("No Y columns selected", "Select at least one Y column other than X.", parent=self)
            return
        self.result = (self.column_data, x_index, y_indices, self.column_labels)
        self.destroy()




class FunctionDialog(tk.Toplevel):
    """Create or edit a sampled mathematical function."""

    def __init__(self, parent, initial=None, legend_label=""):
        super().__init__(parent)
        self.title("Edit function" if initial else "Add mathematical function")
        self.transient(parent)
        self.result = None
        self.expression = tk.StringVar(self, initial.expression if initial else "sin(x)")
        self.description = tk.StringVar(self, initial.description if initial else "")
        self.name = tk.StringVar(self, legend_label if initial else "")
        self.xmin = tk.StringVar(self, str(initial.xmin) if initial else "0")
        self.xmax = tk.StringVar(self, str(initial.xmax) if initial else "10")
        self.samples = tk.StringVar(self, str(initial.samples) if initial else "600")
        parameter_text = ", ".join(
            f"{name}={value:g}" for name, value in initial.parameters.items()
        ) if initial else ""
        self.parameters = tk.StringVar(self, parameter_text)
        body = ttk.Frame(self, padding=16)
        body.grid(sticky="nsew")
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        editor = ttk.Frame(body, style="Surface.TFrame")
        editor.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        editor.columnconfigure(1, weight=1)
        fields = (
            ("Expression", self.expression),
            ("Function name / note (optional)", self.description),
            ("Legend label", self.name),
            ("x minimum", self.xmin),
            ("x maximum", self.xmax),
            ("Samples", self.samples),
            ("Parameters", self.parameters),
        )
        for row, (label, variable) in enumerate(fields):
            ttk.Label(editor, text=label).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=4)
            entry = ttk.Entry(editor, textvariable=variable, width=34)
            entry.grid(row=row, column=1, sticky="ew", pady=4)
            if variable is self.expression:
                self.expression_entry = entry
        ttk.Label(
            editor,
            text="Use x, ** for powers, and functions such as exp, sin, cos, log, sqrt.\nParameters are optional; write for example a=2, b=0.5.",
            style="Muted.TLabel",
            wraplength=480,
        ).grid(row=len(fields), column=0, columnspan=2, sticky="w", pady=(8, 4))
        self.parameter_hint = ttk.Label(editor, text="", style="Muted.TLabel", wraplength=480)
        self.parameter_hint.grid(row=len(fields) + 1, column=0, columnspan=2, sticky="w")
        buttons = ttk.Frame(editor, style="Surface.TFrame")
        buttons.grid(row=len(fields) + 2, column=0, columnspan=2, sticky="e", pady=(8, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=(6, 0))
        action = "Save changes" if initial else "Add function"
        ttk.Button(buttons, text=action, command=self._accept, style="Primary.TButton").pack(side="right")

        palette = ttk.LabelFrame(body, text="Function palette", padding=8, style="Card.TLabelframe")
        palette.grid(row=0, column=1, sticky="nsew")
        palette.columnconfigure(0, weight=1)
        for section_index, (section, items) in enumerate((
            ("Trigonometric", (("sin", "sin()"), ("cos", "cos()"), ("tan", "tan()"))),
            ("Hyperbolic", (("sinh", "sinh()"), ("cosh", "cosh()"), ("tanh", "tanh()"))),
            ("Exponential / log", (("exp", "exp()"), ("ln", "log()"), ("log₁₀", "log10()"), ("√", "sqrt()"), ("|x|", "abs()"))),
            ("Powers / constants", (("x²", "**2"), ("xⁿ", "**()"), ("π", "pi"), ("( )", "()"))),
        )):
            group = ttk.LabelFrame(palette, text=section, padding=5, style="Card.TLabelframe")
            group.grid(row=section_index, column=0, sticky="ew", pady=(0, 6))
            for index, (caption, token) in enumerate(items):
                button = ttk.Button(
                    group,
                    text=caption,
                    command=lambda value=token: self._insert_expression(value),
                    width=6,
                )
                button.bind("<Return>", lambda _event, value=token: self._insert_expression(value) or "break")
                button.grid(row=index // 2, column=index % 2, sticky="ew", padx=2, pady=2)
            group.columnconfigure(0, weight=1)
            group.columnconfigure(1, weight=1)
        ttk.Label(palette, text="Click a button to insert it at the cursor.", style="Muted.TLabel", wraplength=180).grid(
            row=4, column=0, sticky="w", pady=(2, 0),
        )
        self.expression.trace_add("write", lambda *_args: self._update_parameter_hint())
        self._update_parameter_hint()
        self.bind("<Return>", lambda _event: self._accept())
        self.grab_set()
        self.resizable(True, True)

    def _insert_expression(self, token):
        entry = self.expression_entry
        try:
            start = entry.index("sel.first") if entry.selection_present() else entry.index("insert")
            end = entry.index("sel.last") if entry.selection_present() else start
        except tk.TclError:
            start = end = entry.index("insert")
        entry.delete(start, end)
        entry.insert(start, token)
        if token.endswith("()"):
            cursor = start + len(token) - 1
        elif token == "**()":
            cursor = start + 3
        elif token == "()":
            cursor = start + 1
        else:
            cursor = start + len(token)
        entry.icursor(cursor)
        entry.focus_set()

    def _update_parameter_hint(self):
        try:
            names = parse_function(self.expression.get()).parameter_names
        except ValueError:
            self.parameter_hint.configure(text="Check the expression syntax.")
            return
        entered = {}
        for part in self.parameters.get().split(","):
            if "=" in part:
                name, value = (item.strip() for item in part.split("=", 1))
                entered[name] = value
        if any(name not in names for name in entered):
            self.parameters.set(", ".join(
                f"{name}={entered[name]}" for name in names if name in entered
            ))
        text = ", ".join(names) if names else "none"
        self.parameter_hint.configure(text=f"Detected parameters: {text} (unspecified values default to 1).")

    def _accept(self):
        try:
            model = parse_function(self.expression.get())
            xmin, xmax = float(self.xmin.get()), float(self.xmax.get())
            samples = int(self.samples.get())
            if not np.isfinite([xmin, xmax]).all() or xmin >= xmax:
                raise ValueError("The x range must be finite and satisfy minimum < maximum.")
            if not 2 <= samples <= 20000:
                raise ValueError("Choose between 2 and 20,000 samples.")
            parameters = {name: 1.0 for name in model.parameter_names}
            text = self.parameters.get().strip()
            supplied = set()
            for item in filter(None, (part.strip() for part in text.split(","))):
                if "=" not in item:
                    raise ValueError("Write parameter values as a=2, b=0.5.")
                name, value = (part.strip() for part in item.split("=", 1))
                if name not in parameters:
                    raise ValueError(f"Parameter '{name}' is not used by this expression.")
                if name in supplied:
                    raise ValueError(f"Parameter '{name}' is specified more than once.")
                parameters[name] = float(value)
                supplied.add(name)
            if not np.isfinite(list(parameters.values())).all():
                raise ValueError("Parameter values must be finite numbers.")
            x = np.linspace(xmin, xmax, samples)
            y = evaluate_function(model, x, parameters)
            name = self.name.get().strip() or self.expression.get().strip()
            spec = FunctionSpec(
                expression=self.expression.get().strip(),
                parameters=parameters,
                xmin=xmin,
                xmax=xmax,
                samples=samples,
                description=self.description.get().strip(),
            )
        except Exception as exc:
            messagebox.showerror("Invalid function", str(exc), parent=self)
            return
        self.result = {"name": name, "spec": spec, "x": x, "y": y}
        self.destroy()


class FunctionCalculationDialog(tk.Toplevel):
    """Evaluate, differentiate, integrate, or find zeros of a PlotLab function."""

    OPERATIONS = (
        "Evaluate f(x)",
        "Derivative f'(x)",
        "Definite integral",
        "Find roots f(x) = 0",
    )

    def __init__(self, parent, spec, label):
        super().__init__(parent)
        self.title("Function calculations")
        self.transient(parent)
        self.spec = spec
        self.model = parse_function(spec.expression)
        self.operation = tk.StringVar(self, self.OPERATIONS[0])
        self.point = tk.StringVar(self, "0")
        self.xmin = tk.StringVar(self, f"{spec.xmin:g}")
        self.xmax = tk.StringVar(self, f"{spec.xmax:g}")
        self.result = tk.StringVar(self, "Choose a calculation and enter its point or interval.")

        body = ttk.Frame(self, padding=16)
        body.grid(sticky="nsew")
        body.columnconfigure(1, weight=1)
        ttk.Label(body, text=label, style="Section.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 4),
        )
        parameter_text = ", ".join(f"{name}={value:g}" for name, value in spec.parameters.items()) or "none"
        ttk.Label(body, text=f"f(x) = {spec.expression}    ·    parameters: {parameter_text}", style="Muted.TLabel", wraplength=520).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(0, 10),
        )
        ttk.Label(body, text="Calculation").grid(row=2, column=0, sticky="w", padx=(0, 10), pady=4)
        ttk.Combobox(body, textvariable=self.operation, values=self.OPERATIONS, state="readonly").grid(
            row=2, column=1, sticky="ew", pady=4,
        )
        for row, caption, variable in (
            (3, "Point x (evaluation / derivative)", self.point),
            (4, "Interval minimum", self.xmin),
            (5, "Interval maximum", self.xmax),
        ):
            ttk.Label(body, text=caption).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=4)
            ttk.Entry(body, textvariable=variable).grid(row=row, column=1, sticky="ew", pady=4)
        ttk.Label(body, textvariable=self.result, style="Muted.TLabel", wraplength=520, justify="left").grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(10, 8),
        )
        buttons = ttk.Frame(body)
        buttons.grid(row=7, column=0, columnspan=2, sticky="e")
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="Calculate", command=self.calculate, style="Primary.TButton").pack(side="right")
        self.bind("<Return>", lambda _event: self.calculate())
        self.grab_set()
        self.resizable(False, False)

    def _function_value(self, x):
        return float(self.model.evaluate(np.asarray([x], dtype=float), self.spec.parameters)[0])

    def calculate(self):
        try:
            operation = self.operation.get()
            if operation in self.OPERATIONS[:2]:
                x = float(self.point.get())
                if not np.isfinite(x):
                    raise ValueError("x must be a finite number.")
                if operation == self.OPERATIONS[0]:
                    value = self._function_value(x)
                    if not np.isfinite(value):
                        raise ValueError("The function is not finite at this x.")
                    result = f"f({x:.10g}) = {value:.12g}"
                else:
                    substitutions = {
                        symbol: self.spec.parameters[symbol.name]
                        for symbol in self.model.parameter_symbols
                    }
                    derivative = sp.diff(self.model.expression, self.model.x_symbol)
                    derivative_callable = sp.lambdify(
                        self.model.x_symbol,
                        derivative.subs(substitutions),
                        modules=["numpy"],
                    )
                    with np.errstate(all="ignore"):
                        value = float(np.asarray(derivative_callable(x)))
                    if not np.isfinite(value):
                        raise ValueError("The derivative is not finite at this x.")
                    result = f"f'({x:.10g}) = {value:.12g}\nSymbolic derivative: {sp.sstr(derivative.subs(substitutions))}"
            else:
                lower, upper = float(self.xmin.get()), float(self.xmax.get())
                if not np.isfinite([lower, upper]).all() or lower >= upper:
                    raise ValueError("Choose a finite interval with minimum < maximum.")
                if operation == self.OPERATIONS[2]:
                    value, error = quad(self._function_value, lower, upper, limit=300)
                    if not np.isfinite([value, error]).all():
                        raise ValueError("The integral is not finite on this interval.")
                    result = f"∫[{lower:.8g}, {upper:.8g}] f(x) dx = {value:.12g}\nEstimated numerical error: {error:.3g}"
                else:
                    grid = np.linspace(lower, upper, 4001)
                    values = self.model.evaluate(grid, self.spec.parameters)
                    finite = np.isfinite(values)
                    roots = []
                    for index in range(len(grid) - 1):
                        if not (finite[index] and finite[index + 1]):
                            continue
                        left_value, right_value = values[index], values[index + 1]
                        if left_value == 0:
                            roots.append(float(grid[index]))
                        elif left_value * right_value < 0:
                            roots.append(float(brentq(self._function_value, grid[index], grid[index + 1])))
                    if finite[-1] and values[-1] == 0:
                        roots.append(float(grid[-1]))
                    roots = [
                        root for index, root in enumerate(roots)
                        if index == 0 or not np.isclose(root, roots[index - 1], rtol=1e-8, atol=1e-10)
                    ]
                    result = "No roots found in this interval." if not roots else "Numerical roots:\n" + ", ".join(f"{root:.12g}" for root in roots)
                    result += "\nNumerical scan may miss closely spaced or tangential roots."
            self.result.set(result)
        except Exception as exc:
            self.result.set(f"Could not calculate: {exc}")


class CombineFunctionsDialog(tk.Toplevel):
    """Build a new function from any number of existing function definitions."""

    def __init__(self, parent, records):
        super().__init__(parent)
        self.title("Combine functions")
        self.transient(parent)
        self.result = None
        self.records_by_label = {
            f"{record.series.name} (series {index + 1})": record
            for index, record in enumerate(records)
            if record.function is not None
        }
        self.labels = tuple(self.records_by_label)
        self.function_vars = [
            tk.StringVar(self, self.labels[index])
            for index in range(min(2, len(self.labels)))
        ]
        selected = [self.records_by_label[label].function for label in self.labels[:2]]
        if len(selected) >= 2:
            xmin = max(spec.xmin for spec in selected)
            xmax = min(spec.xmax for spec in selected)
            if xmin >= xmax:
                xmin = min(spec.xmin for spec in selected)
                xmax = max(spec.xmax for spec in selected)
            samples = min(spec.samples for spec in selected)
        else:
            xmin, xmax, samples = 0.0, 10.0, 600
        self.expression = tk.StringVar(self, "f1 * f2 * x")
        self.name = tk.StringVar(self, "combined_function")
        self.xmin = tk.StringVar(self, f"{xmin:g}")
        self.xmax = tk.StringVar(self, f"{xmax:g}")
        self.samples = tk.StringVar(self, str(samples))

        body = ttk.Frame(self, padding=16)
        body.grid(sticky="nsew")
        body.columnconfigure(1, weight=1)
        ttk.Label(body, text="Choose the functions to use. Their aliases f1, f2, f3… refer to their values at x.", style="Muted.TLabel", wraplength=560).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8),
        )
        self.sources_frame = ttk.Frame(body, style="Surface.TFrame")
        self.sources_frame.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.sources_frame.columnconfigure(1, weight=1)
        self._render_source_rows()
        for row, caption, variable in (
            (2, "Expression", self.expression),
            (3, "New curve name", self.name),
            (4, "x minimum", self.xmin),
            (5, "x maximum", self.xmax),
            (6, "Samples", self.samples),
        ):
            ttk.Label(body, text=caption).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=4)
            ttk.Entry(body, textvariable=variable).grid(row=row, column=1, sticky="ew", pady=4)
        ttk.Label(body, text="Examples: f1 * f2 * x, (f1 + f2 + f3) / 3, or f1 / f2. The result is saved as a new function.", style="Muted.TLabel", wraplength=560).grid(
            row=7, column=0, columnspan=2, sticky="w", pady=(6, 8),
        )
        buttons = ttk.Frame(body)
        buttons.grid(row=8, column=0, columnspan=2, sticky="e")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="Create curve", command=self._accept, style="Primary.TButton").pack(side="right")
        self.bind("<Return>", lambda _event: self._accept())
        self.grab_set()
        self.resizable(True, True)

    def _render_source_rows(self):
        for child in self.sources_frame.winfo_children():
            child.destroy()
        for index, variable in enumerate(self.function_vars):
            ttk.Label(self.sources_frame, text=f"Function f{index + 1}").grid(
                row=index, column=0, sticky="w", padx=(0, 10), pady=3,
            )
            combo = ttk.Combobox(
                self.sources_frame,
                textvariable=variable,
                values=self.labels,
                state="readonly",
            )
            combo.grid(row=index, column=1, sticky="ew", pady=3)
            combo.bind("<<ComboboxSelected>>", lambda _event: self._update_default_domain())
        controls = ttk.Frame(self.sources_frame, style="Surface.TFrame")
        controls.grid(row=len(self.function_vars), column=0, columnspan=2, sticky="ew", pady=(4, 8))
        ttk.Button(controls, text="+ Add function", command=self._add_function).pack(side="left")
        ttk.Button(
            controls,
            text="Remove last",
            command=self._remove_function,
            state="normal" if len(self.function_vars) > 2 else "disabled",
        ).pack(side="left", padx=(6, 0))

    def _update_default_domain(self):
        specs = [
            self.records_by_label[variable.get()].function
            for variable in self.function_vars
            if variable.get() in self.records_by_label
        ]
        if not specs:
            return
        xmin = max(spec.xmin for spec in specs)
        xmax = min(spec.xmax for spec in specs)
        if xmin >= xmax:
            xmin = min(spec.xmin for spec in specs)
            xmax = max(spec.xmax for spec in specs)
        self.xmin.set(f"{xmin:g}")
        self.xmax.set(f"{xmax:g}")
        self.samples.set(str(min(spec.samples for spec in specs)))

    def _add_function(self):
        used = {variable.get() for variable in self.function_vars}
        next_label = next((label for label in self.labels if label not in used), None)
        if next_label is None:
            messagebox.showinfo("No more functions", "Each function can be added only once to this expression.", parent=self)
            return
        self.function_vars.append(tk.StringVar(self, next_label))
        self._render_source_rows()
        self._update_default_domain()

    def _remove_function(self):
        if len(self.function_vars) > 2:
            self.function_vars.pop()
            self._render_source_rows()
            self._update_default_domain()

    def _accept(self):
        try:
            selected_records = [self.records_by_label.get(variable.get()) for variable in self.function_vars]
            if any(record is None for record in selected_records):
                raise ValueError("Choose a function for every alias.")
            if len({record.series_id for record in selected_records}) != len(selected_records):
                raise ValueError("Each selected function must be different.")
            expression = self.expression.get().strip()
            expression_text, parameters, combined_model = compose_function_specs(
                expression,
                {f"f{index + 1}": record.function for index, record in enumerate(selected_records)},
            )

            xmin, xmax = float(self.xmin.get()), float(self.xmax.get())
            samples = int(self.samples.get())
            if not np.isfinite([xmin, xmax]).all() or xmin >= xmax:
                raise ValueError("Choose a finite x range with minimum < maximum.")
            if not 2 <= samples <= 20000:
                raise ValueError("Choose between 2 and 20,000 samples.")
            x = np.linspace(xmin, xmax, samples)
            y = evaluate_function(combined_model, x, parameters)
            name = self.name.get().strip() or expression
            spec = FunctionSpec(
                expression=expression_text,
                parameters=parameters,
                xmin=xmin,
                xmax=xmax,
                samples=samples,
                description=f"Combined: {expression}",
            )
            self.result = {"name": name, "spec": spec, "x": x, "y": y}
        except Exception as exc:
            messagebox.showerror("Could not combine functions", str(exc), parent=self)
            return
        self.destroy()


class StylePresetDialog(tk.Toplevel):
    """Collect a persistent Matplotlib style preset from editable values."""
    def __init__(self, parent, initial):
        super().__init__(parent)
        self.title("Save personal style")
        self.transient(parent)
        self.result = None
        self.vars = {
            "name": tk.StringVar(self),
            "font": tk.StringVar(self, str(initial.get("font.family", "serif"))),
            "size": tk.StringVar(self, str(initial.get("font.size", 12))),
            "linewidth": tk.StringVar(self, str(initial.get("lines.linewidth", 2))),
            "colors": tk.StringVar(self, ", ".join(initial.get("phystools.colors", ("#1769aa", "#ee795d", "#00a89d", "#7656a5")))),
        }
        body = ttk.Frame(self, padding=18)
        body.grid(sticky="nsew")
        body.columnconfigure(1, weight=1)
        fields = (("Style name", "name"), ("Font family", "font"), ("Base font size", "size"), ("Line width", "linewidth"), ("Color palette", "colors"))
        for row, (label, key) in enumerate(fields):
            ttk.Label(body, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=5)
            ttk.Entry(body, textvariable=self.vars[key], width=44).grid(row=row, column=1, sticky="ew", pady=5)
        ttk.Label(body, text="Colors are comma-separated Matplotlib colors. The style keeps the current preset's other details.", style="Muted.TLabel", wraplength=430).grid(
            row=len(fields), column=0, columnspan=2, sticky="w", pady=(6, 10),
        )
        buttons = ttk.Frame(body)
        buttons.grid(row=len(fields) + 1, column=0, columnspan=2, sticky="e")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="Save style", command=self._accept, style="Primary.TButton").pack(side="right")
        self.grab_set()
        self.resizable(False, False)

    def _accept(self):
        try:
            name = self.vars["name"].get().strip().lower()
            font = self.vars["font"].get().strip()
            size = float(self.vars["size"].get())
            linewidth = float(self.vars["linewidth"].get())
            colors = [value.strip() for value in self.vars["colors"].get().split(",") if value.strip()]
            if not name or not font or not 4 <= size <= 48 or not 0.2 <= linewidth <= 10:
                raise ValueError("Enter a style name/font, font size from 4 to 48, and line width from 0.2 to 10.")
            if not colors or not all(is_color_like(color) for color in colors):
                raise ValueError("Enter one or more valid Matplotlib colors.")
            self.result = {"name": name, "font": font, "size": size, "linewidth": linewidth, "colors": colors}
        except Exception as exc:
            messagebox.showerror("Invalid style", str(exc), parent=self)
            return
        self.destroy()


class PdfExportDialog(tk.Toplevel):
    COLOR_EXAMPLES = {
        "HTML": "Hex color, e.g. #DCEBFA",
        "RGB": "RGB (0–255), e.g. 220, 235, 250",
        "CMYK": "CMYK (0–100), e.g. 12, 6, 0, 2",
    }

    def __init__(self, parent):
        super().__init__(parent)
        self.title("PDF export options")
        self.transient(parent)
        self.resizable(False, False)
        self.result = None
        self.color_space = tk.StringVar(self, "rgb")
        self.background = tk.StringVar(self, "white")
        self.background_format = tk.StringVar(self, "HTML")
        self.background_value = tk.StringVar(self)

        body = ttk.Frame(self, padding=18)
        body.pack(fill="both", expand=True)
        color = ttk.LabelFrame(body, text="Color space", padding=10)
        color.pack(fill="x")
        rgb = ttk.Radiobutton(color, text="RGB (screens)", variable=self.color_space, value="rgb")
        rgb.pack(anchor="w")
        cmyk = ttk.Radiobutton(color, text="CMYK (print)", variable=self.color_space, value="cmyk")
        cmyk.pack(anchor="w", pady=(4, 0))
        if find_ghostscript() is None:
            cmyk.state(["disabled"])
            ttk.Label(color, text="CMYK requires Ghostscript on PATH.", style="Muted.TLabel").pack(anchor="w")

        background = ttk.LabelFrame(body, text="Background", padding=10)
        background.pack(fill="x", pady=(10, 0))
        ttk.Radiobutton(background, text="White", variable=self.background, value="white").pack(anchor="w")
        ttk.Radiobutton(background, text="Transparent (no background)", variable=self.background,
                        value="transparent").pack(anchor="w", pady=(4, 0))
        ttk.Radiobutton(background, text="Custom color", variable=self.background,
                        value="custom").pack(anchor="w", pady=(4, 0))
        custom = ttk.Frame(background)
        custom.pack(fill="x", pady=(6, 0))
        self.background_format_combo = ttk.Combobox(
            custom, textvariable=self.background_format, values=tuple(self.COLOR_EXAMPLES), width=7,
        )
        self.background_format_combo.pack(side="left", padx=(0, 6))
        self.background_entry = ttk.Entry(custom, textvariable=self.background_value, width=23)
        self.background_entry.pack(side="left", fill="x", expand=True)
        self.background_hint = ttk.Label(background, style="Muted.TLabel")
        self.background_hint.pack(anchor="w", pady=(4, 0))
        self.background.trace_add("write", self._update_custom_background)
        self.background_format.trace_add("write", self._update_custom_background)
        self._update_custom_background()

        buttons = ttk.Frame(body)
        buttons.pack(anchor="e", pady=(14, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="Export PDF", style="Primary.TButton", command=self._accept).pack(side="right")
        self.bind("<Return>", lambda _event: self._accept())
        self.bind("<Escape>", lambda _event: self.destroy())
        self.wait_visibility()
        self.grab_set()
        rgb.focus_set()

    def _update_custom_background(self, *_args):
        enabled = self.background.get() == "custom"
        self.background_format_combo.configure(state="readonly" if enabled else "disabled")
        self.background_entry.configure(state="normal" if enabled else "disabled")
        self.background_hint.configure(text=self.COLOR_EXAMPLES[self.background_format.get()] if enabled else "")

    def _accept(self):
        background = self.background.get()
        if background == "custom":
            try:
                background = parse_pdf_background_color(self.background_format.get(), self.background_value.get())
            except ValueError as exc:
                messagebox.showerror("Invalid background color", str(exc), parent=self)
                self.background_entry.focus_set()
                return
        self.result = {"pdf_color": self.color_space.get(), "pdf_background": background}
        self.destroy()


class BandDialog(tk.Toplevel):
    """Create or edit a band using stable series IDs to restore its curves."""
    def __init__(self, parent, records, initial=None):
        super().__init__(parent)
        editing = initial is not None
        initial = initial or {}
        self.title("Edit uncertainty band" if editing else "Add uncertainty band")
        self.transient(parent)
        self.result = None
        self.records_by_label = {
            f"{index + 1}. {record.series.name}": record
            for index, record in enumerate(records)
        }
        labels = tuple(self.records_by_label)
        labels_by_id = {record.series_id: label for label, record in self.records_by_label.items()}
        lower = labels_by_id.get(initial.get("lower_id"), "") if editing else labels[0] if labels else ""
        upper = labels_by_id.get(initial.get("upper_id"), "") if editing else labels[1] if len(labels) > 1 else ""
        self.lower = tk.StringVar(self, lower)
        self.upper = tk.StringVar(self, upper)
        self.color = tk.StringVar(self, initial.get("color", "#16a6a1"))
        self.alpha = tk.StringVar(self, str(initial.get("alpha", 0.22)))
        self.label = tk.StringVar(self, initial.get("label", "Uncertainty"))
        body = ttk.Frame(self, padding=18)
        body.grid(sticky="nsew")
        body.columnconfigure(1, weight=1)
        fields = (("Lower curve", self.lower), ("Upper curve", self.upper), ("Band label", self.label), ("Opacity (0–1)", self.alpha))
        for row, (caption, variable) in enumerate(fields):
            ttk.Label(body, text=caption).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=5)
            if row < 2:
                ttk.Combobox(body, textvariable=variable, values=labels, state="readonly").grid(row=row, column=1, sticky="ew", pady=5)
            else:
                ttk.Entry(body, textvariable=variable).grid(row=row, column=1, sticky="ew", pady=5)
        ttk.Label(body, text="Fill color").grid(row=4, column=0, sticky="w", padx=(0, 10), pady=5)
        color_row = ttk.Frame(body)
        color_row.grid(row=4, column=1, sticky="ew", pady=5)
        ttk.Entry(color_row, textvariable=self.color).pack(side="left", fill="x", expand=True)
        ttk.Button(color_row, text="Choose…", command=self._choose_color).pack(side="left", padx=(6, 0))
        ttk.Label(body, text="Both curves must be assigned to the same subplot.", style="Muted.TLabel").grid(row=5, column=0, columnspan=2, sticky="w", pady=(5, 10))
        buttons = ttk.Frame(body)
        buttons.grid(row=6, column=0, columnspan=2, sticky="e")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="Save changes" if editing else "Add band", style="Primary.TButton", command=self._accept).pack(side="right")
        self.bind("<Return>", lambda _event: self._accept())
        self.bind("<Escape>", lambda _event: self.destroy())
        self.grab_set()
        self.resizable(False, False)

    def _choose_color(self):
        try:
            initial_color = to_hex(self.color.get())
        except ValueError:
            initial_color = "#16a6a1"
        _rgb, color = colorchooser.askcolor(color=initial_color, parent=self, title="Uncertainty band color")
        if color:
            self.color.set(color)

    def _accept(self):
        lower = self.records_by_label.get(self.lower.get())
        upper = self.records_by_label.get(self.upper.get())
        try:
            alpha = float(self.alpha.get())
            color = self.color.get().strip()
            if lower is None or upper is None or lower.series_id == upper.series_id:
                raise ValueError("Choose two different curves.")
            if lower.subplot_index != upper.subplot_index:
                raise ValueError("Assign both curves to the same subplot first.")
            if not 0 < alpha <= 1 or not is_color_like(color):
                raise ValueError("Opacity must be between 0 and 1 and color must be valid.")
        except Exception as exc:
            messagebox.showerror("Invalid uncertainty band", str(exc), parent=self)
            return
        self.result = {
            "lower_id": lower.series_id,
            "upper_id": upper.series_id,
            "label": self.label.get().strip() or "Uncertainty",
            "color": color,
            "alpha": alpha,
        }
        self.destroy()

# ============================================================
# Scrollable frame
# ============================================================


# ============================================================
# PlotLab
# ============================================================

class PlotLabApp:

    def __init__(
        self,
        root,
    ):
        self.root = root
        configure_theme(
            root
        )
        self.root.title(
            "PlotLab — phystools"
        )
        self.root.geometry(
            "1450x900"
        )
        self.root.minsize(
            1024,
            680,
        )

        # ----------------------------------------------------
        # State
        # ----------------------------------------------------

        self.records = []
        self.selected_index = None
        self._loading_series = False
        self.redraw_job = None
        self._pending_series_change = False
        self._exporting = False
        self.ax = None
        self.axes = []
        self._hover_artists = {}
        self._last_plot_error = None
        self._tree_drag_item = None
        self.annotations = []
        self.inset_regions = []
        self._rectangle_selector = None
        self._annotation_mode = None
        self._pending_arrow = None
        self._annotation_artist_map = {}
        self._dragging_annotation = None
        self.uncertainty_bands = []
        self._panel_configs = {}
        self._editing_panel = None
        self._loaded_plot_controls = None
        self._plot_colors = {}
        self._legend_order = ()
        self.panel_target = tk.StringVar(root, "Figure defaults")

        # ----------------------------------------------------
        # UI
        # ----------------------------------------------------

        self._configure_additional_styles()
        self._create_variables()
        self._figure_config = asdict(self._get_plot_config())
        self._loaded_plot_controls = dict(self._figure_config)
        self._build_ui()
        self._connect_traces()

        # ----------------------------------------------------
        # Shortcuts
        # ----------------------------------------------------

        self.root.bind(
            "<Control-o>",
            lambda event:
                self.load_files(),
        )
        self.root.bind(
            "<Control-s>",
            lambda event:
                self.export_current_figure(),
        )
        self.root.bind(
            "<Control-Shift-s>",
            lambda event: self.save_project(),
        )
        self.root.bind(
            "<Control-Shift-o>",
            lambda event: self.load_project(),
        )
        self.root.bind(
            "<Delete>",
            lambda event:
                self.remove_selected_series(),
        )
        self._redraw()

    # ========================================================
    # Additional styles
    # ========================================================

    def _configure_additional_styles(
        self
    ):
        style = ttk.Style(
            self.root
        )
        style.configure(
            "PlotLab.Treeview",
            rowheight=28,
            background=PALETTE["surface"],
            fieldbackground=PALETTE["surface"],
            foreground=PALETTE["text"],
        )

    # ========================================================
    # Variables
    # ========================================================

    def _create_variables(
        self
    ):

        # ====================================================
        # Selected series
        # ====================================================

        self.series_name = (
            tk.StringVar()
        )
        self.function_info_var = tk.StringVar(value="")
        self.series_visible = (
            tk.BooleanVar(
                value=True
            )
        )
        self.series_kind = (
            tk.StringVar(
                value="line"
            )
        )
        self.series_kind_display = tk.StringVar(value="Solo línea")
        self.x_column_var = (
            tk.StringVar()
        )
        self.y_column_var = (
            tk.StringVar()
        )

        # ----------------------------------------------------
        # Transform
        # ----------------------------------------------------

        self.x_scale_var = (
            tk.StringVar(
                value="1.0"
            )
        )
        self.y_scale_var = (
            tk.StringVar(
                value="1.0"
            )
        )
        self.normalization_var = (
            tk.StringVar(
                value="none"
            )
        )
        self.normalization_value_var = (
            tk.StringVar()
        )
        self.normalization_x_var = (
            tk.StringVar(
                value="0.0"
            )
        )

        # ----------------------------------------------------
        # Appearance
        # ----------------------------------------------------

        self.linewidth_var = tk.StringVar()
        self.linestyle_var = tk.StringVar(value="auto")
        self.marker_var = (
            tk.StringVar(
                value="o"
            )
        )
        self.marker_size_var = (
            tk.StringVar(
                value="42"
            )
        )
        self.alpha_var = (
            tk.StringVar(
                value="1.0"
            )
        )
        self.series_color_var = tk.StringVar(value="")

        # ====================================================
        # Global plot configuration
        # ====================================================

        self.xlabel_var = (
            tk.StringVar(
                value=r"$eB\;[\mathrm{GeV}^2]$"
            )
        )
        self.ylabel_var = (
            tk.StringVar(
                value="y"
            )
        )
        self.title_var = (
            tk.StringVar()
        )
        self.xlabel_size_var = tk.StringVar(value="")
        self.ylabel_size_var = tk.StringVar(value="")
        self.title_size_var = tk.StringVar(value="")
        self.tick_size_var = tk.StringVar(value="")
        self.xlabel_position_var = tk.StringVar(value="")
        self.ylabel_position_var = tk.StringVar(value="")
        self.title_position_var = tk.StringVar(value="")
        width, height = PRESET_FORMATS[DEFAULT_STYLE][0]
        self.figure_width_var = tk.StringVar(value=f"{width:g}")
        self.figure_height_var = tk.StringVar(value=f"{height:g}")
        self.export_dpi_var = tk.StringVar(value="300")

        # ----------------------------------------------------
        # Limits
        # ----------------------------------------------------

        self.xmin_var = (
            tk.StringVar()
        )
        self.xmax_var = (
            tk.StringVar()
        )
        self.ymin_var = (
            tk.StringVar()
        )
        self.ymax_var = (
            tk.StringVar()
        )

        # ----------------------------------------------------
        # Scale
        # ----------------------------------------------------

        self.x_axis_scale_var = (
            tk.StringVar(
                value="linear"
            )
        )
        self.y_axis_scale_var = (
            tk.StringVar(
                value="linear"
            )
        )

        # ----------------------------------------------------
        # Legend
        # ----------------------------------------------------

        self.legend_var = (
            tk.StringVar(
                value="inside"
            )
        )
        self.legend_location_var = tk.StringVar(value="best")
        self.legend_anchor_x_var = tk.StringVar(value="")
        self.legend_anchor_y_var = tk.StringVar(value="")
        self.legend_size_var = tk.StringVar(value="")
        self.legend_columns_var = tk.StringVar(value="1")
        self.legend_title_var = tk.StringVar(value="")
        self.legend_frame_var = tk.BooleanVar(value=STYLE_PRESETS[DEFAULT_STYLE]["legend.frameon"])
        self.line_palette_var = tk.StringVar(value="Okabe–Ito (lines)")

        # ----------------------------------------------------
        # Style
        # ----------------------------------------------------

        self.style_var = (
            tk.StringVar(
                value=DEFAULT_STYLE
            )
        )

        # ----------------------------------------------------
        # Misc
        # ----------------------------------------------------

        self.grid_var = (
            tk.BooleanVar(
                value=False
            )
        )
        self.minor_ticks_var = (
            tk.BooleanVar(
                value=STYLE_PRESETS[DEFAULT_STYLE]["xtick.minor.visible"]
            )
        )

        self.subplot_rows_var = tk.StringVar(value="1")
        self.subplot_columns_var = tk.StringVar(value="1")
        self.share_x_var = tk.BooleanVar(value=False)
        self.share_y_var = tk.BooleanVar(value=False)
        self.subplot_index_var = tk.StringVar(value="1")

    # ========================================================
    # Trace variables
    # ========================================================

    def _connect_traces(
        self
    ):

        # ----------------------------------------------------
        # Per-series
        # ----------------------------------------------------

        series_variables = [
            self.series_name,
            self.x_scale_var,
            self.y_scale_var,
            self.normalization_value_var,
            self.normalization_x_var,
            self.linewidth_var,
            self.marker_size_var,
            self.alpha_var,
            self.series_color_var,
        ]
        for variable in (
            series_variables
        ):
            variable.trace_add(
                "write",
                lambda *_:
                    self.schedule_redraw(
                        series_changed=True
                    ),
            )

        # ----------------------------------------------------
        # Global
        # ----------------------------------------------------

        global_variables = [
            self.xlabel_var,
            self.ylabel_var,
            self.title_var,
            self.xlabel_size_var,
            self.ylabel_size_var,
            self.title_size_var,
            self.tick_size_var,
            self.xlabel_position_var,
            self.ylabel_position_var,
            self.title_position_var,
            self.figure_width_var,
            self.figure_height_var,
            self.line_palette_var,
            self.legend_anchor_x_var,
            self.legend_anchor_y_var,
            self.legend_size_var,
            self.legend_columns_var,
            self.legend_title_var,
            self.xmin_var,
            self.xmax_var,
            self.ymin_var,
            self.ymax_var,
            self.subplot_rows_var,
            self.subplot_columns_var,
        ]
        for variable in (
            global_variables
        ):
            variable.trace_add(
                "write",
                lambda *_:
                    self.schedule_redraw()
            )

    # ========================================================
    # Main UI
    # ========================================================

    def _build_ui(self):
        self._build_header()
        self.workspace, self.sidebar, self.plot_frame = build_workspace(self.root, sidebar_width=460)
        self._build_sidebar()
        self._build_plot_area()

    # ========================================================
    # Header
    # ========================================================

    def _build_header(self):
        build_header(self.root, "PlotLab", "PHYSICS TOOLKIT   /   Scientific figure editor",
                     (("Open project…", self.load_project), ("Export figure…", self.export_current_figure)))

    # ========================================================
    # Sidebar
    # ========================================================

    def _build_sidebar(self):
        self.sidebar.rowconfigure(0, weight=1)
        self.sidebar.columnconfigure(0, weight=1)
        self.notebook = ttk.Notebook(self.sidebar)
        self.notebook.grid(row=0, column=0, sticky="nsew")
        series = add_control_tab(self.notebook, "Series")
        figure = add_control_tab(self.notebook, "Figure")
        tools = add_control_tab(self.notebook, "Tools")
        export = add_control_tab(self.notebook, "Export")
        self._build_series_list(series)
        self._build_series_data_controls(series)
        self._build_series_transform_controls(series)
        self._build_series_appearance_controls(series)
        figure_settings = self._build_panel_controls(figure)
        self._build_label_controls(figure_settings)
        self._build_axis_controls(figure_settings)
        self._build_style_controls(figure_settings)
        self._build_annotation_controls(tools)
        self._build_zoom_controls(tools)
        self._build_subplot_controls(tools)
        self._build_uncertainty_controls(tools)
        self._build_export_controls(export)

    # ========================================================
    # Series list
    # ========================================================

    def _build_panel_controls(self, parent):
        box = ttk.LabelFrame(parent, text="Settings target", padding=10, style="Card.TLabelframe")
        box.grid(row=0, column=0, sticky="ew", padx=8, pady=8)
        box.columnconfigure(0, weight=1)
        self.panel_target_combo = ttk.Combobox(box, textvariable=self.panel_target, values=("Figure defaults", "Panel 1"), state="readonly")
        self.panel_target_combo.grid(row=0, column=0, sticky="ew")
        self.panel_target_combo.bind("<<ComboboxSelected>>", self._switch_panel_target)
        ttk.Button(box, text="Reset this panel to figure defaults", command=self.reset_panel_settings).grid(row=1, column=0, sticky="ew", pady=(8, 0))
        ttk.Label(box, text="Choose a panel to edit its axes, title and legend independently. Figure defaults apply to panels without custom settings.",
                  style="Muted.TLabel", wraplength=330).grid(row=2, column=0, sticky="w", pady=(8, 0))
        actions = ttk.Frame(box, style="Surface.TFrame")
        actions.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        actions.columnconfigure((0, 1), weight=1)
        self.plot_colors_button = ttk.Button(actions, text="Plot colors…", command=self.edit_plot_colors)
        self.plot_colors_button.grid(row=0, column=0, sticky="ew", padx=(0, 3))
        self.legend_order_button = ttk.Button(actions, text="Legend order…", command=self.edit_legend_order)
        self.legend_order_button.grid(row=0, column=1, sticky="ew", padx=(3, 0))
        settings = ttk.Frame(parent, style="Sidebar.TFrame")
        settings.grid(row=1, column=0, sticky="ew")
        settings.columnconfigure(0, weight=1)
        return settings

    def _get_figure_config(self):
        current = asdict(self._get_plot_config())
        if self._editing_panel is None:
            self._figure_config = current
        elif any(value != self._loaded_plot_controls.get(key) for key, value in current.items() if key != "figsize"):
            self._panel_configs[self._editing_panel] = current
        # Physical figure dimensions belong to the whole export, regardless of target.
        self._figure_config["figsize"] = current["figsize"]
        return PlotConfig(**self._figure_config)

    def _panel_config(self, index, defaults=None):
        return panel_config(index, defaults or PlotConfig(**self._figure_config), self._panel_configs)

    def _switch_panel_target(self, _event=None):
        previous = self._editing_panel
        try:
            defaults = self._get_figure_config()
            label = self.panel_target.get()
            target = None if label == "Figure defaults" else int(label.split()[-1]) - 1
            self._set_panel_target(target, defaults=defaults)
        except (ValueError, KeyError) as exc:
            self.panel_target.set("Figure defaults" if previous is None else f"Panel {previous+1}")
            self.plot_info.configure(text=f"Finish or correct the current settings first: {exc}", style="Status.Warning.TLabel")

    def _set_panel_target(self, target, defaults=None):
        defaults = defaults or self._get_figure_config()
        config = defaults if target is None else self._panel_config(target, defaults)
        controls = asdict(config)
        if target is not None:
            controls["colors"] = self._panel_configs.get(target, {}).get("colors", {})
        self._editing_panel = target
        self.panel_target.set("Figure defaults" if target is None else f"Panel {target+1}")
        loading = self._loading_series
        self._loading_series = True
        try:
            self._restore_plot_controls(controls, int(self.export_dpi_var.get()))
            self._loaded_plot_controls = asdict(self._get_plot_config())
        finally:
            self._loading_series = loading
        self.schedule_redraw()

    def reset_panel_settings(self):
        if self._editing_panel is None:
            self.plot_info.configure(text="Choose a specific panel to reset.", style="Status.Warning.TLabel")
            return
        defaults = self._get_figure_config()
        self._panel_configs.pop(self._editing_panel, None)
        self._set_panel_target(self._editing_panel, defaults=defaults)

    def _refresh_panel_targets(self, count):
        self.panel_target_combo.configure(values=("Figure defaults", *(f"Panel {i+1}" for i in range(count))))
        if self._editing_panel is not None and self._editing_panel >= count:
            self._set_panel_target(None)

    def edit_plot_colors(self):
        dialog = PlotColorsDialog(self.root, self._plot_colors, inherit=self._editing_panel is not None)
        self.root.wait_window(dialog)
        if dialog.result is not None:
            self._plot_colors = dialog.result
            self.schedule_redraw()

    def edit_legend_order(self):
        if self.redraw_job is not None:
            self.root.after_cancel(self.redraw_job)
        self._redraw()
        if self._last_plot_error is not None:
            return
        entries = {}
        for panel, ax in enumerate(self.axes):
            if self._editing_panel is not None and panel != self._editing_panel:
                continue
            handles, labels = ax.get_legend_handles_labels()
            for handle, label in zip(handles, labels):
                entry_id = handle.get_gid()
                if entry_id is None:
                    continue
                source = "Curve"
                if entry_id.startswith("band-"):
                    source = "Band"
                if len(self.axes) > 1:
                    source = f"Panel {panel + 1} · {source}"
                entries[entry_id] = (label, source)
        if not entries:
            messagebox.showinfo("Legend order", "Add a visible curve or band first.", parent=self.root)
            return
        dialog = LegendOrderDialog(self.root, entries, self._legend_order)
        self.root.wait_window(dialog)
        if dialog.result is not None:
            self._legend_order = dialog.result
            self.schedule_redraw()

    def _build_series_list(
        self,
        parent,
    ):
        box = ttk.LabelFrame(
            parent,
            text="Datasets",
            padding=10,
            style="Card.TLabelframe",
        )
        box.grid(
            row=0,
            column=0,
            sticky="ew",
            padx=8,
            pady=8,
        )
        box.columnconfigure(
            0,
            weight=1,
        )
        box.columnconfigure(1, weight=1)

        # ----------------------------------------------------
        # Buttons
        # ----------------------------------------------------

        buttons = ttk.Frame(
            box,
            style="Surface.TFrame",
        )
        buttons.grid(
            row=1,
            column=0,
            columnspan=2,
            sticky="ew",
            pady=(
                0,
                8,
            ),
        )
        buttons.columnconfigure(0, weight=1)
        buttons.columnconfigure(1, weight=1)
        ttk.Button(
            buttons,
            text="+ Add CSV",
            command=self.load_files,
            style="Primary.TButton",
        ).grid(
            row=0,
            column=0,
            sticky="ew",
            padx=(
                0,
                3,
            ),
        )
        ttk.Button(
            buttons,
            text="+ Function",
            command=self.add_function,
        ).grid(row=0, column=1, sticky="ew", padx=(3, 0))
        ttk.Button(
            buttons,
            text="Calculate…",
            command=self.add_calculated_series,
            style="Secondary.TButton",
        ).grid(row=1, column=0, sticky="ew", padx=(0, 3), pady=(5, 0))
        self.combine_functions_button = ttk.Button(
            buttons,
            text="Combine functions…",
            command=self.combine_functions,
            style="Secondary.TButton",
            state="disabled",
        )
        self.combine_functions_button.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        ttk.Button(
            buttons,
            text="Load FitLab…",
            command=self.load_fitlab_function,
        ).grid(row=1, column=1, sticky="ew", padx=(3, 0), pady=(5, 0))
        ttk.Button(
            buttons,
            text="Remove",
            command=(
                self.remove_selected_series
            ),
            style="Secondary.TButton",
        ).grid(
            row=3,
            column=0,
            sticky="ew",
            padx=(
                0,
                3,
            ),
            pady=(4, 0),
        )
        order_buttons = ttk.Frame(buttons)
        order_buttons.grid(row=3, column=1, sticky="ew", padx=(3, 0), pady=(4, 0))
        order_buttons.columnconfigure(0, weight=1)
        order_buttons.columnconfigure(1, weight=1)
        ttk.Button(order_buttons, text="↑ Up", command=lambda: self.move_selected_series(-1)).grid(
            row=0, column=0, sticky="ew", padx=(0, 2),
        )
        ttk.Button(order_buttons, text="↓ Down", command=lambda: self.move_selected_series(1)).grid(
            row=0, column=1, sticky="ew", padx=(2, 0),
        )

        # ----------------------------------------------------
        # Tree
        # ----------------------------------------------------

        self.series_tree = ttk.Treeview(
            box,
            columns=("type", "visible", "panel"),
            show="tree headings",
            height=4,
            style="PlotLab.Treeview",
        )
        self.series_tree.heading(
            "#0",
            text="Series",
        )
        self.series_tree.heading(
            "type",
            text="Type",
        )
        self.series_tree.heading(
            "visible",
            text="Visible",
        )
        self.series_tree.heading("panel", text="Panel")
        self.series_tree.column(
            "#0",
            width=160,
            minwidth=90,
            stretch=True,
        )
        self.series_tree.column(
            "type",
            width=75,
            minwidth=55,
            anchor="center",
        )
        self.series_tree.column(
            "visible",
            width=55,
            minwidth=50,
            anchor="center",
        )
        self.series_tree.column("panel", width=45, minwidth=40, anchor="center", stretch=False)
        self.series_tree.grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="ew",
            pady=(0, 10),
        )
        series_scrollbar = ttk.Scrollbar(box, orient="vertical", command=self.series_tree.yview)
        series_scrollbar.grid(row=0, column=2, sticky="ns", pady=(0, 10))
        self.series_tree.configure(yscrollcommand=series_scrollbar.set)
        self.series_tree.bind(
            "<<TreeviewSelect>>",
            self._on_tree_selection,
        )
        self.series_tree.bind("<ButtonPress-1>", self._tree_drag_start, add="+")
        self.series_tree.bind("<ButtonRelease-1>", self._tree_drag_end, add="+")

    # ========================================================
    # Data columns
    # ========================================================

    def _build_series_data_controls(
        self,
        parent,
    ):
        box = ttk.LabelFrame(
            parent,
            text="Selected series",
            padding=10,
            style="Card.TLabelframe",
        )
        box.grid(
            row=1,
            column=0,
            sticky="ew",
            padx=8,
            pady=8,
        )
        box.columnconfigure(
            1,
            weight=1,
        )

        # ----------------------------------------------------
        # Name
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Name",
        ).grid(
            row=0,
            column=0,
            sticky="w",
        )
        ttk.Entry(
            box,
            textvariable=(
                self.series_name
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

        # ----------------------------------------------------
        # Visible
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Visible",
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=(
                7,
                0,
            ),
        )
        ttk.Checkbutton(
            box,
            variable=(
                self.series_visible
            ),
            command=lambda:
                self.schedule_redraw(
                    series_changed=True
                ),
        ).grid(
            row=1,
            column=1,
            sticky="w",
            padx=(
                8,
                0,
            ),
            pady=(
                7,
                0,
            ),
        )

        # ----------------------------------------------------
        # Kind
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Cómo dibujar",
        ).grid(
            row=2,
            column=0,
            sticky="w",
            pady=(
                7,
                0,
            ),
        )
        kind_combo = ttk.Combobox(
            box,
            textvariable=self.series_kind_display,
            values=(
                "Solo línea",
                "Línea + puntos",
                "Solo puntos",
            ),
            state="readonly",
        )
        kind_combo.grid(
            row=2,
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
        kind_combo.bind(
            "<<ComboboxSelected>>",
            self._on_series_kind_selected,
        )

        # ----------------------------------------------------
        # X column
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="X column",
        ).grid(
            row=3,
            column=0,
            sticky="w",
            pady=(
                7,
                0,
            ),
        )
        self.x_column_combo = (
            ttk.Combobox(
                box,
                textvariable=(
                    self.x_column_var
                ),
                state="readonly",
            )
        )
        self.x_column_combo.grid(
            row=3,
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
        self.x_column_combo.bind(
            "<<ComboboxSelected>>",
            lambda event:
                self.schedule_redraw(
                    series_changed=True
                ),
        )

        # ----------------------------------------------------
        # Y column
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Y column",
        ).grid(
            row=4,
            column=0,
            sticky="w",
            pady=(
                7,
                0,
            ),
        )
        self.y_column_combo = (
            ttk.Combobox(
                box,
                textvariable=(
                    self.y_column_var
                ),
                state="readonly",
            )
        )
        self.y_column_combo.grid(
            row=4,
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
        self.y_column_combo.bind(
            "<<ComboboxSelected>>",
            lambda event:
                self.schedule_redraw(
                    series_changed=True
                ),
        )
        self.add_columns_button = ttk.Button(
            box,
            text="Add more Y columns from this file…",
            command=self.add_columns_from_selected_file,
        )
        self.add_columns_button.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        self.edit_function_button = ttk.Button(
            box,
            text="Edit function…",
            command=self.edit_selected_function,
        )
        self.edit_function_button.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        self.calculate_function_button = ttk.Button(
            box,
            text="Calculate with function…",
            command=self.calculate_selected_function,
        )
        self.calculate_function_button.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        self.calculate_function_button.configure(state="disabled")
        self.edit_calculation_button = ttk.Button(
            box,
            text="Edit calculation…",
            command=self.edit_selected_calculation,
        )
        self.edit_calculation_button.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        ttk.Label(
            box,
            textvariable=self.function_info_var,
            style="Muted.TLabel",
            wraplength=350,
        ).grid(row=9, column=0, columnspan=2, sticky="w", pady=(5, 0))
        ttk.Label(box, text="Panel").grid(row=10, column=0, sticky="w", pady=(7, 0))
        self.subplot_combo = ttk.Combobox(box, textvariable=self.subplot_index_var, state="readonly", width=8)
        self.subplot_combo.grid(row=10, column=1, sticky="ew", padx=(8, 0), pady=(7, 0))
        self.subplot_combo.bind("<<ComboboxSelected>>", self._on_subplot_selected)

    # ========================================================
    # Series transforms
    # ========================================================

    def _build_series_transform_controls(
        self,
        parent,
    ):
        box = ttk.LabelFrame(
            parent,
            text="Transform",
            padding=10,
            style="Card.TLabelframe",
        )
        box.grid(
            row=2,
            column=0,
            sticky="ew",
            padx=8,
            pady=8,
        )
        box.columnconfigure(
            1,
            weight=1,
        )

        # ----------------------------------------------------
        # X scale
        # ----------------------------------------------------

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
                self.x_scale_var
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

        # ----------------------------------------------------
        # Y scale
        # ----------------------------------------------------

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
                self.y_scale_var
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

        # ----------------------------------------------------
        # Normalize
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Normalize",
        ).grid(
            row=2,
            column=0,
            sticky="w",
            pady=(
                7,
                0,
            ),
        )
        normalization_combo = (
            ttk.Combobox(
                box,
                textvariable=(
                    self.normalization_var
                ),
                values=(
                    "none",
                    "first",
                    "value",
                    "at_x",
                ),
                state="readonly",
            )
        )
        normalization_combo.grid(
            row=2,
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
        normalization_combo.bind(
            "<<ComboboxSelected>>",
            lambda event:
                self.schedule_redraw(
                    series_changed=True
                ),
        )

        # ----------------------------------------------------
        # Normalization value
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Reference value",
        ).grid(
            row=3,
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
                self.normalization_value_var
            ),
        ).grid(
            row=3,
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

        # ----------------------------------------------------
        # Normalization x
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Reference x",
        ).grid(
            row=4,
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
                self.normalization_x_var
            ),
        ).grid(
            row=4,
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
        ttk.Label(
            box,
            text=(
                "For F(x)/F(0): "
                "Normalize = at_x, Reference x = 0"
            ),
            style="Muted.TLabel",
            wraplength=340,
        ).grid(
            row=5,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(
                8,
                0,
            ),
        )

    # ========================================================
    # Series appearance
    # ========================================================

    def _build_series_appearance_controls(
        self,
        parent,
    ):
        box = ttk.LabelFrame(
            parent,
            text="Appearance",
            padding=10,
            style="Card.TLabelframe",
        )
        box.grid(
            row=3,
            column=0,
            sticky="ew",
            padx=8,
            pady=8,
        )
        box.columnconfigure(
            1,
            weight=1,
        )

        # ----------------------------------------------------
        # Line width
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Line width (pt)",
        ).grid(
            row=0,
            column=0,
            sticky="w",
        )
        ttk.Entry(
            box,
            textvariable=(
                self.linewidth_var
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

        # ----------------------------------------------------
        # Line style
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Line style",
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=(
                7,
                0,
            ),
        )
        line_combo = ttk.Combobox(
            box,
            textvariable=(
                self.linestyle_var
            ),
            values=(
                "auto",
                "-",
                "--",
                "-.",
                ":",
            ),
            state="readonly",
        )
        line_combo.grid(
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
        line_combo.bind(
            "<<ComboboxSelected>>",
            lambda event:
                self.schedule_redraw(
                    series_changed=True
                ),
        )

        # ----------------------------------------------------
        # Marker
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Point shape",
        ).grid(
            row=2,
            column=0,
            sticky="w",
            pady=(
                7,
                0,
            ),
        )
        marker_combo = ttk.Combobox(
            box,
            textvariable=(
                self.marker_var
            ),
            values=(
                "o",
                "s",
                "^",
                "v",
                "D",
                "x",
                "+",
                "*",
                ".",
            ),
            state="readonly",
        )
        marker_combo.grid(
            row=2,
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
        marker_combo.bind(
            "<<ComboboxSelected>>",
            self._on_marker_selected,
        )

        # ----------------------------------------------------
        # Marker size
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Marker size",
        ).grid(
            row=3,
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
                self.marker_size_var
            ),
        ).grid(
            row=3,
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

        # ----------------------------------------------------
        # Alpha
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Alpha",
        ).grid(
            row=4,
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
                self.alpha_var
            ),
        ).grid(
            row=4,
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
        ttk.Label(box, text="Color").grid(row=5, column=0, sticky="w", pady=(7, 0))
        color_row = ttk.Frame(box, style="Surface.TFrame")
        color_row.grid(row=5, column=1, sticky="ew", padx=(8, 0), pady=(7, 0))
        color_row.columnconfigure(0, weight=1)
        ttk.Entry(color_row, textvariable=self.series_color_var).grid(row=0, column=0, sticky="ew")
        ttk.Button(color_row, text="Pick…", command=self.choose_series_color).grid(
            row=0, column=1, padx=(5, 0),
        )
        ttk.Label(box, text="Leave width blank to use the preset. Auto uses different line patterns.",
                  style="Muted.TLabel", wraplength=320).grid(row=6, column=0, columnspan=2, sticky="w", pady=(8, 0))

    # ========================================================
    # Global labels
    # ========================================================

    def _build_label_controls(
        self,
        parent,
    ):
        box = ttk.LabelFrame(
            parent,
            text="Labels",
            padding=10,
            style="Card.TLabelframe",
        )
        box.grid(
            row=0,
            column=0,
            sticky="ew",
            padx=8,
            pady=8,
        )
        box.columnconfigure(
            1,
            weight=1,
        )
        values = (
            (
                "X label",
                self.xlabel_var,
            ),
            (
                "Y label",
                self.ylabel_var,
            ),
            (
                "Title",
                self.title_var,
            ),
            ("X label size", self.xlabel_size_var),
            ("Y label size", self.ylabel_size_var),
            ("Title size", self.title_size_var),
            ("Tick label size", self.tick_size_var),
            ("X label position (x, y)", self.xlabel_position_var),
            ("Y label position (x, y)", self.ylabel_position_var),
            ("Title position (x, y)", self.title_position_var),
        )
        for row, (
            label,
            variable,
        ) in enumerate(values):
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
        ttk.Label(
            box,
            text="Positions use axes coordinates; leave blank for the default.",
            style="Muted.TLabel",
            wraplength=350,
        ).grid(row=len(values), column=0, columnspan=2, sticky="w", pady=(8, 0))

    # ========================================================
    # Axis controls
    # ========================================================

    def _build_axis_controls(
        self,
        parent,
    ):
        box = ttk.LabelFrame(
            parent,
            text="Axes",
            padding=10,
            style="Card.TLabelframe",
        )
        box.grid(
            row=1,
            column=0,
            sticky="ew",
            padx=8,
            pady=8,
        )
        box.columnconfigure(
            1,
            weight=1,
        )
        box.columnconfigure(
            2,
            weight=1,
        )

        # ----------------------------------------------------
        # X scale
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="X scale",
        ).grid(
            row=0,
            column=0,
            sticky="w",
        )
        x_scale_combo = ttk.Combobox(
            box,
            textvariable=(
                self.x_axis_scale_var
            ),
            values=(
                "linear",
                "log",
            ),
            state="readonly",
        )
        x_scale_combo.grid(
            row=0,
            column=1,
            columnspan=2,
            sticky="ew",
            padx=(
                8,
                0,
            ),
        )
        x_scale_combo.bind(
            "<<ComboboxSelected>>",
            lambda event:
                self.schedule_redraw(),
        )

        # ----------------------------------------------------
        # Y scale
        # ----------------------------------------------------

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
        y_scale_combo = ttk.Combobox(
            box,
            textvariable=(
                self.y_axis_scale_var
            ),
            values=(
                "linear",
                "log",
            ),
            state="readonly",
        )
        y_scale_combo.grid(
            row=1,
            column=1,
            columnspan=2,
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
        y_scale_combo.bind(
            "<<ComboboxSelected>>",
            lambda event:
                self.schedule_redraw(),
        )

        # ----------------------------------------------------
        # X limits
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="X limits",
        ).grid(
            row=2,
            column=0,
            sticky="w",
            pady=(
                10,
                0,
            ),
        )
        ttk.Entry(
            box,
            textvariable=(
                self.xmin_var
            ),
        ).grid(
            row=2,
            column=1,
            sticky="ew",
            padx=(
                8,
                3,
            ),
            pady=(
                10,
                0,
            ),
        )
        ttk.Entry(
            box,
            textvariable=(
                self.xmax_var
            ),
        ).grid(
            row=2,
            column=2,
            sticky="ew",
            padx=(
                3,
                0,
            ),
            pady=(
                10,
                0,
            ),
        )

        # ----------------------------------------------------
        # Y limits
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Y limits",
        ).grid(
            row=3,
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
                self.ymin_var
            ),
        ).grid(
            row=3,
            column=1,
            sticky="ew",
            padx=(
                8,
                3,
            ),
            pady=(
                7,
                0,
            ),
        )
        ttk.Entry(
            box,
            textvariable=(
                self.ymax_var
            ),
        ).grid(
            row=3,
            column=2,
            sticky="ew",
            padx=(
                3,
                0,
            ),
            pady=(
                7,
                0,
            ),
        )
        ttk.Label(
            box,
            text="Leave both limits empty for automatic scaling.",
            style="Muted.TLabel",
        ).grid(
            row=4,
            column=0,
            columnspan=3,
            sticky="w",
            pady=(
                7,
                0,
            ),
        )

    # ========================================================
    # Style controls
    # ========================================================

    def _update_preset_hint(self, *_args):
        name = self.style_var.get()
        preset_format = PRESET_FORMATS.get(name)
        self.preset_size_button.configure(state="normal" if preset_format else "disabled")
        if preset_format is None:
            self.preset_hint.configure(text="Custom style. Set the physical dimensions in Export.")
            return
        (width, height), description = preset_format
        preset = STYLE_PRESETS[name]
        self.preset_hint.configure(text=(
            f"{description}\n"
            f"{width:g} × {height:g} in · Axis labels {preset['axes.labelsize']:g} pt\n"
            f"Tick labels / legend {preset['xtick.labelsize']:g} pt"
        ))

    def _apply_style_preset(self, _event=None):
        name = self.style_var.get()
        if name in PRESET_FORMATS:
            preset = STYLE_PRESETS[name]
            self.minor_ticks_var.set(preset["xtick.minor.visible"])
            self.legend_frame_var.set(preset["legend.frameon"])
        self.schedule_redraw()

    def _apply_preset_size(self):
        preset_format = PRESET_FORMATS.get(self.style_var.get())
        if preset_format is not None:
            (width, height), _description = preset_format
            self.figure_width_var.set(f"{width:g}")
            self.figure_height_var.set(f"{height:g}")

    def _build_style_controls(
        self,
        parent,
    ):
        box = ttk.LabelFrame(
            parent,
            text="Style",
            padding=10,
            style="Card.TLabelframe",
        )
        box.grid(
            row=2,
            column=0,
            sticky="ew",
            padx=8,
            pady=8,
        )
        box.columnconfigure(
            1,
            weight=1,
        )

        # ----------------------------------------------------
        # Preset
        # ----------------------------------------------------

        preset_controls = ttk.Frame(box, style="Surface.TFrame")
        preset_controls.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 5))
        preset_controls.columnconfigure(1, weight=1)
        ttk.Label(preset_controls, text="Preset").grid(row=0, column=0, sticky="w")
        style_combo = ttk.Combobox(
            preset_controls,
            textvariable=(
                self.style_var
            ),
            values=(
                style_names()
            ),
            state="readonly",
        )
        style_combo.grid(
            row=0,
            column=1,
            sticky="ew",
            padx=(
                8,
                0,
            ),
        )
        self.style_combo = style_combo
        style_combo.bind("<<ComboboxSelected>>", self._apply_style_preset)
        self.preset_hint = ttk.Label(preset_controls, style="Muted.TLabel", wraplength=325, justify="left")
        self.preset_hint.grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 5))
        self.preset_size_button = ttk.Button(preset_controls, text="Use suggested export size",
                                             command=self._apply_preset_size)
        self.preset_size_button.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.style_var.trace_add("write", self._update_preset_hint)
        self._update_preset_hint()

        # ----------------------------------------------------
        # Legend
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Legend",
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=(
                7,
                0,
            ),
        )
        legend_combo = ttk.Combobox(
            box,
            textvariable=(
                self.legend_var
            ),
            values=(
                "inside",
                "outside",
                "none",
            ),
            state="readonly",
        )
        legend_combo.grid(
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
        legend_combo.bind(
            "<<ComboboxSelected>>",
            lambda event:
                self.schedule_redraw(),
        )

        # ----------------------------------------------------
        # Grid
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Grid",
        ).grid(
            row=2,
            column=0,
            sticky="w",
            pady=(
                7,
                0,
            ),
        )
        ttk.Checkbutton(
            box,
            variable=(
                self.grid_var
            ),
            command=(
                self.schedule_redraw
            ),
        ).grid(
            row=2,
            column=1,
            sticky="w",
            padx=(
                8,
                0,
            ),
            pady=(
                7,
                0,
            ),
        )

        # ----------------------------------------------------
        # Minor ticks
        # ----------------------------------------------------

        ttk.Label(
            box,
            text="Minor ticks",
        ).grid(
            row=3,
            column=0,
            sticky="w",
            pady=(
                7,
                0,
            ),
        )
        ttk.Checkbutton(
            box,
            variable=(
                self.minor_ticks_var
            ),
            command=(
                self.schedule_redraw
            ),
        ).grid(
            row=3,
            column=1,
            sticky="w",
            padx=(
                8,
                0,
            ),
            pady=(
                7,
                0,
            ),
        )

        ttk.Label(box, text="Legend position").grid(row=4, column=0, sticky="w", pady=(10, 0))
        legend_location = ttk.Combobox(
            box,
            textvariable=self.legend_location_var,
            values=(
                "best", "upper right", "upper left", "lower left", "lower right",
                "center left", "center right", "lower center", "upper center", "center",
            ),
            state="readonly",
        )
        legend_location.grid(row=4, column=1, sticky="ew", padx=(8, 0), pady=(10, 0))
        legend_location.bind("<<ComboboxSelected>>", lambda _event: self.schedule_redraw())

        ttk.Label(box, text="Legend anchor (x, y)").grid(row=5, column=0, sticky="w", pady=(7, 0))
        anchor = ttk.Frame(box, style="Surface.TFrame")
        anchor.grid(row=5, column=1, sticky="ew", padx=(8, 0), pady=(7, 0))
        anchor.columnconfigure(0, weight=1)
        anchor.columnconfigure(1, weight=1)
        ttk.Entry(anchor, textvariable=self.legend_anchor_x_var, width=7).grid(row=0, column=0, sticky="ew", padx=(0, 3))
        ttk.Entry(anchor, textvariable=self.legend_anchor_y_var, width=7).grid(row=0, column=1, sticky="ew", padx=(3, 0))

        for row, label, variable in (
            (6, "Legend font size", self.legend_size_var),
            (7, "Legend columns", self.legend_columns_var),
            (8, "Legend title", self.legend_title_var),
        ):
            ttk.Label(box, text=label).grid(row=row, column=0, sticky="w", pady=(7, 0))
            ttk.Entry(box, textvariable=variable).grid(row=row, column=1, sticky="ew", padx=(8, 0), pady=(7, 0))
        ttk.Checkbutton(
            box,
            text="Draw legend frame",
            variable=self.legend_frame_var,
            command=self.schedule_redraw,
        ).grid(row=9, column=1, sticky="w", padx=(8, 0), pady=(7, 0))
        ttk.Button(box, text="Save current style as…", command=self.save_current_style).grid(
            row=10, column=0, columnspan=2, sticky="ew", pady=(10, 0),
        )
        ttk.Button(box, text="Reset legend position", command=self.reset_legend_position).grid(
            row=11, column=0, columnspan=2, sticky="ew", pady=(6, 0),
        )
        ttk.Label(box, text="Line color preset").grid(row=12, column=0, sticky="w", pady=(10, 0))
        palette_combo = ttk.Combobox(
            box,
            textvariable=self.line_palette_var,
            values=tuple(LINE_COLOR_PRESETS),
            state="readonly",
        )
        palette_combo.grid(row=12, column=1, sticky="ew", padx=(8, 0), pady=(10, 0))
        palette_combo.bind("<<ComboboxSelected>>", lambda _event: self.schedule_redraw())
        ttk.Label(
            box,
            text="Qualitative palettes designed to distinguish series and support color-vision accessibility.",
            style="Muted.TLabel",
            wraplength=320,
        ).grid(row=13, column=0, columnspan=2, sticky="w", pady=(3, 0))

    # ========================================================
    # Export controls
    # ========================================================

    def _build_export_controls(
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
            row=3,
            column=0,
            sticky="ew",
            padx=8,
            pady=8,
        )
        box.columnconfigure(
            0,
            weight=1,
        )
        ttk.Label(box, text="Figure size (inches)").grid(row=0, column=0, sticky="w")
        dimensions = ttk.Frame(box, style="Surface.TFrame")
        dimensions.grid(row=1, column=0, sticky="ew", pady=(4, 8))
        dimensions.columnconfigure(0, weight=1)
        dimensions.columnconfigure(1, weight=1)
        ttk.Label(dimensions, text="Width").grid(row=0, column=0, sticky="w")
        ttk.Label(dimensions, text="Height").grid(row=0, column=1, sticky="w")
        ttk.Entry(dimensions, textvariable=self.figure_width_var).grid(row=1, column=0, sticky="ew", padx=(0, 3))
        ttk.Entry(dimensions, textvariable=self.figure_height_var).grid(row=1, column=1, sticky="ew", padx=(3, 0))
        ttk.Label(box, text="PNG export resolution (dpi)").grid(row=2, column=0, sticky="w")
        ttk.Entry(box, textvariable=self.export_dpi_var).grid(row=3, column=0, sticky="ew", pady=(4, 8))
        project_buttons = ttk.Frame(box, style="Surface.TFrame")
        project_buttons.grid(row=4, column=0, sticky="ew", pady=(4, 8))
        project_buttons.columnconfigure(0, weight=1)
        project_buttons.columnconfigure(1, weight=1)
        ttk.Button(project_buttons, text="Save project", command=self.save_project).grid(
            row=0, column=0, sticky="ew", padx=(0, 3),
        )
        ttk.Button(project_buttons, text="Load project", command=self.load_project).grid(
            row=0, column=1, sticky="ew", padx=(3, 0),
        )
        ttk.Button(
            box,
            text="Export figure",
            command=(
                self.export_current_figure
            ),
            style="Primary.TButton",
        ).grid(
            row=5,
            column=0,
            sticky="ew",
        )
        ttk.Button(
            box,
            text="Preview PDF / SVG…",
            command=self.preview_export,
            style="Accent.TButton",
        ).grid(row=6, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(
            box,
            text="Batch export…",
            command=self.export_batch,
        ).grid(row=7, column=0, sticky="ew", pady=(6, 0))
        ttk.Label(
            box,
            text=(
                "PDF • SVG • PNG    "
                "Ctrl+S"
            ),
            style="Muted.TLabel",
        ).grid(
            row=8,
            column=0,
            sticky="w",
            pady=(
                7,
                0,
            ),
        )

    def _build_annotation_controls(self, parent):
        box = ttk.LabelFrame(parent, text="Annotations", padding=10, style="Card.TLabelframe")
        box.grid(row=4, column=0, sticky="ew", padx=8, pady=8)
        box.columnconfigure(0, weight=1)
        self.annotation_kind = tk.StringVar(value="text")
        ttk.Combobox(
            box, textvariable=self.annotation_kind,
            values=("text", "arrow", "vertical line", "horizontal line", "shaded region", "brace"),
            state="readonly",
        ).grid(row=0, column=0, sticky="ew")
        ttk.Button(box, text="Place on graph…", command=self.start_annotation_mode, style="Primary.TButton").grid(
            row=1, column=0, sticky="ew", pady=(6, 0),
        )
        ttk.Button(box, text="Clear annotations", command=self.clear_annotations).grid(
            row=2, column=0, sticky="ew", pady=(5, 0),
        )
        ttk.Label(box, text="Click to place labels and reference lines; drag to mark regions.", style="Muted.TLabel", wraplength=330).grid(
            row=3, column=0, sticky="w", pady=(6, 0),
        )
        self.annotation_text_combo = ttk.Combobox(box, state="readonly")
        self.annotation_text_combo.grid(row=4, column=0, sticky="ew", pady=(10, 0))
        self.edit_annotation_button = ttk.Button(
            box, text="Edit selected text…", command=self.edit_selected_annotation, state="disabled",
        )
        self.edit_annotation_button.grid(row=5, column=0, sticky="ew", pady=(5, 0))
        ttk.Label(box, text="Double-click text on the graph to edit its appearance and position.",
                  style="Muted.TLabel", wraplength=330).grid(row=6, column=0, sticky="w", pady=(6, 0))

    def _build_zoom_controls(self, parent):
        box = ttk.LabelFrame(parent, text="Zoom inset", padding=10, style="Card.TLabelframe")
        box.grid(row=5, column=0, sticky="ew", padx=8, pady=8)
        box.columnconfigure(0, weight=1)
        ttk.Label(box, text="Drag a rectangle on the plot to add a connected inset.", style="Muted.TLabel", wraplength=330).grid(
            row=0, column=0, sticky="w",
        )
        ttk.Button(box, text="Select zoom region…", command=self.start_zoom_selection, style="Accent.TButton").grid(
            row=1, column=0, sticky="ew", pady=(6, 0),
        )
        ttk.Button(box, text="Clear insets", command=self.clear_insets).grid(
            row=2, column=0, sticky="ew", pady=(5, 0),
        )

    def _build_subplot_controls(self, parent):
        box = ttk.LabelFrame(parent, text="Subplot grid", padding=10, style="Card.TLabelframe")
        box.grid(row=6, column=0, sticky="ew", padx=8, pady=8)
        box.columnconfigure(1, weight=1)
        ttk.Label(box, text="Rows").grid(row=0, column=0, sticky="w")
        ttk.Spinbox(box, from_=1, to=4, textvariable=self.subplot_rows_var, width=5).grid(row=0, column=1, sticky="ew", padx=(8, 0))
        ttk.Label(box, text="Columns").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Spinbox(box, from_=1, to=4, textvariable=self.subplot_columns_var, width=5).grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=(6, 0))
        ttk.Checkbutton(box, text="Share X axis", variable=self.share_x_var, command=self.schedule_redraw).grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Checkbutton(box, text="Share Y axis", variable=self.share_y_var, command=self.schedule_redraw).grid(row=3, column=0, columnspan=2, sticky="w", pady=(3, 0))
        ttk.Label(box, text="Assign each series to a panel in the Series tab.", style="Muted.TLabel", wraplength=330).grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 0))

    def _build_uncertainty_controls(self, parent):
        box = ttk.LabelFrame(parent, text="Uncertainty bands", padding=10, style="Card.TLabelframe")
        box.grid(row=7, column=0, sticky="ew", padx=8, pady=8)
        box.columnconfigure(0, weight=1)
        buttons = ttk.Frame(box, style="Surface.TFrame")
        buttons.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        buttons.columnconfigure(0, weight=1)
        buttons.columnconfigure(1, weight=1)
        buttons.columnconfigure(2, weight=1)
        ttk.Button(buttons, text="Add band…", command=self.add_uncertainty_band, style="Accent.TButton").grid(row=0, column=0, sticky="ew", padx=(0, 3))
        self.edit_band_button = ttk.Button(buttons, text="Edit band…", command=self.edit_uncertainty_band, state="disabled")
        self.edit_band_button.grid(row=0, column=1, sticky="ew", padx=3)
        self.remove_band_button = ttk.Button(buttons, text="Remove", command=self.remove_uncertainty_band, style="Secondary.TButton", state="disabled")
        self.remove_band_button.grid(row=0, column=2, sticky="ew", padx=(3, 0))
        self.bands_tree = ttk.Treeview(box, columns=("color", "alpha"), show="tree headings", height=4, selectmode="browse", style="PlotLab.Treeview")
        self.bands_tree.heading("#0", text="Band / curves")
        self.bands_tree.heading("color", text="Color")
        self.bands_tree.heading("alpha", text="Opacity")
        self.bands_tree.column("#0", width=205, stretch=True)
        self.bands_tree.column("color", width=80, anchor="center", stretch=False)
        self.bands_tree.column("alpha", width=60, anchor="center", stretch=False)
        self.bands_tree.grid(row=1, column=0, sticky="ew")
        self.bands_tree.bind("<<TreeviewSelect>>", self._update_band_actions)
        self.bands_tree.bind("<Double-1>", self._edit_band_at_pointer)
        self.bands_tree.bind("<Return>", lambda _event: self.edit_uncertainty_band() or "break")
        self.bands_tree.bind("<Delete>", lambda _event: self.remove_uncertainty_band() or "break")
        ttk.Label(box, text="Select a band and choose Edit band…, or double-click its row. Both curves must belong to the same panel.", style="Muted.TLabel", wraplength=330).grid(row=2, column=0, sticky="w", pady=(6, 0))

    def _refresh_bands_tree(self, selected_index=None):
        if not hasattr(self, "bands_tree"):
            return
        selection = (str(selected_index),) if selected_index is not None else self.bands_tree.selection()
        focus = str(selected_index) if selected_index is not None else self.bands_tree.focus()
        scroll_position = self.bands_tree.yview()[0]
        self.bands_tree.delete(*self.bands_tree.get_children())
        records = {record.series_id: record for record in self.records}
        for index, band in enumerate(self.uncertainty_bands):
            lower = records.get(band["lower_id"])
            upper = records.get(band["upper_id"])
            lower_name = lower.series.name if lower else "missing lower curve"
            upper_name = upper.series.name if upper else "missing upper curve"
            label = band.get("label") or "Uncertainty"
            self.bands_tree.insert("", "end", iid=str(index), text=f"{label} · {lower_name} ↔ {upper_name}", values=(band["color"], f"{band['alpha']:.2g}"))
        self.bands_tree.selection_set(tuple(item for item in selection if self.bands_tree.exists(item)))
        if self.bands_tree.exists(focus):
            self.bands_tree.focus(focus)
        self.bands_tree.yview_moveto(scroll_position)
        if selected_index is not None and self.bands_tree.selection():
            self.bands_tree.see(str(selected_index))
        self._update_band_actions()

    def _selected_band_index(self):
        selection = self.bands_tree.selection()
        if not selection:
            return None
        index = int(selection[0])
        return index if 0 <= index < len(self.uncertainty_bands) else None

    def _update_band_actions(self, _event=None):
        state = "normal" if self._selected_band_index() is not None else "disabled"
        self.edit_band_button.configure(state=state)
        self.remove_band_button.configure(state=state)

    def _edit_band_at_pointer(self, event):
        item = self.bands_tree.identify_row(event.y)
        if item:
            self.bands_tree.selection_set(item)
            self.edit_uncertainty_band()
            return "break"

    def add_uncertainty_band(self):
        if len(self.records) < 2:
            messagebox.showinfo("Two curves needed", "Load or create at least two curves first.", parent=self.root)
            return
        dialog = BandDialog(self.root, self.records)
        self.root.wait_window(dialog)
        if dialog.result is None:
            return
        self.uncertainty_bands.append({**dialog.result, "band_id": uuid4().hex})
        self._refresh_bands_tree(selected_index=len(self.uncertainty_bands) - 1)
        self.schedule_redraw()

    def edit_uncertainty_band(self):
        index = self._selected_band_index()
        if index is None:
            return
        original = self.uncertainty_bands[index]
        dialog = BandDialog(self.root, self.records, initial=dict(original))
        self.root.wait_window(dialog)
        if dialog.result is None:
            return
        self.uncertainty_bands[index] = {**original, **dialog.result}
        self._refresh_bands_tree(selected_index=index)
        self.schedule_redraw()

    def remove_uncertainty_band(self):
        index = self._selected_band_index()
        if index is None:
            return
        del self.uncertainty_bands[index]
        self._refresh_bands_tree()
        self.schedule_redraw()

    # ========================================================
    # Plot area
    # ========================================================

    def _build_plot_area(self):
        frame = self.plot_frame
        frame.configure(padding=(8, 0, 0, 0))
        frame.rowconfigure(
            1,
            weight=1,
        )
        frame.columnconfigure(
            0,
            weight=1,
        )

        # ----------------------------------------------------
        # Plot header
        # ----------------------------------------------------

        header = ttk.Frame(
            frame,
            style="CanvasHeader.TFrame",
            padding=(
                14,
                10,
            ),
        )
        header.grid(
            row=0,
            column=0,
            sticky="ew",
            pady=(
                0,
                8,
            ),
        )
        header.columnconfigure(
            0,
            weight=1,
        )
        ttk.Label(
            header,
            text="Figure preview",
            style="PlotTitle.TLabel",
        ).grid(
            row=0,
            column=0,
            sticky="w",
        )
        self.plot_info = ttk.Label(
            header,
            text="No datasets loaded",
            style="Muted.TLabel",
        )
        self.plot_info.grid(row=0, column=1, sticky="e", padx=(12, 0))
        header.bind("<Configure>", lambda e: self.plot_info.configure(wraplength=max(180, e.width // 2)))
        # ----------------------------------------------------
        # Figure
        # ----------------------------------------------------

        self.figure = plt.Figure(
            figsize=(
                8.5,
                6.5,
            ),
            facecolor=(
                PALETTE["surface"]
            ),
        )
        self.canvas = FigureCanvasTkAgg(
            self.figure,
            master=frame,
        )
        self.canvas.mpl_connect("button_press_event", self._on_plot_double_click)
        self.canvas.mpl_connect("button_press_event", self._handle_annotation_click)
        self.canvas.mpl_connect("button_release_event", self._save_dragged_legend_anchor)
        self.canvas.mpl_connect("pick_event", self._pick_annotation)
        self.canvas.mpl_connect("motion_notify_event", self._move_annotation)
        self.canvas.mpl_connect("motion_notify_event", self._track_legend_drag)
        self.canvas.mpl_connect("motion_notify_event", self._inspect_plot_event)
        self.canvas.mpl_connect("button_release_event", self._end_annotation_drag)
        widget = (
            self.canvas
            .get_tk_widget()
        )
        widget.grid(
            row=1,
            column=0,
            sticky="nsew",
        )
        widget.configure(
            highlightthickness=0
        )
        self.empty_state = ttk.Frame(frame, style="Surface.TFrame")
        self.empty_state.grid(row=1, column=0, sticky="nsew")
        self.empty_state.rowconfigure((0, 2), weight=1)
        self.empty_state.columnconfigure(0, weight=1)
        welcome = ttk.Frame(self.empty_state, style="Surface.TFrame", padding=20)
        welcome.grid(row=1, column=0)
        ttk.Label(welcome, text="Build your next figure", style="EmptyTitle.TLabel").pack()
        ttk.Label(welcome, text="Import data or add a mathematical function to begin.",
                  style="Muted.TLabel", wraplength=360, justify="center").pack(pady=(12, 20))
        actions = ttk.Frame(welcome, style="Surface.TFrame")
        actions.pack()
        ttk.Button(actions, text="Add CSV…", command=self.load_files, style="Primary.TButton").pack(side="left", padx=4)
        ttk.Button(actions, text="Add function…", command=self.add_function).pack(side="left", padx=4)
        # Matplotlib's Tk canvas normally handles Configure itself. Keep an
        # explicit idle draw here as well so a maximized window refreshes
        # cleanly after the canvas geometry settles.
        widget.bind(
            "<Configure>",
            lambda _event: self.schedule_redraw(),
            add="+",
        )

        # ----------------------------------------------------
        # Toolbar
        # ----------------------------------------------------

        toolbar_frame = tk.Frame(
            frame,
            background=(
                PALETTE["surface"]
            ),
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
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
        toolbar = NavigationToolbar2Tk(
            self.canvas,
            toolbar_frame,
        )
        toolbar.update()
        style_toolbar(toolbar)

    # ========================================================
    # Loading datasets
    # ========================================================

    def load_files(
        self
    ):
        filenames = (
            filedialog.askopenfilenames(
                title="Select data files",
                filetypes=[
                    (
                        "Data files",
                        "*.csv *.txt *.dat",
                    ),
                    (
                        "CSV",
                        "*.csv",
                    ),
                    (
                        "Text",
                        "*.txt",
                    ),
                    (
                        "DAT",
                        "*.dat",
                    ),
                    (
                        "All files",
                        "*.*",
                    ),
                ],
            )
        )
        if not filenames:
            return
        last_index = None
        for filename in filenames:
            try:
                raw_data = load_table(filename)
                dialog = ColumnSelectionDialog(self.root, raw_data, filename=filename)
                self.root.wait_window(dialog)
                if dialog.result is None:
                    continue
                data, x_index, y_indices, labels = dialog.result
                for y_index in y_indices:
                    name = Path(filename).stem
                    if len(y_indices) > 1:
                        name = f"{name} — {labels[y_index]}"
                    self._append_column_series(
                        filename, data, x_index, y_index, name,
                    )
                last_index = len(self.records) - 1
            except Exception as exc:
                messagebox.showerror(
                    "Could not load data",
                    (
                        f"{filename}\n\n"
                        f"{exc}"
                    ),
                )

        self._refresh_tree()
        if last_index is not None:
            self._select_tree_index(
                last_index
            )

        self.schedule_redraw()

    def _append_column_series(self, filename, data, x_index, y_index, name):
        x, y = prepare_xy(data, x_index, y_index)
        record = SeriesRecord(
            filename=str(filename),
            data=data,
            x_column=x_index,
            y_column=y_index,
            series=PlotSeries(
                name=self._unique_series_name(name),
                x=x,
                y=y,
                kind="line",
            ),
        )
        self.records.append(record)

    def add_columns_from_selected_file(self):
        if self.selected_index is None:
            return
        record = self.records[self.selected_index]
        if record.data is None:
            messagebox.showinfo("Function series", "This series is a function, not a data file.")
            return
        dialog = ColumnSelectionDialog(self.root, record.data, allow_header=False)
        self.root.wait_window(dialog)
        if dialog.result is None:
            return
        data, x_index, y_indices, labels = dialog.result
        for y_index in y_indices:
            self._append_column_series(
                record.filename,
                data,
                x_index,
                y_index,
                f"{Path(record.filename).stem} — {labels[y_index]}",
            )
        self._refresh_tree()
        self._select_tree_index(len(self.records) - 1)
        self.schedule_redraw()

    def add_function(self):
        dialog = FunctionDialog(self.root)
        self.root.wait_window(dialog)
        if dialog.result is None:
            return
        name = dialog.result["name"]
        spec = dialog.result["spec"]
        record = SeriesRecord(
            filename=f"f(x) = {spec.expression}",
            data=None,
            x_column=0,
            y_column=1,
            series=PlotSeries(
                name=self._unique_series_name(name),
                x=dialog.result["x"],
                y=dialog.result["y"],
                kind="line",
                preserve_gaps=True,
            ),
            function=spec,
        )
        self.records.append(record)
        self._refresh_tree()
        self._select_tree_index(len(self.records) - 1)
        self.schedule_redraw()

    def load_fitlab_function(self):
        filename = filedialog.askopenfilename(
            parent=self.root,
            title="Load function exported from FitLab",
            filetypes=[("PlotLab function", "*.phfunc"), ("JSON", "*.json"), ("All files", "*.*")],
        )
        if not filename:
            return
        try:
            with open(filename, encoding="utf-8") as stream:
                payload = json.load(stream)
            if payload.get("format") != "phystools-function" or payload.get("version") != 1:
                raise ValueError("This file is not a supported FitLab/PlotLab function file.")
            function_data = payload["function"]
            spec = FunctionSpec(**function_data)
            model = parse_function(spec.expression)
            if set(model.parameter_names) != set(spec.parameters):
                raise ValueError("The saved function parameters do not match its expression.")
            if not np.isfinite(list(spec.parameters.values())).all():
                raise ValueError("The saved function contains non-finite parameter values.")
            if not np.isfinite([spec.xmin, spec.xmax]).all() or spec.xmin >= spec.xmax:
                raise ValueError("The saved function has an invalid x interval.")
            if not 2 <= spec.samples <= 20000:
                raise ValueError("The saved function has an invalid sample count.")
            x = np.linspace(spec.xmin, spec.xmax, spec.samples)
            y = evaluate_function(model, x, spec.parameters)
            name = self._unique_series_name(str(payload.get("name") or Path(filename).stem))
            self.records.append(SeriesRecord(
                filename=f"FitLab: {spec.expression}",
                data=None,
                x_column=0,
                y_column=1,
                series=PlotSeries(name=name, x=x, y=y, kind="line", preserve_gaps=True),
                function=spec,
            ))
            self._refresh_tree()
            self._select_tree_index(len(self.records) - 1)
            self.schedule_redraw()
        except Exception as exc:
            messagebox.showerror("Could not load function", str(exc), parent=self.root)

    def combine_functions(self):
        functions = [record for record in self.records if record.function is not None]
        if len(functions) < 2:
            messagebox.showinfo("Two functions needed", "Add at least two mathematical functions first.", parent=self.root)
            return
        dialog = CombineFunctionsDialog(self.root, functions)
        self.root.wait_window(dialog)
        if dialog.result is None:
            return
        result = dialog.result
        name = self._unique_series_name(result["name"])
        spec = result["spec"]
        self.records.append(SeriesRecord(
            filename=f"f(x) = {spec.expression}",
            data=None,
            x_column=0,
            y_column=1,
            series=PlotSeries(
                name=name,
                x=result["x"],
                y=result["y"],
                kind="line",
                preserve_gaps=True,
            ),
            function=spec,
        ))
        self._refresh_tree()
        self._select_tree_index(len(self.records) - 1)
        self.schedule_redraw()

    def calculate_selected_function(self):
        if self.selected_index is None:
            return
        record = self.records[self.selected_index]
        if record.function is None:
            return
        dialog = FunctionCalculationDialog(self.root, record.function, record.series.name)
        self.root.wait_window(dialog)

    def add_calculated_series(self):
        if self.selected_index is None or self.records[self.selected_index].data is None:
            messagebox.showinfo("Choose a data source", "Select a series loaded from a table first.", parent=self.root)
            return
        source = self.records[self.selected_index]
        dialog = CalculatedSeriesDialog(self.root, source.data)
        self.root.wait_window(dialog)
        if dialog.result is None:
            return
        result = dialog.result
        name = self._unique_series_name(result["name"])
        self.records.append(SeriesRecord(
            filename=source.filename,
            data=source.data,
            x_column=result["x_column"],
            y_column=0,
            series=PlotSeries(name=name, x=result["x"], y=result["y"], kind="line", preserve_gaps=True),
            calculation_expression=result["expression"],
        ))
        self._refresh_tree()
        self._select_tree_index(len(self.records) - 1)
        self.schedule_redraw()

    def edit_selected_calculation(self):
        if self.selected_index is None:
            return
        record = self.records[self.selected_index]
        if not record.calculation_expression or record.data is None:
            return
        dialog = CalculatedSeriesDialog(
            self.root,
            record.data,
            initial_expression=record.calculation_expression,
            name=record.series.name,
        )
        self.root.wait_window(dialog)
        if dialog.result is None:
            return
        result = dialog.result
        record.calculation_expression = result["expression"]
        record.x_column = result["x_column"]
        record.series = record.series.copy(
            name=self._unique_series_name(result["name"], exclude_index=self.selected_index),
            x=result["x"],
            y=result["y"],
        )
        self._refresh_tree()
        self._select_tree_index(self.selected_index)
        self.schedule_redraw()

    def edit_selected_function(self):
        if self.selected_index is None:
            return
        record = self.records[self.selected_index]
        if record.function is None:
            return
        dialog = FunctionDialog(
            self.root,
            initial=record.function,
            legend_label=record.series.name,
        )
        self.root.wait_window(dialog)
        if dialog.result is None:
            return
        result = dialog.result
        record.function = result["spec"]
        record.filename = f"f(x) = {record.function.expression}"
        record.series = record.series.copy(
            name=self._unique_series_name(result["name"], exclude_index=self.selected_index),
            x=result["x"],
            y=result["y"],
            preserve_gaps=True,
        )
        self._refresh_tree()
        self._select_tree_index(self.selected_index)
        self.schedule_redraw()

    def choose_series_color(self):
        current = self.series_color_var.get().strip() or None
        _rgb, color = colorchooser.askcolor(color=current, parent=self.root, title="Series color")
        if color:
            self.series_color_var.set(color)

    def move_selected_series(self, direction):
        if self.selected_index is None:
            return
        target = self.selected_index + direction
        if not 0 <= target < len(self.records):
            return
        self.records[self.selected_index], self.records[target] = self.records[target], self.records[self.selected_index]
        self._refresh_tree()
        self._select_tree_index(target)
        self.schedule_redraw()

    # ========================================================
    # Unique series name
    # ========================================================

    def _unique_series_name(
        self,
        base,
        exclude_index=None,
    ):
        existing = {
            record.series.name
            for index, record in enumerate(self.records)
            if index != exclude_index
        }
        if base not in existing:
            return base

        counter = 2
        while True:
            candidate = (
                f"{base} {counter}"
            )
            if candidate not in existing:
                return candidate

            counter += 1

    # ========================================================
    # Tree
    # ========================================================

    def _refresh_tree(
        self
    ):
        if hasattr(self, "combine_functions_button"):
            count = sum(record.function is not None for record in self.records)
            self.combine_functions_button.configure(state="normal" if count >= 2 else "disabled")
        self.series_tree.delete(
            *self.series_tree.get_children()
        )
        for index, record in enumerate(
            self.records
        ):
            self.series_tree.insert(
                "",
                tk.END,
                iid=str(index),
                text=self._tree_display_name(record),
                values=(
                    record.series.kind,
                    (
                        "yes"
                        if record.series.visible
                        else "no"
                    ),
                    str(record.subplot_index + 1),
                ),
            )

    def _select_tree_index(
        self,
        index,
    ):
        iid = str(
            index
        )
        self.series_tree.selection_set(
            iid
        )
        self.series_tree.focus(
            iid
        )
        self.series_tree.see(
            iid
        )
        self._load_series_controls(
            index
        )

    @staticmethod
    def _tree_display_name(record):
        if record.function and record.function.description:
            return f"{record.series.name} — {record.function.description}"
        if record.calculation_expression:
            return f"{record.series.name} — calculated"
        return record.series.name

    def _on_tree_selection(
        self,
        event=None,
    ):
        selection = (
            self.series_tree.selection()
        )
        if not selection:
            return

        index = int(
            selection[0]
        )
        self._load_series_controls(
            index
        )

    def _tree_drag_start(self, event):
        self._tree_drag_item = self.series_tree.identify_row(event.y)

    def _tree_drag_end(self, event):
        source = self._tree_drag_item
        self._tree_drag_item = None
        target = self.series_tree.identify_row(event.y)
        if not source or not target or source == target:
            return
        source_index, target_index = int(source), int(target)
        record = self.records.pop(source_index)
        self.records.insert(target_index, record)
        self._refresh_tree()
        self._select_tree_index(target_index)
        self.schedule_redraw()

    def _on_plot_double_click(self, event):
        ax = event.inaxes or self.ax
        if ax is None:
            return
        self._legend_drag_axis = None
        self._legend_drag_started = False
        self._legend_drag_moved = False
        for candidate_ax in self.axes:
            candidate_legend = candidate_ax.get_legend()
            if event.button == 1 and candidate_legend is not None and candidate_legend.contains(event)[0]:
                ax = candidate_ax
                self._legend_drag_axis = candidate_ax
                self._legend_drag_started = True
                self._legend_drag_origin = (event.x, event.y)
                break
        if not event.dblclick:
            return
        if len(self.axes) > 1 and ax in self.axes:
            self._set_panel_target(self.axes.index(ax))
        for artist, item in self._annotation_artist_map.items():
            if artist.contains(event)[0]:
                self._edit_annotation(item, artist)
                return
        if ax.title.contains(event)[0]:
            variable = self.title_var
            prompt, current = "Edit plot title", self.title_var.get()
        elif ax.xaxis.label.contains(event)[0]:
            variable = self.xlabel_var
            prompt, current = "Edit X label", self.xlabel_var.get()
        elif ax.yaxis.label.contains(event)[0]:
            variable = self.ylabel_var
            prompt, current = "Edit Y label", self.ylabel_var.get()
        else:
            legend = ax.get_legend()
            if legend is None:
                return
            legend_texts = legend.get_texts()
            try:
                panel = self.axes.index(ax)
            except ValueError:
                panel = 0
            visible_records = [record for record in self.records if record.series.visible and record.subplot_index == panel]
            for text in legend_texts:
                if text.contains(event)[0]:
                    record = next((item for item in visible_records if item.series.name == text.get_text()), None)
                    if record is None:
                        return
                    value = simpledialog.askstring("Edit series label", "Legend label:", initialvalue=record.series.name, parent=self.root)
                    if value and value.strip():
                        record.series.name = value.strip()
                        self._refresh_tree()
                        self.schedule_redraw()
                    return
            return
        value = simpledialog.askstring(prompt, prompt + ":", initialvalue=current, parent=self.root)
        if value is not None:
            variable.set(value)

    def _save_dragged_legend_anchor(self, event):
        if not getattr(self, "_legend_drag_started", False):
            return
        self._legend_drag_started = False
        ax = getattr(self, "_legend_drag_axis", None) or event.inaxes or self.ax
        self._legend_drag_axis = None
        if not getattr(self, "_legend_drag_moved", False):
            return
        self._legend_drag_moved = False
        if ax is None:
            return
        # Matplotlib's DraggableLegend handles the same release event. Read its
        # final bbox after that callback has updated the legend position.
        self.root.after_idle(lambda target_ax=ax: self._commit_dragged_legend_anchor(target_ax))

    def _track_legend_drag(self, event):
        if not getattr(self, "_legend_drag_started", False):
            return
        origin = getattr(self, "_legend_drag_origin", None)
        if origin is not None and math.hypot(event.x - origin[0], event.y - origin[1]) > 3:
            self._legend_drag_moved = True

    def _commit_dragged_legend_anchor(self, ax):
        legend = ax.get_legend()
        if legend is None or getattr(legend, "_draggable", None) is None:
            return
        try:
            # Persist the displayed lower-left corner in axes coordinates. The
            # draggable "bbox" mode transforms canvas pixels twice in some
            # Matplotlib versions, producing enormous anchors after release.
            anchor = legend.get_window_extent().transformed(ax.transAxes.inverted())
            if len(self.axes) > 1:
                panel = self.axes.index(ax)
                defaults = self._get_figure_config()
                values = asdict(replace(self._panel_config(panel, defaults), legend_location="lower left", legend_anchor=(anchor.x0, anchor.y0)))
                values["colors"] = self._panel_configs.get(panel, {}).get("colors", {})
                self._panel_configs[panel] = values
                if self._editing_panel == panel:
                    self._set_panel_target(panel, defaults=defaults)
                self.schedule_redraw()
            else:
                self.legend_location_var.set("lower left")
                self.legend_anchor_x_var.set(f"{anchor.x0:g}")
                self.legend_anchor_y_var.set(f"{anchor.y0:g}")
        except Exception:
            return

    def reset_legend_position(self):
        self.legend_anchor_x_var.set("")
        self.legend_anchor_y_var.set("")
        self.legend_location_var.set("best")
        self.schedule_redraw()

    def _inspect_plot_event(self, event):
        if self._dragging_annotation is not None:
            return
        if event.inaxes is None:
            for artists in self._hover_artists.values():
                for artist in artists:
                    artist.set_visible(False)
            self.canvas.draw_idle()
            return
        ax = event.inaxes
        for other_ax, other_artists in self._hover_artists.items():
            if other_ax is not ax:
                for artist in other_artists:
                    artist.set_visible(False)
        if event.xdata is None or event.ydata is None:
            return
        try:
            panel = self.axes.index(ax)
        except ValueError:
            panel = 0
        candidates = []
        for record in self.records:
            if not record.series.visible or record.subplot_index != panel:
                continue
            x, y = prepare_series_data(record.series)
            valid = np.isfinite(x) & np.isfinite(y)
            if not valid.any():
                continue
            indices = np.flatnonzero(valid)
            screen_points = ax.transData.transform(np.column_stack((x[valid], y[valid])))
            distances = np.hypot(screen_points[:, 0] - event.x, screen_points[:, 1] - event.y)
            local = int(np.argmin(distances))
            candidates.append((float(distances[local]), record, float(x[indices[local]]), float(y[indices[local]]), ax))
        if not candidates:
            artists = self._hover_artists.get(ax, ())
            for artist in artists:
                artist.set_visible(False)
            self.canvas.draw_idle()
            return
        distance, nearest_record, target_x, nearest_y, _ = min(candidates, key=lambda item: item[0])
        artists = self._hover_artists.get(ax, ())
        if distance > 18 or len(artists) != 2:
            for artist in artists:
                artist.set_visible(False)
            self.canvas.draw_idle()
            return
        rows = []
        for _, record, _, _, _ in candidates:
            x, y = prepare_series_data(record.series)
            valid = np.isfinite(x) & np.isfinite(y)
            if not valid.any():
                continue
            indices = np.flatnonzero(valid)
            index = int(indices[np.argmin(np.abs(x[valid] - target_x))])
            rows.append({"series": record.series.name, "x": float(x[index]), "y": float(y[index])})
        text = "\n".join(f"{row['series']}: x={row['x']:.6g}, y={row['y']:.6g}" for row in rows)
        marker, label = artists
        marker.set_data([target_x], [nearest_y])
        marker.set_visible(True)
        label.xy = (target_x, nearest_y)
        label.set_text(f"x = {target_x:.6g}\n{text}")
        label.set_visible(True)
        self._position_hover_label(label)
        self.plot_info.configure(text=f"Nearest point · x={target_x:.6g} · {len(rows)} series")
        self.canvas.draw_idle()

    def _position_hover_label(self, label):
        renderer = self.canvas.get_renderer()
        bounds = self.figure.bbox
        margin = 6
        # Hover text belongs to the screen, so keep it readable as preview DPI changes.
        font_size = 12 * 72 / self.figure.dpi
        label.set_fontsize(font_size)
        label.set_ha("left")
        label.set_va("bottom")
        label.set_position((12, 12))

        def measure():
            label.update_positions(renderer)
            label.update_bbox_position_size(renderer)
            return label.get_bbox_patch().get_window_extent(renderer)

        box = measure()
        available_width = bounds.width - 2 * margin
        if box.width > available_width:
            longest = max(len(line) for line in label.get_text().splitlines())
            width = max(12, int(longest * available_width / box.width) - 2)
            label.set_text("\n".join(textwrap.fill(line, width) for line in label.get_text().splitlines()))
            box = measure()
        if box.height > bounds.height - 2 * margin:
            label.set_fontsize(font_size * (bounds.height - 2 * margin) / box.height)
            box = measure()
        xoffset, yoffset = 12, 12
        if box.x1 > bounds.x1 - margin:
            label.set_ha("right")
            xoffset = -12
        if box.y1 > bounds.y1 - margin:
            label.set_va("top")
            yoffset = -12
        label.set_position((xoffset, yoffset))
        box = measure()
        dx = max(bounds.x0 + margin - box.x0, min(0, bounds.x1 - margin - box.x1))
        dy = max(bounds.y0 + margin - box.y0, min(0, bounds.y1 - margin - box.y1))
        pixels_to_points = 72 / self.figure.dpi
        label.set_position((xoffset + dx * pixels_to_points, yoffset + dy * pixels_to_points))

    def _on_subplot_selected(self, event=None):
        if self.selected_index is None:
            return
        try:
            panel = int(self.subplot_index_var.get()) - 1
            rows, columns = self._subplot_layout()
            if not 0 <= panel < rows * columns:
                raise ValueError
        except (ValueError, TypeError):
            return
        self.records[self.selected_index].subplot_index = panel
        self._update_tree_record(self.selected_index)
        self.schedule_redraw()

    def _subplot_layout(self):
        rows, columns = int(self.subplot_rows_var.get()), int(self.subplot_columns_var.get())
        if not 1 <= rows <= 4 or not 1 <= columns <= 4 or rows * columns > 16:
            raise ValueError("Subplot rows and columns must be between 1 and 4.")
        return rows, columns

    # ========================================================
    # Load selected series into controls
    # ========================================================

    def _load_series_controls(
        self,
        index,
    ):
        if not (
            0 <= index < len(
                self.records
            )
        ):
            return

        self._loading_series = True
        self.selected_index = (
            index
        )
        record = (
            self.records[index]
        )
        series = (
            record.series
        )

        # ----------------------------------------------------
        # Data columns
        # ----------------------------------------------------

        labels = ("x", "y") if record.data is None else column_labels(record.data)
        column_state = "disabled" if record.data is None else "readonly"
        self.x_column_combo.configure(state=column_state)
        self.y_column_combo.configure(state="disabled" if record.data is None or record.calculation_expression else "readonly")
        self.add_columns_button.configure(state=column_state)
        self.edit_function_button.configure(state="normal" if record.function else "disabled")
        self.calculate_function_button.configure(state="normal" if record.function else "disabled")
        self.edit_calculation_button.configure(state="normal" if record.calculation_expression else "disabled")
        if record.function:
            function_note = f"f(x) = {record.function.expression}"
            if record.function.parameters:
                values = ", ".join(
                    f"{name}={value:g}" for name, value in record.function.parameters.items()
                )
                function_note += f"   [{values}]"
            if record.function.description:
                function_note = f"{record.function.description}: {function_note}"
            self.function_info_var.set(function_note)
        elif record.calculation_expression:
            self.function_info_var.set(f"y = {record.calculation_expression}")
        else:
            self.function_info_var.set("")
        self.x_column_combo[
            "values"
        ] = labels
        self.y_column_combo[
            "values"
        ] = labels
        self.x_column_var.set(
            labels[
                record.x_column
            ]
        )
        self.y_column_var.set(
            labels[
                record.y_column
            ]
        )

        # ----------------------------------------------------
        # General
        # ----------------------------------------------------

        self.series_name.set(
            series.name
        )
        self.series_visible.set(
            series.visible
        )
        self.series_kind.set(
            series.kind
        )
        self.series_kind_display.set({
            "line": "Solo línea",
            "line+scatter": "Línea + puntos",
            "scatter": "Solo puntos",
        }.get(series.kind, "Solo línea"))
        rows, columns = self._subplot_layout()
        panel_values = tuple(str(index) for index in range(1, rows * columns + 1))
        self.subplot_combo.configure(values=panel_values)
        panel = min(max(record.subplot_index, 0), rows * columns - 1)
        record.subplot_index = panel
        self.subplot_index_var.set(str(panel + 1))

        # ----------------------------------------------------
        # Transform
        # ----------------------------------------------------

        self.x_scale_var.set(
            str(
                series.x_scale
            )
        )
        self.y_scale_var.set(
            str(
                series.y_scale
            )
        )
        self.normalization_var.set(
            series.normalization
        )
        if (
            series.normalization_value
            is None
        ):
            self.normalization_value_var.set(
                ""
            )

        else:
            self.normalization_value_var.set(
                str(
                    series.normalization_value
                )
            )

        self.normalization_x_var.set(
            str(
                series.normalization_x
            )
        )

        # ----------------------------------------------------
        # Appearance
        # ----------------------------------------------------

        self.linewidth_var.set("" if series.linewidth is None else str(series.linewidth))
        self.linestyle_var.set(
            series.linestyle
        )
        if series.marker is None:
            self.marker_var.set(
                "o"
            )

        else:
            self.marker_var.set(
                series.marker
            )

        self.marker_size_var.set(
            str(
                series.marker_size
            )
        )
        self.alpha_var.set(
            str(
                series.alpha
            )
        )
        self.series_color_var.set(series.color or "")
        self._loading_series = False

    # ========================================================
    # Apply controls to selected series
    # ========================================================

    def _on_series_kind_selected(self, event=None):
        kinds = {
            "Solo línea": "line",
            "Línea + puntos": "line+scatter",
            "Solo puntos": "scatter",
        }
        self.series_kind.set(kinds[self.series_kind_display.get()])
        self.schedule_redraw(series_changed=True)

    def _on_marker_selected(self, event=None):
        if self.series_kind.get() == "line":
            self.series_kind.set("line+scatter")
            self.series_kind_display.set("Línea + puntos")
        self.schedule_redraw(series_changed=True)

    def _apply_selected_series_controls(
        self
    ):
        if self.selected_index is None:
            return

        if not (
            0
            <= self.selected_index
            < len(self.records)
        ):
            return

        record = (
            self.records[
                self.selected_index
            ]
        )
        labels = ("x", "y") if record.data is None else column_labels(record.data)
        x_label = (
            self.x_column_var.get()
        )
        y_label = (
            self.y_column_var.get()
        )
        if x_label not in labels:
            raise ValueError(
                "Invalid X column."
            )

        if y_label not in labels:
            raise ValueError(
                "Invalid Y column."
            )

        x_index = labels.index(
            x_label
        )
        y_index = labels.index(
            y_label
        )

        # ----------------------------------------------------
        # Reload raw x/y from dataframe
        # ----------------------------------------------------

        if record.data is None:
            x, y = record.series.x.copy(), record.series.y.copy()
            x_index, y_index = 0, 1
        elif record.calculation_expression:
            x = pd.to_numeric(record.data.iloc[:, x_index], errors="coerce").to_numpy(dtype=float)
            y = evaluate_column_expression(record.data, record.calculation_expression)
            y_index = record.y_column
        else:
            x, y = prepare_xy(
                record.data,
                x_column=x_index,
                y_column=y_index,
                x_scale=1.0,
                y_scale=1.0,
            )

        # ----------------------------------------------------
        # Normalization
        # ----------------------------------------------------

        normalization = (
            self.normalization_var.get()
        )
        normalization_value = None
        if (
            normalization
            == "value"
        ):
            text = (
                self
                .normalization_value_var
                .get()
                .strip()
            )
            if not text:
                raise ValueError(
                    "A normalization reference "
                    "value is required."
                )

            normalization_value = float(
                text
            )

        normalization_x = float(
            self.normalization_x_var.get()
        )

        # ----------------------------------------------------
        # Marker
        # ----------------------------------------------------

        marker = (
            self.marker_var.get()
        )
        if marker == "none":
            marker = None

        # ----------------------------------------------------
        # Build fresh PlotSeries
        # ----------------------------------------------------

        series = PlotSeries(
            name=(
                self.series_name.get()
                .strip()
                or "Series"
            ),
            x=x,
            y=y,
            kind=(
                self.series_kind.get()
            ),
            visible=(
                self.series_visible.get()
            ),
            x_scale=float(
                self.x_scale_var.get()
            ),
            y_scale=float(
                self.y_scale_var.get()
            ),
            normalization=(
                normalization
            ),
            normalization_value=(
                normalization_value
            ),
            normalization_x=(
                normalization_x
            ),
            linewidth=self._parse_optional_float(self.linewidth_var.get(), "Line width"),
            linestyle=(
                self.linestyle_var.get()
            ),
            marker=marker,
            marker_size=float(
                self.marker_size_var.get()
            ),
            alpha=float(
                self.alpha_var.get()
            ),
            color=self.series_color_var.get().strip() or None,
            preserve_gaps=record.data is None or record.calculation_expression is not None,
        )
        record.x_column = (
            x_index
        )
        record.y_column = (
            y_index
        )
        record.series = (
            series
        )
        rows, columns = self._subplot_layout()
        record.subplot_index = min(max(int(self.subplot_index_var.get()) - 1, 0), rows * columns - 1)
        self._update_tree_record(
            self.selected_index
        )

    # ========================================================
    # Update one tree record
    # ========================================================

    def _update_tree_record(
        self,
        index,
    ):
        iid = str(
            index
        )
        if not self.series_tree.exists(
            iid
        ):
            return

        series = (
            self.records[
                index
            ].series
        )
        self.series_tree.item(
            iid,
            text=self._tree_display_name(self.records[index]),
            values=(
                series.kind,
                (
                    "yes"
                    if series.visible
                    else "no"
                ),
                str(self.records[index].subplot_index + 1),
            ),
        )

    # ========================================================
    # Remove
    # ========================================================

    def remove_selected_series(
        self
    ):
        if self.selected_index is None:
            return

        if not (
            0
            <= self.selected_index
            < len(self.records)
        ):
            return

        removed_id = self.records[self.selected_index].series_id
        del self.records[self.selected_index]
        self.uncertainty_bands = [
            band for band in self.uncertainty_bands
            if band["lower_id"] != removed_id and band["upper_id"] != removed_id
        ]
        next_index = min(self.selected_index, len(self.records) - 1)
        self.selected_index = None
        self._refresh_tree()
        self._refresh_bands_tree()
        if self.records:
            self._select_tree_index(next_index)

        self.schedule_redraw()

    # ========================================================
    # Limits
    # ========================================================

    @staticmethod
    def _parse_limits(
        lower_text,
        upper_text,
        name,
    ):
        lower_text = (
            lower_text.strip()
        )
        upper_text = (
            upper_text.strip()
        )
        if (
            not lower_text
            and not upper_text
        ):
            return None

        if (
            not lower_text
            or not upper_text
        ):
            raise ValueError(
                f"Both {name} limits are required "
                "or both must be empty."
            )

        lower = float(
            lower_text
        )
        upper = float(
            upper_text
        )
        if lower >= upper:
            raise ValueError(
                f"{name} minimum must be "
                f"smaller than maximum."
            )

        return (
            lower,
            upper,
        )

    @staticmethod
    def _parse_optional_float(text, name):
        text = text.strip()
        if not text:
            return None
        value = float(text)
        if not np.isfinite(value):
            raise ValueError(f"{name} must be finite.")
        return value

    @staticmethod
    def _parse_position(text, name):
        text = text.strip()
        if not text:
            return None
        parts = [part.strip() for part in text.split(",")]
        if len(parts) != 2:
            raise ValueError(f"{name} must be two comma-separated numbers, for example 0.5, 1.02.")
        position = tuple(float(part) for part in parts)
        if not np.isfinite(position).all():
            raise ValueError(f"{name} coordinates must be finite.")
        return position

    # ========================================================
    # Plot config
    # ========================================================

    def _get_plot_config(
        self
    ):
        xlim = self._parse_limits(
            self.xmin_var.get(),
            self.xmax_var.get(),
            "X",
        )
        ylim = self._parse_limits(
            self.ymin_var.get(),
            self.ymax_var.get(),
            "Y",
        )
        anchor_x = self._parse_optional_float(self.legend_anchor_x_var.get(), "Legend anchor x")
        anchor_y = self._parse_optional_float(self.legend_anchor_y_var.get(), "Legend anchor y")
        if (anchor_x is None) != (anchor_y is None):
            raise ValueError("Enter both legend anchor coordinates, or leave both empty.")
        legend = self.legend_var.get()
        legend_location = self.legend_location_var.get()
        if legend == "outside" and legend_location == "best":
            legend_location = "center left"
        legend_anchor = None if anchor_x is None else (anchor_x, anchor_y)
        if legend == "outside" and legend_anchor is None:
            legend_anchor = (1.02, 0.5)
        figure_width = self._parse_optional_float(self.figure_width_var.get(), "Figure width")
        figure_height = self._parse_optional_float(self.figure_height_var.get(), "Figure height")
        if figure_width is None or figure_height is None:
            raise ValueError("Figure width and height are required.")
        return PlotConfig(
            xlabel=(
                self.xlabel_var.get()
            ),
            ylabel=(
                self.ylabel_var.get()
            ),
            title=(
                self.title_var.get()
            ),
            xlim=xlim,
            ylim=ylim,
            xscale=(
                self.x_axis_scale_var
                .get()
            ),
            yscale=(
                self.y_axis_scale_var
                .get()
            ),
            legend=legend,
            grid=(
                self.grid_var.get()
            ),
            minor_ticks=(
                self.minor_ticks_var
                .get()
            ),
            style=(
                self.style_var.get()
            ),
            figsize=(figure_width, figure_height),
            legend_location=legend_location,
            legend_anchor=legend_anchor,
            legend_fontsize=self._parse_optional_float(self.legend_size_var.get(), "Legend font size"),
            legend_columns=int(self.legend_columns_var.get()),
            legend_title=self.legend_title_var.get().strip(),
            legend_frame=self.legend_frame_var.get(),
            xlabel_size=self._parse_optional_float(self.xlabel_size_var.get(), "X label size"),
            ylabel_size=self._parse_optional_float(self.ylabel_size_var.get(), "Y label size"),
            title_size=self._parse_optional_float(self.title_size_var.get(), "Title size"),
            tick_size=self._parse_optional_float(self.tick_size_var.get(), "Tick label size"),
            xlabel_position=self._parse_position(self.xlabel_position_var.get(), "X label position"),
            ylabel_position=self._parse_position(self.ylabel_position_var.get(), "Y label position"),
            title_position=self._parse_position(self.title_position_var.get(), "Title position"),
            colors=self._plot_colors,
            legend_order=self._legend_order,
        )

    def _get_render_style(self, name):
        """Return a Matplotlib style with the selected qualitative line palette."""
        values = get_style(name)
        colors = LINE_COLOR_PRESETS.get(self.line_palette_var.get())
        if colors:
            values["axes.prop_cycle"] = cycler(color=colors)
        return values

    # ========================================================
    # Scheduling
    # ========================================================

    def schedule_redraw(
        self,
        event=None,
        series_changed=False,
    ):
        if self._loading_series:
            return
        self._pending_series_change = self._pending_series_change or series_changed

        if self.redraw_job is not None:
            try:
                self.root.after_cancel(
                    self.redraw_job
                )

            except Exception:
                pass

        self.redraw_job = (
            self.root.after(
                250,
                lambda:
                    self._redraw(
                        series_changed=self._pending_series_change
                    ),
            )
        )

    def _deactivate_selector(self):
        if self._rectangle_selector is not None:
            self._rectangle_selector.set_active(False)
            self._rectangle_selector = None

    def start_zoom_selection(self):
        if self.ax is None:
            return
        self._deactivate_selector()
        self._annotation_mode = "zoom"
        self._rectangle_selector = RectangleSelector(
            self.ax, self._on_drag_selection, useblit=False, button=[1],
            minspanx=3, minspany=3, spancoords="pixels", interactive=False,
        )
        self.plot_info.configure(text="Drag over the region to enlarge")

    def start_annotation_mode(self):
        if self.ax is None:
            return
        self._deactivate_selector()
        kind = self.annotation_kind.get()
        if kind in {"shaded region", "brace"}:
            self._annotation_mode = kind
            self._rectangle_selector = RectangleSelector(
                self.ax, self._on_drag_selection, useblit=False, button=[1],
                minspanx=3, minspany=3, spancoords="pixels", interactive=False,
            )
            self.plot_info.configure(text=f"Drag to place a {kind}")
        else:
            self._annotation_mode = kind
            self._pending_arrow = None
            self.plot_info.configure(text=f"Click on the graph to place a {kind}")

    def _on_drag_selection(self, press, release):
        mode = self._annotation_mode
        self._deactivate_selector()
        self._annotation_mode = None
        if not all((press.xdata is not None, press.ydata is not None, release.xdata is not None, release.ydata is not None)):
            return
        x0, x1 = sorted((float(press.xdata), float(release.xdata)))
        y0, y1 = sorted((float(press.ydata), float(release.ydata)))
        try:
            panel = self.axes.index(self.ax)
        except ValueError:
            panel = 0
        if x0 == x1 or y0 == y1:
            return
        if mode == "zoom":
            self.inset_regions.append({"xlim": [x0, x1], "ylim": [y0, y1], "panel": panel})
        elif mode == "shaded region":
            label = simpledialog.askstring("Region label", "Optional label:", parent=self.root) or ""
            self.annotations.append({"type": "region", "x0": x0, "x1": x1, "y0": y0, "y1": y1, "text": label, "panel": panel})
        elif mode == "brace":
            label = simpledialog.askstring("Brace label", "Label for this interval:", parent=self.root)
            if label:
                self.annotations.append({"type": "brace", "x0": x0, "x1": x1, "y": y1, "text": label, "panel": panel})
        self.schedule_redraw()

    def _handle_annotation_click(self, event):
        if self._annotation_mode not in {"text", "arrow", "vertical line", "horizontal line"}:
            return
        if event.inaxes is not self.ax or event.xdata is None or event.ydata is None:
            return
        kind = self._annotation_mode
        point = [float(event.xdata), float(event.ydata)]
        try:
            panel = self.axes.index(self.ax)
        except ValueError:
            panel = 0
        if kind == "arrow":
            if self._pending_arrow is None:
                self._pending_arrow = point
                self.plot_info.configure(text="Click the arrow head")
                return
            text = simpledialog.askstring("Arrow label", "Optional label:", parent=self.root) or ""
            self.annotations.append({"type": "arrow", "xy": point, "xytext": self._pending_arrow, "text": text, "panel": panel})
        elif kind == "text":
            text = simpledialog.askstring("Plot annotation", "Text:", parent=self.root)
            if text:
                self.annotations.append({"type": "text", "xy": point, "text": text, "panel": panel})
        elif kind == "vertical line":
            self.annotations.append({"type": "vline", "x": point[0], "panel": panel})
        elif kind == "horizontal line":
            self.annotations.append({"type": "hline", "y": point[1], "panel": panel})
        self._pending_arrow = None
        self._annotation_mode = None
        self.schedule_redraw()

    def clear_annotations(self):
        self.annotations.clear()
        self._annotation_mode = None
        self._deactivate_selector()
        self.schedule_redraw()

    def _refresh_text_annotations(self):
        choices = tuple(
            f"{index + 1}. {' '.join(item['text'].split())[:65]}"
            for index, item in enumerate(self.annotations)
            if item.get("text") and item["type"] in {"text", "arrow", "region", "brace"}
        )
        current = self.annotation_text_combo.get()
        self.annotation_text_combo.configure(values=choices)
        if current not in choices:
            self.annotation_text_combo.set(choices[0] if choices else "")
        self.edit_annotation_button.configure(state="normal" if choices else "disabled")

    def edit_selected_annotation(self):
        selection = self.annotation_text_combo.get()
        if not selection:
            return
        item = self.annotations[int(selection.split(".", 1)[0]) - 1]
        artist = next((artist for artist, entry in self._annotation_artist_map.items() if entry is item), None)
        if artist is None:
            messagebox.showinfo("Plot text", "Assign a visible curve to this annotation's panel first.", parent=self.root)
            return
        self._edit_annotation(item, artist)

    def _edit_annotation(self, item, artist):
        self._dragging_annotation = None
        dialog = TextAnnotationDialog(self.root, item, artist)
        self.root.wait_window(dialog)
        if dialog.result is not None:
            item.clear()
            item.update(dialog.result)
            self.schedule_redraw()

    def clear_insets(self):
        self.inset_regions.clear()
        self._annotation_mode = None
        self._deactivate_selector()
        self.schedule_redraw()

    def _draw_annotations(self, ax=None, *, panel=None):
        ax = ax or self.ax
        interactive = ax in self.axes
        if panel is None:
            panel = self.axes.index(ax) if interactive else 0
        for item in self.annotations:
            if item.get("panel", 0) != panel:
                continue
            kind = item["type"]
            if kind == "vline":
                ax.axvline(item["x"], color=PALETTE["coral"], linestyle="--", linewidth=1.5)
            elif kind == "hline":
                ax.axhline(item["y"], color=PALETTE["coral"], linestyle="--", linewidth=1.5)
            elif kind == "region":
                ax.add_patch(Rectangle(
                    (item["x0"], item["y0"]), item["x1"] - item["x0"], item["y1"] - item["y0"],
                    facecolor=PALETTE["teal"], edgecolor=PALETTE["teal"], alpha=0.14,
                ))
            elif kind == "brace":
                y, height = item["y"], 0.035 * abs(ax.get_ylim()[1] - ax.get_ylim()[0])
                ax.plot([item["x0"], item["x0"], item["x1"], item["x1"]], [y-height, y, y, y-height], color=PALETTE["accent"], clip_on=False)
            if item.get("text") and kind in {"text", "arrow", "region", "brace"}:
                artist = draw_annotation_text(ax, item, interactive=interactive, arrow_color=PALETTE["accent"])
                if interactive:
                    self._annotation_artist_map[artist] = item

    def _draw_uncertainty_bands(self, ax, records, *, identify=False):
        records_by_id = {record.series_id: record for record in records}
        legend_overlays = {}
        for band in self.uncertainty_bands:
            lower = records_by_id.get(band["lower_id"])
            upper = records_by_id.get(band["upper_id"])
            if lower is None or upper is None:
                continue
            x_lower, y_lower = prepare_series_data(lower.series)
            x_upper, y_upper = prepare_series_data(upper.series)
            valid_lower = np.isfinite(x_lower) & np.isfinite(y_lower)
            valid_upper = np.isfinite(x_upper) & np.isfinite(y_upper)
            x_lower, y_lower = x_lower[valid_lower], y_lower[valid_lower]
            x_upper, y_upper = x_upper[valid_upper], y_upper[valid_upper]
            if len(x_lower) < 2 or len(x_upper) < 2:
                continue
            left = max(float(x_lower.min()), float(x_upper.min()))
            right = min(float(x_lower.max()), float(x_upper.max()))
            if left >= right:
                continue
            grid = np.unique(np.concatenate((x_lower[(x_lower >= left) & (x_lower <= right)], x_upper[(x_upper >= left) & (x_upper <= right)])))
            if len(grid) < 2:
                continue
            low = np.interp(grid, x_lower, y_lower)
            high = np.interp(grid, x_upper, y_upper)
            label = band.get("label") or f"{lower.series.name} – {upper.series.name}"
            gid = f"band-{band['band_id']}" if identify else None
            fill = ax.fill_between(grid, low, high, color=band["color"], alpha=band["alpha"], label=label,
                                   linewidth=0, zorder=0.5, gid=gid)
            mean = 0.5 * (low + high)
            center, = ax.plot(
                grid,
                mean,
                color=band["color"],
                alpha=0.98,
                linewidth=1.8,
                linestyle="--",
                label="_nolegend_",
                zorder=2.5,
                gid=f"{gid}-mean" if gid is not None else None,
            )
            legend_overlays[fill] = center
        return legend_overlays

    def _draw_panel_plot(self, ax, records, config):
        legend_overlays = self._draw_uncertainty_bands(ax, records, identify=True)
        draw_plot(
            ax, [record.series for record in records], config, clear=False,
            series_ids=[f"series-{record.series_id}" for record in records],
            legend_overlays=legend_overlays,
        )

    def _pick_annotation(self, event):
        if event.mouseevent.button == 1 and not event.mouseevent.dblclick and event.artist in self._annotation_artist_map:
            self.ax = event.artist.axes
            self._dragging_annotation = (event.artist, self._annotation_artist_map[event.artist])

    def _move_annotation(self, event):
        if self._dragging_annotation is None or event.inaxes is not self.ax or event.xdata is None or event.ydata is None:
            return
        artist, item = self._dragging_annotation
        position = [float(event.xdata), float(event.ydata)]
        set_text_position(item, position)
        artist.set_position(position)
        self.canvas.draw_idle()

    def _end_annotation_drag(self, event):
        self._dragging_annotation = None

    def _draw_insets(self, config, series, ax=None):
        ax = ax or self.ax
        panel = self.axes.index(ax) if ax in self.axes else 0
        inset_config = replace(config, legend="none")
        for region in self.inset_regions:
            if region.get("panel", 0) != panel:
                continue
            inset = inset_axes(ax, width="36%", height="36%", loc="upper right", borderpad=1.0)
            zoom_config = replace(inset_config, xlim=tuple(region["xlim"]), ylim=tuple(region["ylim"]))
            if ax in self.axes:
                panel_records = [record for record in self.records if record.subplot_index == panel]
                self._draw_uncertainty_bands(inset, panel_records)
            draw_plot(inset, series, zoom_config, clear=False)
            mark_inset(ax, inset, loc1=2, loc2=4, fc="none", ec=PALETTE["muted"], lw=0.9)

    # ========================================================
    # Redraw
    # ========================================================

    def _scale_preview(self, config):
        """Fit a physical-size figure into its canvas without changing point sizes."""
        widget = self.canvas.get_tk_widget()
        width, height = widget.winfo_width(), widget.winfo_height()
        if width < 10 or height < 10:
            return
        dpi = min(100., width / config.figsize[0], height / config.figsize[1])
        self.figure.set_dpi(dpi)
        # Keep the rendered buffer at the actual Tk canvas size. Only preview
        # pixels per point change; exported physical dimensions remain separate.
        self.figure.set_size_inches(width / dpi, height / dpi, forward=False)

    def _redraw(
        self,
        series_changed=False,
    ):
        self.redraw_job = None
        series_changed = series_changed or self._pending_series_change
        self._pending_series_change = False
        self._last_plot_error = None
        try:
            if (
                series_changed
                and self.selected_index
                is not None
            ):
                self._apply_selected_series_controls()

            config = self._get_figure_config()
            if not self._exporting:
                self._scale_preview(config)
            series = [
                record.series
                for record
                in self.records
            ]

            # ------------------------------------------------
            # Recreate axes under the selected rc style
            # ------------------------------------------------

            rows, columns = self._subplot_layout()
            panel_count = rows * columns
            for index, record in enumerate(self.records):
                record.subplot_index = min(max(record.subplot_index, 0), panel_count - 1)
                self._update_tree_record(index)
            if hasattr(self, "subplot_combo"):
                self.subplot_combo.configure(values=tuple(str(index) for index in range(1, panel_count + 1)))
                if self.selected_index is not None and 0 <= self.selected_index < len(self.records):
                    self.subplot_index_var.set(str(self.records[self.selected_index].subplot_index + 1))
            panel_series = [
                [record.series for record in self.records if record.subplot_index == panel]
                for panel in range(panel_count)
            ]
            panel_records = [
                [record for record in self.records if record.subplot_index == panel]
                for panel in range(panel_count)
            ]
            self._refresh_panel_targets(panel_count)
            configs = [self._panel_config(i, config) for i in range(panel_count)]
            validate_shared_axes([cfg for cfg, group in zip(configs, panel_series) if group], self.share_x_var.get(), self.share_y_var.get())
            # Disconnect Matplotlib's per-legend drag callbacks before
            # removing the axes. Otherwise old draggable legends keep their
            # canvas callbacks after repeated redraws and can stall input.
            for previous_ax in self.axes:
                previous_legend = previous_ax.get_legend()
                if previous_legend is not None:
                    previous_legend.set_draggable(False)
            self.figure.clear()
            with plt.rc_context(self._get_render_style(config.style)):
                axes_grid = self.figure.subplots(rows, columns, sharex=self.share_x_var.get(), sharey=self.share_y_var.get(), squeeze=False)
            self.axes = list(axes_grid.flat)
            active_panel = 0
            if self.selected_index is not None and 0 <= self.selected_index < len(self.records):
                active_panel = self.records[self.selected_index].subplot_index
            if not panel_series[active_panel]:
                active_panel = next((i for i, group in enumerate(panel_series) if group), 0)
            self.ax = self.axes[active_panel]
            self._hover_artists = {}
            self._annotation_artist_map = {}
            style = self._get_render_style(config.style)
            with plt.rc_context(
                style
            ):
                for panel, (ax, group) in enumerate(zip(self.axes, panel_series)):
                    if not group:
                        ax.set_visible(False)
                        continue
                    panel_settings = configs[panel]
                    with plt.rc_context(self._get_render_style(panel_settings.style)):
                        self._draw_panel_plot(ax, panel_records[panel], panel_settings)
                        self._draw_annotations(ax)
                        self._draw_insets(panel_settings, group, ax=ax)
                    hover_label = ax.annotate(
                        "", xy=(0, 0), xytext=(12, 12), textcoords="offset points",
                        bbox={"boxstyle": "round,pad=0.4", "fc": "#10263d", "ec": "#00a89d", "alpha": 0.96},
                        color="white", fontsize=8, zorder=20, visible=False, annotation_clip=False,
                    )
                    hover_label.set_in_layout(False)
                    (hover_marker,) = ax.plot(
                        [], [], linestyle="none", marker="o", markersize=10,
                        markerfacecolor="#ffd166", markeredgecolor="#10263d",
                        markeredgewidth=1.8, zorder=21, visible=False,
                    )
                    self._hover_artists[ax] = (hover_marker, hover_label)
                    legend_artist = ax.get_legend()
                    if legend_artist is not None:
                        legend_artist.set_draggable(True, update="loc")
                if any(cfg.legend == "outside" for cfg in configs):
                    self.figure.tight_layout(
                        rect=(
                            0,
                            0,
                            0.82,
                            1,
                        )
                    )

                else:
                    self.figure.tight_layout(
                        pad=2.0
                    )

            self._refresh_text_annotations()
            self.canvas.draw_idle()

            # ------------------------------------------------
            # Info
            # ------------------------------------------------

            visible = [
                item
                for item in series
                if item.visible
            ]
            points = sum(
                item.n_points
                for item in visible
            )
            if not series:
                self.empty_state.grid()
                info = (
                    "No datasets loaded"
                )

            else:
                self.empty_state.grid_remove()
                info = (
                    f"{len(visible)} visible / "
                    f"{len(series)} series"
                    f"   •   {points} points"
                )

            self.plot_info.configure(text=info, style="Muted.TLabel")
            self._refresh_bands_tree()

        except ValueError as exc:
            self._last_plot_error = exc

            # Temporary invalid text entries are normal while
            # editing. Do not interrupt the user with popups.
            self.plot_info.configure(
                text=(
                    f"Pending: {exc}"
                ), style="Status.Warning.TLabel"
            )

        except Exception as exc:
            self._last_plot_error = exc
            self.plot_info.configure(
                text=(
                    f"Plot error: {exc}"
                ), style="Status.Error.TLabel"
            )

    # ========================================================
    # Export
    # ========================================================

    @staticmethod
    def _project_value(value):
        if value is None:
            return None
        try:
            missing = pd.isna(value)
            if isinstance(missing, (bool, np.bool_)) and missing:
                return None
        except (TypeError, ValueError):
            pass
        if isinstance(value, np.generic):
            value = value.item()
        if isinstance(value, float) and not math.isfinite(value):
            return None
        if isinstance(value, (str, int, float, bool)):
            return value
        if hasattr(value, "isoformat"):
            return value.isoformat()
        return str(value)

    @staticmethod
    def _project_array(values):
        return [
            float(value) if math.isfinite(float(value)) else None
            for value in values
        ]

    def _project_payload(self):
        sources = {}
        source_ids = {}
        records = []
        for record in self.records:
            source_id = None
            if record.data is not None:
                key = id(record.data)
                if key not in source_ids:
                    source_id = f"source_{len(source_ids) + 1}"
                    source_ids[key] = source_id
                    sources[source_id] = {
                        "filename": record.filename,
                        "columns": [str(column) for column in record.data.columns],
                        "rows": [
                            [self._project_value(value) for value in row]
                            for row in record.data.itertuples(index=False, name=None)
                        ],
                    }
                else:
                    source_id = source_ids[key]

            series = vars(record.series).copy()
            series["x"] = self._project_array(record.series.x)
            series["y"] = self._project_array(record.series.y)
            records.append({
                "filename": record.filename,
                "source_id": source_id,
                "x_column": record.x_column,
                "y_column": record.y_column,
                "series": series,
                "function": asdict(record.function) if record.function else None,
                "calculation_expression": record.calculation_expression,
                "subplot_index": record.subplot_index,
                "series_id": record.series_id,
            })

        dpi = int(self.export_dpi_var.get())
        if not 72 <= dpi <= 1200:
            raise ValueError("PNG resolution must be between 72 and 1,200 dpi.")
        return {
            "format": "phystools-plotlab",
            "version": 2,
            "plot": asdict(self._get_figure_config()),
            "line_palette": self.line_palette_var.get(),
            "panels": {str(index): values for index, values in self._panel_configs.items()},
            "editing_panel": self._editing_panel,
            "subplot_layout": {
                "rows": int(self.subplot_rows_var.get()),
                "columns": int(self.subplot_columns_var.get()),
                "share_x": self.share_x_var.get(),
                "share_y": self.share_y_var.get(),
            },
            "export_dpi": dpi,
            "selected_index": self.selected_index,
            "sources": sources,
            "records": records,
            "annotations": self.annotations,
            "inset_regions": self.inset_regions,
            "uncertainty_bands": self.uncertainty_bands,
        }

    def save_project(self):
        try:
            if self.selected_index is not None:
                self._apply_selected_series_controls()
            payload = self._project_payload()
        except Exception as exc:
            messagebox.showerror("Could not save project", str(exc), parent=self.root)
            return
        filename = filedialog.asksaveasfilename(
            parent=self.root,
            title="Save PlotLab project",
            defaultextension=".plotlab",
            initialfile="plotlab_project.plotlab",
            filetypes=[("PlotLab project", "*.plotlab"), ("JSON", "*.json")],
        )
        if not filename:
            return
        try:
            with open(filename, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, indent=2, ensure_ascii=False, allow_nan=False)
            self.plot_info.configure(text=f"Project saved: {Path(filename).name}")
        except Exception as exc:
            messagebox.showerror("Could not save project", str(exc), parent=self.root)

    def save_current_style(self):
        current = STYLE_PRESETS.get(self.style_var.get(), STYLE_PRESETS["thesis"])
        initial = dict(current)
        initial.setdefault("phystools.colors", ("#1769aa", "#ee795d", "#00a89d", "#7656a5"))
        dialog = StylePresetDialog(self.root, initial)
        self.root.wait_window(dialog)
        if dialog.result is None:
            return
        result = dialog.result
        values = dict(current)
        values["font.family"] = result["font"]
        values["font.size"] = result["size"]
        values["axes.labelsize"] = result["size"] * 1.25
        values["axes.titlesize"] = result["size"] * 1.2
        values["xtick.labelsize"] = result["size"]
        values["ytick.labelsize"] = result["size"]
        values["legend.fontsize"] = result["size"] * 0.85
        values["lines.linewidth"] = result["linewidth"]
        values["phystools.colors"] = result["colors"]
        try:
            save_custom_style(result["name"], values)
            style_combo = self.style_combo
            style_combo.configure(values=style_names())
            self.style_var.set(result["name"])
            self.schedule_redraw()
            self.plot_info.configure(text=f"Saved style: {result['name']}")
        except Exception as exc:
            messagebox.showerror("Could not save style", str(exc), parent=self.root)

    @staticmethod
    def _restore_position(value):
        return "" if value is None else f"{value[0]:g}, {value[1]:g}"

    def _restore_plot_controls(self, config, dpi):
        self._plot_colors = dict(config.get("colors", {}))
        self._legend_order = tuple(config.get("legend_order", ()))

        def set_text(variable, value):
            variable.set("" if value is None else str(value))

        for key, variable in (
            ("xlabel", self.xlabel_var),
            ("ylabel", self.ylabel_var),
            ("title", self.title_var),
            ("xscale", self.x_axis_scale_var),
            ("yscale", self.y_axis_scale_var),
            ("legend", self.legend_var),
            ("style", self.style_var),
            ("legend_location", self.legend_location_var),
            ("legend_fontsize", self.legend_size_var),
            ("legend_columns", self.legend_columns_var),
            ("legend_title", self.legend_title_var),
            ("xlabel_size", self.xlabel_size_var),
            ("ylabel_size", self.ylabel_size_var),
            ("title_size", self.title_size_var),
            ("tick_size", self.tick_size_var),
        ):
            set_text(variable, config.get(key))
        xlim, ylim = config.get("xlim"), config.get("ylim")
        set_text(self.xmin_var, xlim[0] if xlim else None)
        set_text(self.xmax_var, xlim[1] if xlim else None)
        set_text(self.ymin_var, ylim[0] if ylim else None)
        set_text(self.ymax_var, ylim[1] if ylim else None)
        anchor = config.get("legend_anchor")
        set_text(self.legend_anchor_x_var, anchor[0] if anchor else None)
        set_text(self.legend_anchor_y_var, anchor[1] if anchor else None)
        preset = STYLE_PRESETS.get(config.get("style"), {})
        legend_frame = config.get("legend_frame")
        self.legend_frame_var.set(preset.get("legend.frameon", True) if legend_frame is None else legend_frame)
        self.line_palette_var.set(config.get("line_palette", "Okabe–Ito (lines)"))
        self.grid_var.set(config.get("grid", False))
        minor_ticks = config.get("minor_ticks")
        self.minor_ticks_var.set(preset.get("xtick.minor.visible", True) if minor_ticks is None else minor_ticks)
        for key, variable in (
            ("xlabel_position", self.xlabel_position_var),
            ("ylabel_position", self.ylabel_position_var),
            ("title_position", self.title_position_var),
        ):
            variable.set(self._restore_position(config.get(key)))
        width, height = config.get("figsize", (8.5, 6.5))
        self.figure_width_var.set(str(width))
        self.figure_height_var.set(str(height))
        self.export_dpi_var.set(str(dpi))

    def load_project(self):
        filename = filedialog.askopenfilename(
            parent=self.root,
            title="Load PlotLab project",
            filetypes=[("PlotLab project", "*.plotlab *.json"), ("All files", "*.*")],
        )
        if not filename:
            return
        try:
            with open(filename, encoding="utf-8") as stream:
                payload = json.load(stream)
            if payload.get("format") != "phystools-plotlab" or payload.get("version") not in (1, 2):
                raise ValueError("This file is not a supported PlotLab project.")
            config = payload["plot"]
            PlotConfig(**config)
            get_style(config["style"])
            panel_settings = {}
            for key, values in payload.get("panels", {}).items():
                index = int(key)
                if not 0 <= index < 16:
                    raise ValueError("A saved panel index is outside the supported grid.")
                panel_settings[index] = asdict(PlotConfig(**values))
                get_style(values["style"])
            editing_panel = payload.get("editing_panel")
            if editing_panel is not None and (not isinstance(editing_panel, int) or not 0 <= editing_panel < 16):
                raise ValueError("Invalid saved settings target.")
            subplot_layout = payload.get("subplot_layout", {})
            layout_rows = int(subplot_layout.get("rows", 1))
            layout_columns = int(subplot_layout.get("columns", 1))
            if not 1 <= layout_rows <= 4 or not 1 <= layout_columns <= 4:
                raise ValueError("Saved subplot rows and columns must be between 1 and 4.")
            sources = {
                source_id: pd.DataFrame.from_records(
                    source["rows"], columns=source["columns"],
                )
                for source_id, source in payload["sources"].items()
            }
            records = []
            for item in payload["records"]:
                source_id = item["source_id"]
                data = sources.get(source_id) if source_id else None
                if source_id and data is None:
                    raise ValueError(f"Missing embedded data table: {source_id}")
                series_values = item["series"]
                series_values["x"] = [np.nan if value is None else value for value in series_values["x"]]
                series_values["y"] = [np.nan if value is None else value for value in series_values["y"]]
                series = PlotSeries(**series_values)
                function_data = item.get("function")
                function = FunctionSpec(**function_data) if function_data else None
                if (function is None) == (data is None):
                    raise ValueError("Each series must contain either embedded table data or a function definition.")
                if data is not None and not (
                    0 <= item["x_column"] < data.shape[1]
                    and 0 <= item["y_column"] < data.shape[1]
                ):
                    raise ValueError("A saved series refers to a missing data column.")
                records.append(SeriesRecord(
                    filename=item["filename"],
                    data=data,
                    x_column=item["x_column"],
                    y_column=item["y_column"],
                    series=series,
                    function=function,
                    calculation_expression=item.get("calculation_expression"),
                    subplot_index=int(item.get("subplot_index", 0)),
                    series_id=item.get("series_id", uuid4().hex),
                ))
            dpi = int(payload.get("export_dpi", 300))
            if not 72 <= dpi <= 1200:
                raise ValueError("Saved PNG resolution must be between 72 and 1,200 dpi.")
            selected = payload.get("selected_index")
            if selected is not None and not 0 <= selected < len(records):
                selected = None
            annotations = payload.get("annotations", [])
            inset_regions = payload.get("inset_regions", [])
            uncertainty_bands = [
                {**band, "band_id": band.get("band_id") or uuid4().hex}
                for band in payload.get("uncertainty_bands", [])
            ]
            series_ids = {record.series_id for record in records}
            for band in uncertainty_bands:
                if band.get("lower_id") not in series_ids or band.get("upper_id") not in series_ids:
                    raise ValueError("A saved uncertainty band refers to a missing curve.")
        except Exception as exc:
            messagebox.showerror("Could not load project", str(exc), parent=self.root)
            return

        self._loading_series = True
        try:
            self.records = records
            self.annotations = annotations
            self.inset_regions = inset_regions
            self.uncertainty_bands = uncertainty_bands
            self.subplot_rows_var.set(str(layout_rows))
            self.subplot_columns_var.set(str(layout_columns))
            self.share_x_var.set(bool(subplot_layout.get("share_x", False)))
            self.share_y_var.set(bool(subplot_layout.get("share_y", False)))
            self.selected_index = None
            self._figure_config = dict(config)
            self._panel_configs = panel_settings
            self._editing_panel = None
            self.panel_target.set("Figure defaults")
            config_with_palette = dict(config)
            config_with_palette["line_palette"] = payload.get("line_palette", "Okabe–Ito (lines)")
            self._restore_plot_controls(config_with_palette, dpi)
            self._loaded_plot_controls = asdict(self._get_plot_config())
            self._refresh_tree()
            if selected is not None:
                self._select_tree_index(selected)
            else:
                self.function_info_var.set("")
                self.x_column_combo.configure(state="disabled")
                self.y_column_combo.configure(state="disabled")
                self.edit_function_button.configure(state="disabled")
                self.calculate_function_button.configure(state="disabled")
                self.edit_calculation_button.configure(state="disabled")
                self.add_columns_button.configure(state="disabled")
            self._loading_series = False
            if editing_panel is not None and editing_panel < layout_rows * layout_columns:
                self._set_panel_target(editing_panel, defaults=PlotConfig(**config))
            self._get_figure_config()
            self._redraw()
            if self._last_plot_error is not None:
                raise ValueError(str(self._last_plot_error))
        except Exception as exc:
            messagebox.showerror("Could not load project", str(exc), parent=self.root)
        finally:
            self._loading_series = False

    def _pdf_export_options(self, suffix, parent):
        if suffix != ".pdf":
            return {}
        dialog = PdfExportDialog(parent)
        self.root.wait_window(dialog)
        return dialog.result

    def export_current_figure(self, parent=None):
        parent = parent or self.root
        if not self.records:
            messagebox.showwarning(
                "Nothing to export",
                "Load at least one dataset first.",
            )
            return

        # Make sure the figure reflects all current settings.
        try:
            if (
                self.selected_index
                is not None
            ):
                self._apply_selected_series_controls()

            self._redraw()
            if self._last_plot_error is not None:
                raise ValueError(str(self._last_plot_error))

        except Exception as exc:
            messagebox.showerror(
                "Plot error",
                str(exc),
            )
            return

        filename = (
            filedialog.asksaveasfilename(
                parent=parent,
                title="Export figure",
                defaultextension=".pdf",
                filetypes=[
                    (
                        "PDF",
                        "*.pdf",
                    ),
                    (
                        "SVG",
                        "*.svg",
                    ),
                    (
                        "PNG",
                        "*.png",
                    ),
                ],
            )
        )
        if not filename:
            return
        options = self._pdf_export_options(Path(filename).suffix.lower(), parent)
        if options is None:
            return

        try:
            dpi = int(self.export_dpi_var.get())
            if not 72 <= dpi <= 1200:
                raise ValueError("PNG resolution must be between 72 and 1,200 dpi.")
            preview_size = self.figure.get_size_inches().copy()
            preview_dpi = self.figure.dpi
            config = self._get_figure_config()
            export_size = config.figsize
            try:
                # The interactive preview follows the resizable canvas;
                # requested physical dimensions apply only to the file.
                self._exporting = True
                self.figure.set_dpi(100.)
                self.figure.set_size_inches(*export_size, forward=False)
                self._redraw()
                if self._last_plot_error is not None:
                    raise ValueError(str(self._last_plot_error))
                export_figure(self.figure, filename, dpi=dpi, crop=self._crop_export(config), **options)
            finally:
                self._exporting = False
                self.figure.set_dpi(preview_dpi)
                self.figure.set_size_inches(*preview_size, forward=False)
                self._redraw()
            self.plot_info.configure(
                text=(
                    "Exported: "
                    f"{Path(filename).name}"
                )
            )

        except Exception as exc:
            messagebox.showerror(
                "Export error",
                str(exc),
            )

    @staticmethod
    def _crop_export(config):
        """Keep the recommended physical dimensions when the preset size is in use."""
        preset_format = PRESET_FORMATS.get(config.style)
        return preset_format is None or config.figsize != preset_format[0]

    def preview_export(self):
        """Show the plot rendered at its requested physical export dimensions."""
        if not self.records:
            messagebox.showwarning("Nothing to preview", "Load at least one dataset first.", parent=self.root)
            return
        try:
            if self.selected_index is not None:
                self._apply_selected_series_controls()
            config = self._get_figure_config()
            dpi = int(self.export_dpi_var.get())
            if not 72 <= dpi <= 1200:
                raise ValueError("PNG resolution must be between 72 and 1,200 dpi.")
            self._redraw()
            if self._last_plot_error is not None:
                raise ValueError(str(self._last_plot_error))

            # Use an independent Matplotlib figure so previewing cannot disturb
            # the interactive canvas or its draggable legend state.
            figure = plt.Figure(figsize=config.figsize, dpi=100, facecolor=PALETTE["surface"])
            canvas = FigureCanvasAgg(figure)
            rows, columns = self._subplot_layout()
            with plt.rc_context(self._get_render_style(config.style)):
                grid = figure.subplots(rows, columns, sharex=self.share_x_var.get(),
                                       sharey=self.share_y_var.get(), squeeze=False)
            axes = list(grid.flat)
            records_by_panel = [
                [record for record in self.records if record.subplot_index == panel]
                for panel in range(len(axes))
            ]
            configs = [self._panel_config(i, config) for i in range(len(axes))]
            for panel, (ax, panel_records, panel_config) in enumerate(zip(axes, records_by_panel, configs)):
                if not panel_records:
                    ax.set_visible(False)
                    continue
                series = [record.series for record in panel_records]
                with plt.rc_context(self._get_render_style(panel_config.style)):
                    self._draw_panel_plot(ax, panel_records, panel_config)
                    self._draw_export_annotations(ax, panel)
                    self._draw_export_insets(ax, panel, panel_config, series, panel_records)
            if any(item.legend == "outside" for item in configs):
                figure.tight_layout(rect=(0, 0, 0.82, 1))
            else:
                figure.tight_layout(pad=2.0)
            canvas.draw()

            dialog = tk.Toplevel(self.root)
            dialog.title("Export preview — PlotLab")
            dialog.transient(self.root)
            dialog.geometry("980x760")
            dialog.minsize(560, 420)
            dialog.rowconfigure(1, weight=1)
            dialog.columnconfigure(0, weight=1)
            ttk.Label(
                dialog,
                text=f"PDF / SVG preview  •  {config.figsize[0]:g} × {config.figsize[1]:g} in",
                style="PlotTitle.TLabel", padding=(14, 10),
            ).grid(row=0, column=0, sticky="w")
            preview_frame = ttk.Frame(dialog, padding=12, style="Surface.TFrame")
            preview_frame.grid(row=1, column=0, sticky="nsew")
            preview_frame.rowconfigure(0, weight=1)
            preview_frame.columnconfigure(0, weight=1)
            preview_canvas = FigureCanvasTkAgg(figure, master=preview_frame)
            preview_widget = preview_canvas.get_tk_widget()
            preview_widget.grid(row=0, column=0, sticky="nsew")
            preview_widget.configure(highlightthickness=0)
            preview_canvas.draw()
            toolbar = NavigationToolbar2Tk(preview_canvas, preview_frame, pack_toolbar=False)
            toolbar.update()
            toolbar.grid(row=1, column=0, sticky="ew")
            footer = ttk.Frame(dialog, padding=(12, 4, 12, 12), style="Surface.TFrame")
            footer.grid(row=2, column=0, sticky="ew")
            ttk.Label(
                footer,
                text="La escala en pantalla cambia; las dimensiones físicas del archivo se mantienen.",
                style="Muted.TLabel",
            ).pack(side="left", fill="x", expand=True)
            ttk.Button(footer, text="Export PDF / SVG…", style="Primary.TButton",
                       command=lambda: self.export_current_figure(parent=dialog)).pack(side="right", padx=(8, 0))
            ttk.Button(footer, text="Close", command=dialog.destroy).pack(side="right")
            dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        except Exception as exc:
            messagebox.showerror("Could not create export preview", str(exc), parent=self.root)

    def _draw_export_annotations(self, ax, panel):
        """Draw annotations on the export preview without interactive callbacks."""
        self._draw_annotations(ax, panel=panel)

    def _draw_export_insets(self, ax, panel, config, series, records):
        for region in self.inset_regions:
            if region.get("panel", 0) != panel:
                continue
            inset = inset_axes(ax, width="36%", height="36%", loc="upper right", borderpad=1.0)
            self._draw_uncertainty_bands(inset, records)
            draw_plot(
                inset, series,
                replace(config, legend="none", xlim=tuple(region["xlim"]), ylim=tuple(region["ylim"])),
                clear=False,
            )
            mark_inset(ax, inset, loc1=2, loc2=4, fc="none", ec=PALETTE["muted"], lw=0.9)

    def export_batch(self):
        filenames = filedialog.askopenfilenames(
            parent=self.root,
            title="Choose data files for batch export",
            filetypes=[("Data files", "*.csv *.txt *.dat"), ("All files", "*.*")],
        )
        if not filenames:
            return
        output_dir = filedialog.askdirectory(parent=self.root, title="Choose batch output folder")
        if not output_dir:
            return
        extension = simpledialog.askstring(
            "Batch format", "Export format (pdf, svg, png):", initialvalue="pdf", parent=self.root,
        )
        if extension is None:
            return
        extension = extension.strip().lower().lstrip(".")
        if extension not in {"pdf", "svg", "png"}:
            messagebox.showerror("Invalid format", "Choose pdf, svg, or png.", parent=self.root)
            return
        options = self._pdf_export_options(f".{extension}", self.root)
        if options is None:
            return
        try:
            if self.selected_index is not None:
                self._apply_selected_series_controls()
            config = self._get_figure_config()
            dpi = int(self.export_dpi_var.get())
            if not 72 <= dpi <= 1200:
                raise ValueError("PNG resolution must be between 72 and 1,200 dpi.")
            exported = []
            errors = []
            for filename in filenames:
                try:
                    raw_data = load_table(filename)
                    dialog = ColumnSelectionDialog(self.root, raw_data, filename=filename)
                    self.root.wait_window(dialog)
                    if dialog.result is None:
                        continue
                    data, x_index, y_indices, labels = dialog.result
                    for y_index in y_indices:
                        x, y = prepare_xy(data, x_index, y_index)
                        name = Path(filename).stem
                        if len(y_indices) > 1:
                            name += f" — {labels[y_index]}"
                        series = PlotSeries(name=name, x=x, y=y, kind="line")
                        figure = plt.Figure(figsize=config.figsize)
                        ax = figure.add_subplot(111)
                        with plt.rc_context(self._get_render_style(config.style)):
                            draw_plot(ax, [series], config, clear=False)
                            self._draw_annotations(ax)
                            self._draw_insets(config, [series], ax=ax)
                            figure.tight_layout(rect=(0, 0, 0.82, 1) if config.legend == "outside" else None)
                        safe_name = "".join(char if char.isalnum() or char in "-_" else "_" for char in name).strip("_")
                        target = Path(output_dir) / f"{safe_name}.{extension}"
                        suffix = 2
                        while target.exists():
                            target = Path(output_dir) / f"{safe_name}_{suffix}.{extension}"
                            suffix += 1
                        try:
                            export_figure(figure, target, dpi=dpi, crop=self._crop_export(config), **options)
                        finally:
                            plt.close(figure)
                        exported.append(target.name)
                except Exception as exc:
                    errors.append(f"{Path(filename).name}: {exc}")
            summary = f"Exported {len(exported)} figure(s) to {output_dir}."
            if errors:
                summary += "\n\nSkipped with errors:\n" + "\n".join(errors)
            messagebox.showinfo("Batch export", summary, parent=self.root)
            self.plot_info.configure(text=f"Batch export: {len(exported)} figure(s)")
        except Exception as exc:
            messagebox.showerror("Batch export failed", str(exc), parent=self.root)

# ============================================================
# Main
# ============================================================

def main():
    root = tk.Tk()
    PlotLabApp(
        root
    )
    root.mainloop()

if __name__ == "__main__":
    main()
