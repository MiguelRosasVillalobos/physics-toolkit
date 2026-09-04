import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import numpy as np
import pandas as pd
import sympy as sp

import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import figurecanvastkagg, navigationtoolbar2tk
from scipy.optimize import curve_fit


# ============================================================
# preset models
# ============================================================

preset_models = {
    "padé par con exp(g)": {
        "expression": "x0 + x**2*(a + b*x**2)/(1 + exp(g)*x**2)",
        "defaults": {
            "x0": (0.0, "", "", false),
            "a":  (1.0, "", "", false),
            "b":  (0.0, "", "", false),
            "g":  (0.0, -20.0, 20.0, false),
        },
    },

    "padé par [4/4]": {
        "expression": "x0 + x**2*(a + b*x**2)/(1 + c*x**2 + d*x**4)",
        "defaults": {
            "x0": (0.0, "", "", false),
            "a":  (1.0, "", "", false),
            "b":  (0.0, "", "", false),
            "c":  (1.0, "", "", false),
            "d":  (0.0, "", "", false),
        },
    },

    "polinomio par o(x^4)": {
        "expression": "a0 + a2*x**2 + a4*x**4",
        "defaults": {
            "a0": (0.0, "", "", false),
            "a2": (0.0, "", "", false),
            "a4": (0.0, "", "", false),
        },
    },

    "polinomio par o(x^6)": {
        "expression": "a0 + a2*x**2 + a4*x**4 + a6*x**6",
        "defaults": {
            "a0": (0.0, "", "", false),
            "a2": (0.0, "", "", false),
            "a4": (0.0, "", "", false),
            "a6": (0.0, "", "", false),
        },
    },

    "polinomio o(x^4)": {
        "expression": "a0 + a1*x + a2*x**2 + a3*x**3 + a4*x**4",
        "defaults": {
            "a0": (0.0, "", "", false),
            "a1": (0.0, "", "", false),
            "a2": (0.0, "", "", false),
            "a3": (0.0, "", "", false),
            "a4": (0.0, "", "", false),
        },
    },

    "exponencial": {
        "expression": "y0 + a*exp(-k*x)",
        "defaults": {
            "y0": (0.0, "", "", false),
            "a":  (1.0, "", "", false),
            "k":  (1.0, "", "", false),
        },
    },

    "saturación exponencial": {
        "expression": "y0 + a*(1 - exp(-k*x))",
        "defaults": {
            "y0": (0.0, "", "", false),
            "a":  (1.0, "", "", false),
            "k":  (1.0, "", "", false),
        },
    },

    "potencia": {
        "expression": "a + b*x**p",
        "defaults": {
            "a": (0.0, "", "", false),
            "b": (1.0, "", "", false),
            "p": (1.0, "", "", false),
        },
    },

    "racional simple": {
        "expression": "a + b*x/(1 + c*x)",
        "defaults": {
            "a": (0.0, "", "", false),
            "b": (1.0, "", "", false),
            "c": (1.0, "", "", false),
        },
    },

    "custom": {
        "expression": "x0 + x**2*(a + b*x**2)/(1 + exp(g)*x**2)",
        "defaults": {},
    },
}


# ============================================================
# scrollable sidebar
# ============================================================

class scrollableframe(ttk.frame):

    def __init__(self, parent, width=370):
        super().__init__(parent)

        self.canvas = tk.canvas(
            self,
            width=width,
            highlightthickness=0
        )

        self.scrollbar = ttk.scrollbar(
            self,
            orient="vertical",
            command=self.canvas.yview
        )

        self.inner = ttk.frame(self.canvas)

        self.window_id = self.canvas.create_window(
            (0, 0),
            window=self.inner,
            anchor="nw"
        )

        self.inner.bind(
            "<configure>",
            lambda event:
                self.canvas.configure(
                    scrollregion=self.canvas.bbox("all")
                )
        )

        self.canvas.bind(
            "<configure>",
            self._resize_inner
        )

        self.canvas.configure(
            yscrollcommand=self.scrollbar.set
        )

        self.canvas.pack(
            side=tk.left,
            fill=tk.both,
            expand=true
        )

        self.scrollbar.pack(
            side=tk.right,
            fill=tk.y
        )


    def _resize_inner(self, event):

        self.canvas.itemconfigure(
            self.window_id,
            width=event.width
        )


# ============================================================
# main application
# ============================================================

class curvefitapp:

    def __init__(self, root):

        self.root = root

        self.root.title(
            "general curve fitting tool"
        )

        self.root.geometry(
            "1300x820"
        )

        self.root.minsize(
            1000,
            650
        )

        self.data = none
        self.filename = none

        self.x = none
        self.y = none

        self.model_expression = none
        self.model_callable = none

        self.parameter_names = []
        self.parameter_symbols = []
        self.parameter_rows = {}

        self.fit_parameters = none
        self.fit_errors = none
        self.fit_covariance = none

        self.fit_job = none

        self._setting_expression = false

        self._build_ui()

        self.model_choice.set(
            "padé par con exp(g)"
        )

        self._load_selected_preset()


    # ========================================================
    # ui
    # ========================================================

    def _build_ui(self):

        self.root.columnconfigure(
            0,
            weight=0
        )

        self.root.columnconfigure(
            1,
            weight=1
        )

        self.root.rowconfigure(
            0,
            weight=1
        )


        # ----------------------------------------------------
        # sidebar
        # ----------------------------------------------------

        sidebar = scrollableframe(
            self.root,
            width=390
        )

        sidebar.grid(
            row=0,
            column=0,
            sticky="nsew"
        )

        controls = sidebar.inner

        controls.columnconfigure(
            0,
            weight=1
        )


        # ----------------------------------------------------
        # plot frame
        # ----------------------------------------------------

        plot_frame = ttk.frame(
            self.root,
            padding=6
        )

        plot_frame.grid(
            row=0,
            column=1,
            sticky="nsew"
        )

        plot_frame.rowconfigure(
            0,
            weight=1
        )

        plot_frame.columnconfigure(
            0,
            weight=1
        )


        # ====================================================
        # data
        # ====================================================

        data_box = ttk.labelframe(
            controls,
            text="data",
            padding=8
        )

        data_box.grid(
            row=0,
            column=0,
            sticky="ew",
            padx=8,
            pady=(8, 4)
        )

        data_box.columnconfigure(
            0,
            weight=1
        )


        ttk.button(
            data_box,
            text="load csv / txt",
            command=self.load_file
        ).grid(
            row=0,
            column=0,
            sticky="ew"
        )


        self.file_label = ttk.label(
            data_box,
            text="no file loaded",
            wraplength=330
        )

        self.file_label.grid(
            row=1,
            column=0,
            sticky="w",
            pady=(5, 8)
        )


        # ----------------------------------------------------
        # columns
        # ----------------------------------------------------

        cols = ttk.frame(
            data_box
        )

        cols.grid(
            row=2,
            column=0,
            sticky="ew"
        )

        cols.columnconfigure(
            1,
            weight=1
        )


        ttk.label(
            cols,
            text="x column:"
        ).grid(
            row=0,
            column=0,
            sticky="w"
        )


        self.x_column = tk.stringvar()


        self.x_combo = ttk.combobox(
            cols,
            textvariable=self.x_column,
            state="readonly",
            width=18
        )

        self.x_combo.grid(
            row=0,
            column=1,
            sticky="ew",
            padx=(6, 0)
        )


        ttk.label(
            cols,
            text="y column:"
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=(5, 0)
        )


        self.y_column = tk.stringvar()


        self.y_combo = ttk.combobox(
            cols,
            textvariable=self.y_column,
            state="readonly",
            width=18
        )

        self.y_combo.grid(
            row=1,
            column=1,
            sticky="ew",
            padx=(6, 0),
            pady=(5, 0)
        )


        self.x_combo.bind(
            "<<comboboxselected>>",
            self.schedule_fit
        )

        self.y_combo.bind(
            "<<comboboxselected>>",
            self.schedule_fit
        )


        # ====================================================
        # scaling
        # ====================================================

        scale_box = ttk.labelframe(
            controls,
            text="unit scaling",
            padding=8
        )

        scale_box.grid(
            row=1,
            column=0,
            sticky="ew",
            padx=8,
            pady=4
        )

        scale_box.columnconfigure(
            1,
            weight=1
        )


        self.x_scale = tk.stringvar(
            value="1.0"
        )

        self.y_scale = tk.stringvar(
            value="1.0"
        )


        ttk.label(
            scale_box,
            text="x scale:"
        ).grid(
            row=0,
            column=0,
            sticky="w"
        )


        ttk.entry(
            scale_box,
            textvariable=self.x_scale
        ).grid(
            row=0,
            column=1,
            sticky="ew",
            padx=(8, 0)
        )


        ttk.label(
            scale_box,
            text="y scale:"
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=(5, 0)
        )


        ttk.entry(
            scale_box,
            textvariable=self.y_scale
        ).grid(
            row=1,
            column=1,
            sticky="ew",
            padx=(8, 0),
            pady=(5, 0)
        )


        self.x_scale.trace_add(
            "write",
            lambda *_:
                self.schedule_fit()
        )

        self.y_scale.trace_add(
            "write",
            lambda *_:
                self.schedule_fit()
        )


        # ====================================================
        # labels
        # ====================================================

        labels_box = ttk.labelframe(
            controls,
            text="plot labels",
            padding=8
        )

        labels_box.grid(
            row=2,
            column=0,
            sticky="ew",
            padx=8,
            pady=4
        )

        labels_box.columnconfigure(
            1,
            weight=1
        )


        self.x_label = tk.stringvar(
            value="x"
        )

        self.y_label = tk.stringvar(
            value="f(x)"
        )

        self.plot_title = tk.stringvar(
            value="curve fit"
        )


        ttk.label(
            labels_box,
            text="x label:"
        ).grid(
            row=0,
            column=0,
            sticky="w"
        )


        ttk.entry(
            labels_box,
            textvariable=self.x_label
        ).grid(
            row=0,
            column=1,
            sticky="ew",
            padx=(8, 0)
        )


        ttk.label(
            labels_box,
            text="y label:"
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=(5, 0)
        )


        ttk.entry(
            labels_box,
            textvariable=self.y_label
        ).grid(
            row=1,
            column=1,
            sticky="ew",
            padx=(8, 0),
            pady=(5, 0)
        )


        ttk.label(
            labels_box,
            text="title:"
        ).grid(
            row=2,
            column=0,
            sticky="w",
            pady=(5, 0)
        )


        ttk.entry(
            labels_box,
            textvariable=self.plot_title
        ).grid(
            row=2,
            column=1,
            sticky="ew",
            padx=(8, 0),
            pady=(5, 0)
        )


        self.x_label.trace_add(
            "write",
            lambda *_:
                self.update_plot_labels()
        )

        self.y_label.trace_add(
            "write",
            lambda *_:
                self.update_plot_labels()
        )

        self.plot_title.trace_add(
            "write",
            lambda *_:
                self.update_plot_labels()
        )


        # ====================================================
        # model
        # ====================================================

        model_box = ttk.labelframe(
            controls,
            text="model",
            padding=8
        )

        model_box.grid(
            row=3,
            column=0,
            sticky="ew",
            padx=8,
            pady=4
        )

        model_box.columnconfigure(
            0,
            weight=1
        )


        self.model_choice = tk.stringvar()


        self.model_combo = ttk.combobox(
            model_box,
            textvariable=self.model_choice,
            values=list(
                preset_models.keys()
            ),
            state="readonly"
        )

        self.model_combo.grid(
            row=0,
            column=0,
            sticky="ew"
        )


        self.model_combo.bind(
            "<<comboboxselected>>",
            self._on_model_selected
        )


        ttk.label(
            model_box,
            text="expression (use ** for powers):"
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=(8, 3)
        )


        self.expression_text = tk.text(
            model_box,
            height=4,
            wrap="word"
        )

        self.expression_text.grid(
            row=2,
            column=0,
            sticky="ew"
        )


        self.expression_text.bind(
            "<keyrelease>",
            self._on_expression_edited
        )


        ttk.button(
            model_box,
            text="apply / parse model",
            command=self.apply_model
        ).grid(
            row=3,
            column=0,
            sticky="ew",
            pady=(7, 0)
        )


        self.model_status = ttk.label(
            model_box,
            text=""
        )

        self.model_status.grid(
            row=4,
            column=0,
            sticky="w",
            pady=(5, 0)
        )


        # ====================================================
        # parameters
        # ====================================================

        self.parameters_box = ttk.labelframe(
            controls,
            text="parameters",
            padding=8
        )

        self.parameters_box.grid(
            row=4,
            column=0,
            sticky="ew",
            padx=8,
            pady=4
        )


        # ====================================================
        # fit controls
        # ====================================================

        fit_box = ttk.labelframe(
            controls,
            text="fit",
            padding=8
        )

        fit_box.grid(
            row=5,
            column=0,
            sticky="ew",
            padx=8,
            pady=4
        )

        fit_box.columnconfigure(
            0,
            weight=1
        )


        ttk.button(
            fit_box,
            text="fit now",
            command=self.fit_data
        ).grid(
            row=0,
            column=0,
            sticky="ew"
        )


        self.auto_fit = tk.booleanvar(
            value=true
        )


        ttk.checkbutton(
            fit_box,
            text="automatic refit after changes",
            variable=self.auto_fit
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=(5, 0)
        )


        # ====================================================
        # results
        # ====================================================

        results_box = ttk.labelframe(
            controls,
            text="fit results",
            padding=8
        )

        results_box.grid(
            row=6,
            column=0,
            sticky="ew",
            padx=8,
            pady=(4, 8)
        )

        results_box.columnconfigure(
            0,
            weight=1
        )


        self.result_text = tk.text(
            results_box,
            width=42,
            height=18,
            font=("courier", 9)
        )

        self.result_text.grid(
            row=0,
            column=0,
            sticky="ew"
        )


        # ====================================================
        # plot
        # ====================================================

        self.figure, self.ax = plt.subplots(
            figsize=(8.5, 6.5)
        )


        self.canvas = figurecanvastkagg(
            self.figure,
            master=plot_frame
        )


        self.canvas.get_tk_widget().grid(
            row=0,
            column=0,
            sticky="nsew"
        )


        toolbar_frame = ttk.frame(
            plot_frame
        )

        toolbar_frame.grid(
            row=1,
            column=0,
            sticky="ew"
        )


        toolbar = navigationtoolbar2tk(
            self.canvas,
            toolbar_frame
        )

        toolbar.update()


        self.ax.set_xlabel("x")
        self.ax.set_ylabel("f(x)")
        self.ax.set_title("curve fit")

        self.ax.grid(
            alpha=0.25
        )

        self.figure.tight_layout()

        self.canvas.draw_idle()


    # ========================================================
    # file handling
    # ========================================================

    def load_file(self):

        filename = filedialog.askopenfilename(
            title="select data file",
            filetypes=[
                ("csv files", "*.csv"),
                ("text files", "*.txt"),
                ("data files", "*.dat"),
                ("all files", "*.*"),
            ],
        )


        if not filename:
            return


        try:

            data = pd.read_csv(
                filename,
                header=none,
                sep=none,
                engine="python",
                comment="#",
            )

        except exception as exc:

            messagebox.showerror(
                "error loading file",
                str(exc)
            )

            return


        if data.shape[1] < 2:

            messagebox.showerror(
                "invalid data",
                "the file must contain at least two columns."
            )

            return


        self.data = data
        self.filename = filename


        self.file_label.config(
            text=filename
        )


        names = [
            f"column {i + 1}"
            for i in range(
                data.shape[1]
            )
        ]


        self.x_combo["values"] = names
        self.y_combo["values"] = names


        self.x_column.set(
            names[0]
        )

        self.y_column.set(
            names[1]
        )


        self.schedule_fit(
            force=true
        )


    @staticmethod
    def _column_index(label):

        return (
            int(
                label.split()[-1]
            )
            - 1
        )


    def _get_scaled_data(self):

        if self.data is none:

            raise valueerror(
                "no data file loaded."
            )


        x_idx = self._column_index(
            self.x_column.get()
        )

        y_idx = self._column_index(
            self.y_column.get()
        )


        sx = float(
            self.x_scale.get()
        )

        sy = float(
            self.y_scale.get()
        )


        x = pd.to_numeric(
            self.data.iloc[:, x_idx],
            errors="coerce"
        ).to_numpy(
            dtype=float
        )


        y = pd.to_numeric(
            self.data.iloc[:, y_idx],
            errors="coerce"
        ).to_numpy(
            dtype=float
        )


        x = sx * x
        y = sy * y


        mask = (
            np.isfinite(x)
            & np.isfinite(y)
        )


        x = x[mask]
        y = y[mask]


        if len(x) < 2:

            raise valueerror(
                "at least two valid numeric points are required."
            )


        order = np.argsort(x)


        return (
            x[order],
            y[order]
        )


    # ========================================================
    # model parsing
    # ========================================================

    def _on_model_selected(
        self,
        event=none
    ):

        self._load_selected_preset()


    def _load_selected_preset(self):

        name = self.model_choice.get()

        preset = preset_models[
            name
        ]


        self._setting_expression = true


        self.expression_text.delete(
            "1.0",
            tk.end
        )


        self.expression_text.insert(
            "1.0",
            preset["expression"]
        )


        self._setting_expression = false


        self.apply_model(
            use_preset_defaults=true
        )


    def _on_expression_edited(
        self,
        event=none
    ):

        if self._setting_expression:
            return


        if self.model_choice.get() != "custom":

            self.model_choice.set(
                "custom"
            )


        self.model_status.config(
            text=(
                "expression changed. "
                "click apply / parse model."
            )
        )


    def apply_model(
        self,
        use_preset_defaults=false
    ):

        expression_string = (
            self.expression_text
            .get(
                "1.0",
                tk.end
            )
            .strip()
        )


        if not expression_string:

            self.model_status.config(
                text="empty expression."
            )

            return


        old_values = (
            self._collect_parameter_state(
                silent=true
            )
        )


        x_symbol = sp.symbol(
            "x"
        )


        local_dict = {

            "x": x_symbol,

            "exp": sp.exp,
            "log": sp.log,
            "sqrt": sp.sqrt,

            "sin": sp.sin,
            "cos": sp.cos,
            "tan": sp.tan,

            "sinh": sp.sinh,
            "cosh": sp.cosh,
            "tanh": sp.tanh,

            "abs": sp.abs,
            "abs": sp.abs,

            "pi": sp.pi,
        }


        try:

            expr = sp.sympify(
                expression_string,
                locals=local_dict
            )

        except exception as exc:

            self.model_status.config(
                text=f"parse error: {exc}"
            )

            return


        free_symbols = sorted(

            [
                s
                for s in expr.free_symbols
                if s != x_symbol
            ],

            key=lambda s:
                s.name
        )


        try:

            model_callable = sp.lambdify(

                (
                    x_symbol,
                    *free_symbols
                ),

                expr,

                modules=[
                    {
                        "abs": np.abs
                    },
                    "numpy"
                ]
            )

        except exception as exc:

            self.model_status.config(
                text=(
                    f"lambdify error: "
                    f"{exc}"
                )
            )

            return


        self.model_expression = expr

        self.model_callable = (
            model_callable
        )

        self.parameter_symbols = (
            free_symbols
        )

        self.parameter_names = [
            s.name
            for s in free_symbols
        ]


        defaults = {}


        if use_preset_defaults:

            defaults = (
                preset_models[
                    self.model_choice.get()
                ]
                .get(
                    "defaults",
                    {}
                )
            )


        self._build_parameter_table(
            old_values,
            defaults
        )


        if self.parameter_names:

            names = ", ".join(
                self.parameter_names
            )

            self.model_status.config(
                text=f"parameters: {names}"
            )

        else:

            self.model_status.config(
                text=(
                    "model has no "
                    "free parameters."
                )
            )


        self.schedule_fit(
            force=true
        )


    # ========================================================
    # parameter table
    # ========================================================

    def _build_parameter_table(
        self,
        old_values,
        defaults
    ):

        for widget in (
            self.parameters_box
            .winfo_children()
        ):

            widget.destroy()


        headers = [
            "parameter",
            "initial/value",
            "fixed",
            "min",
            "max"
        ]


        for j, text in enumerate(
            headers
        ):

            ttk.label(
                self.parameters_box,
                text=text,
                font=(
                    "tkdefaultfont",
                    9,
                    "bold"
                )
            ).grid(
                row=0,
                column=j,
                padx=3,
                pady=(0, 5),
                sticky="w"
            )


        self.parameter_rows = {}


        for i, name in enumerate(
            self.parameter_names,
            start=1
        ):

            if name in old_values:

                state = old_values[
                    name
                ]


            elif name in defaults:

                (
                    value,
                    lower,
                    upper,
                    fixed
                ) = defaults[
                    name
                ]


                state = {
                    "value": str(value),
                    "lower": str(lower),
                    "upper": str(upper),
                    "fixed": bool(fixed),
                }


            else:

                state = {
                    "value": "1.0",
                    "lower": "",
                    "upper": "",
                    "fixed": false,
                }


            value_var = tk.stringvar(
                value=state["value"]
            )

            fixed_var = tk.booleanvar(
                value=state["fixed"]
            )

            lower_var = tk.stringvar(
                value=state["lower"]
            )

            upper_var = tk.stringvar(
                value=state["upper"]
            )


            ttk.label(
                self.parameters_box,
                text=name
            ).grid(
                row=i,
                column=0,
                padx=3,
                pady=2,
                sticky="w"
            )


            ttk.entry(
                self.parameters_box,
                textvariable=value_var,
                width=11
            ).grid(
                row=i,
                column=1,
                padx=3,
                pady=2
            )


            ttk.checkbutton(
                self.parameters_box,
                variable=fixed_var,
                command=self.schedule_fit
            ).grid(
                row=i,
                column=2,
                padx=3,
                pady=2
            )


            ttk.entry(
                self.parameters_box,
                textvariable=lower_var,
                width=9
            ).grid(
                row=i,
                column=3,
                padx=3,
                pady=2
            )


            ttk.entry(
                self.parameters_box,
                textvariable=upper_var,
                width=9
            ).grid(
                row=i,
                column=4,
                padx=3,
                pady=2
            )


            value_var.trace_add(
                "write",
                lambda *_:
                    self.schedule_fit()
            )


            lower_var.trace_add(
                "write",
                lambda *_:
                    self.schedule_fit()
            )


            upper_var.trace_add(
                "write",
                lambda *_:
                    self.schedule_fit()
            )


            self.parameter_rows[
                name
            ] = {

                "value_var": value_var,
                "fixed_var": fixed_var,

                "lower_var": lower_var,
                "upper_var": upper_var,
            }


    def _collect_parameter_state(
        self,
        silent=false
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


    # ========================================================
    # fitting
    # ========================================================

    def schedule_fit(
        self,
        event=none,
        force=false
    ):

        if (
            not force
            and not self.auto_fit.get()
        ):
            return


        if self.fit_job is not none:

            try:

                self.root.after_cancel(
                    self.fit_job
                )

            except exception:
                pass


        self.fit_job = (
            self.root.after(
                350,
                self.fit_data
            )
        )


    @staticmethod
    def _parse_bound(
        text,
        lower=true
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

        fixed_values = {}

        free_names = []

        p0 = []

        lower_bounds = []
        upper_bounds = []


        for name in (
            self.parameter_names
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


            lower = self._parse_bound(
                row[
                    "lower_var"
                ].get(),
                lower=true
            )


            upper = self._parse_bound(
                row[
                    "upper_var"
                ].get(),
                lower=false
            )


            if lower >= upper:

                raise valueerror(
                    f"invalid bounds for "
                    f"'{name}': min must "
                    f"be smaller than max."
                )


            if fixed:

                fixed_values[
                    name
                ] = value


            else:

                if not (
                    lower
                    < value
                    < upper
                ):

                    if (
                        np.isfinite(lower)
                        and value <= lower
                    ):

                        value = (
                            lower
                            + max(
                                1e-10,
                                abs(lower)
                                * 1e-10
                            )
                        )


                    if (
                        np.isfinite(upper)
                        and value >= upper
                    ):

                        value = (
                            upper
                            - max(
                                1e-10,
                                abs(upper)
                                * 1e-10
                            )
                        )


                free_names.append(
                    name
                )

                p0.append(
                    value
                )

                lower_bounds.append(
                    lower
                )

                upper_bounds.append(
                    upper
                )


        return (
            fixed_values,
            free_names,
            p0,
            lower_bounds,
            upper_bounds
        )


    def _evaluate_model(
        self,
        x,
        parameter_map
    ):

        values = [

            parameter_map[
                name
            ]

            for name
            in self.parameter_names
        ]


        with np.errstate(
            all="ignore"
        ):

            y = self.model_callable(
                x,
                *values
            )


        y = np.asarray(
            y,
            dtype=float
        )


        if y.ndim == 0:

            y = np.full_like(
                np.asarray(
                    x,
                    dtype=float
                ),
                float(y),
                dtype=float
            )


        return y


    def fit_data(self):

        self.fit_job = none


        if (
            self.data is none
            or self.model_callable is none
        ):
            return


        try:

            x, y = (
                self._get_scaled_data()
            )


            (
                fixed_values,
                free_names,
                p0,
                lower_bounds,
                upper_bounds,
            ) = (
                self
                ._read_parameter_configuration()
            )


            if len(x) < max(
                2,
                len(free_names)
            ):

                raise valueerror(
                    f"not enough points "
                    f"({len(x)}) for "
                    f"{len(free_names)} "
                    f"free parameters."
                )


            # ================================================
            # at least one free parameter
            # ================================================

            if free_names:

                def fit_function(
                    x_values,
                    *free_values
                ):

                    params = dict(
                        fixed_values
                    )


                    params.update(
                        dict(
                            zip(
                                free_names,
                                free_values
                            )
                        )
                    )


                    return (
                        self._evaluate_model(
                            x_values,
                            params
                        )
                    )


                popt, pcov = curve_fit(

                    fit_function,

                    x,
                    y,

                    p0=np.asarray(
                        p0,
                        dtype=float
                    ),

                    bounds=(

                        np.asarray(
                            lower_bounds,
                            dtype=float
                        ),

                        np.asarray(
                            upper_bounds,
                            dtype=float
                        )
                    ),

                    maxfev=300000
                )


                params = dict(
                    fixed_values
                )


                params.update(
                    dict(
                        zip(
                            free_names,
                            popt
                        )
                    )
                )


                errors = {

                    name: 0.0

                    for name
                    in fixed_values
                }


                diag = np.diag(
                    pcov
                )


                for i, name in enumerate(
                    free_names
                ):

                    if (
                        diag[i] >= 0
                        and np.isfinite(
                            diag[i]
                        )
                    ):

                        errors[name] = (
                            np.sqrt(
                                diag[i]
                            )
                        )

                    else:

                        errors[name] = (
                            np.nan
                        )


            # ================================================
            # everything fixed
            # ================================================

            else:

                pcov = np.empty(
                    (0, 0)
                )

                params = dict(
                    fixed_values
                )

                errors = {

                    name: 0.0

                    for name
                    in fixed_values
                }


            # ================================================
            # evaluate model
            # ================================================

            y_fit = (
                self._evaluate_model(
                    x,
                    params
                )
            )


            if not np.all(
                np.isfinite(y_fit)
            ):

                raise valueerror(
                    "the fitted model "
                    "produced nan or infinity "
                    "over the data range."
                )


            # ================================================
            # statistics
            # ================================================

            residuals = (
                y - y_fit
            )


            ss_res = np.sum(
                residuals**2
            )


            ss_tot = np.sum(
                (
                    y
                    - np.mean(y)
                )**2
            )


            if ss_tot > 0:

                r2 = (
                    1.0
                    - ss_res
                    / ss_tot
                )

            else:

                r2 = np.nan


            rmse = np.sqrt(
                np.mean(
                    residuals**2
                )
            )


            self.x = x
            self.y = y

            self.fit_parameters = (
                params
            )

            self.fit_errors = errors

            self.fit_covariance = (
                pcov
            )


            self._display_results(
                params,
                errors,
                free_names,
                r2,
                rmse
            )


            self._update_plot(
                params
            )


        except valueerror as exc:

            # during automatic refit an entry may temporarily
            # contain things such as "", "-", "0.", etc.

            if not self.auto_fit.get():

                messagebox.showerror(
                    "fit error",
                    str(exc)
                )

            else:

                self.model_status.config(
                    text=(
                        "fit pending/error: "
                        f"{exc}"
                    )
                )


        except exception as exc:

            self.result_text.delete(
                "1.0",
                tk.end
            )


            self.result_text.insert(
                tk.end,
                (
                    "fit failed:\n\n"
                    f"{exc}"
                )
            )


            self.model_status.config(
                text=(
                    "fit failed: "
                    f"{exc}"
                )
            )


    # ========================================================
    # results
    # ========================================================

    def _display_results(
        self,
        params,
        errors,
        free_names,
        r2,
        rmse
    ):

        self.result_text.delete(
            "1.0",
            tk.end
        )


        sx = float(
            self.x_scale.get()
        )

        sy = float(
            self.y_scale.get()
        )


        lines = [

            "model",

            "=" * 38,

            str(
                self.model_expression
            ),

            "",

            "scaling",

            "-" * 38,

            f"x = {sx:.10g} * xcsv",

            f"y = {sy:.10g} * ycsv",

            "",

            "parameters",

            "-" * 38,
        ]


        for name in (
            self.parameter_names
        ):

            value = params[
                name
            ]


            if name in free_names:

                err = errors.get(
                    name,
                    np.nan
                )


                lines.append(
                    f"{name:>8s} = "
                    f"{value:.12g}   "
                    f"+/- {err:.5g}"
                )


            else:

                lines.append(
                    f"{name:>8s} = "
                    f"{value:.12g}   "
                    "[fixed]"
                )


        lines.extend(
            [

                "",

                "fit quality",

                "-" * 38,

                f"r^2  = {r2:.10f}",

                f"rmse = {rmse:.10g}",
            ]
        )


        self.result_text.insert(
            "1.0",
            "\n".join(
                lines
            )
        )


        self.model_status.config(
            text="fit successful."
        )


    # ========================================================
    # plot
    # ========================================================

    def _update_plot(
        self,
        params
    ):

        if (
            self.x is none
            or self.y is none
        ):
            return


        x = self.x
        y = self.y


        xmin = np.min(
            x
        )

        xmax = np.max(
            x
        )


        dx = xmax - xmin


        if dx == 0:

            dx = max(
                abs(xmin),
                1.0
            )


        x_plot = np.linspace(
            xmin - 0.03 * dx,
            xmax + 0.03 * dx,
            1200
        )


        y_plot = (
            self._evaluate_model(
                x_plot,
                params
            )
        )


        finite = np.isfinite(
            y_plot
        )


        self.ax.clear()


        self.ax.scatter(
            x,
            y,
            s=42,
            label="data",
            zorder=3
        )


        if np.any(
            finite
        ):

            self.ax.plot(
                x_plot[finite],
                y_plot[finite],
                linewidth=2.2,
                label="fit"
            )


        self.ax.set_xlabel(
            self.x_label.get()
        )

        self.ax.set_ylabel(
            self.y_label.get()
        )

        self.ax.set_title(
            self.plot_title.get()
        )


        self.ax.grid(
            alpha=0.25
        )


        self.ax.legend()


        self.figure.tight_layout()


        self.canvas.draw_idle()


    # ========================================================
    # update only labels
    # ========================================================

    def update_plot_labels(self):

        if not hasattr(
            self,
            "ax"
        ):
            return


        self.ax.set_xlabel(
            self.x_label.get()
        )

        self.ax.set_ylabel(
            self.y_label.get()
        )

        self.ax.set_title(
            self.plot_title.get()
        )


        self.figure.tight_layout()

        self.canvas.draw_idle()


# ============================================================
# run
# ============================================================

if __name__ == "__main__":

    root = tk.tk()

    app = curvefitapp(
        root
    )

    root.mainloop()
