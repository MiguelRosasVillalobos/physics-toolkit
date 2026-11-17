"""Dialogs for PlotLab figure colors and legend order."""
import tkinter as tk
from tkinter import colorchooser, messagebox, ttk

from matplotlib.colors import is_color_like, to_hex

from phystools.plotting.engine import PLOT_COLOR_LABELS, PlotConfig


class PlotColorsDialog(tk.Toplevel):
    def __init__(self, parent, colors, *, inherit=False):
        super().__init__(parent)
        self.title("Plot colors")
        self.transient(parent)
        self.resizable(False, False)
        self.result = None
        self.fields = {key: tk.StringVar(self, colors.get(key, "")) for key in PLOT_COLOR_LABELS}

        body = ttk.Frame(self, padding=18)
        body.pack(fill="both", expand=True)
        hint = "Blank fields inherit the figure colors." if inherit else "Blank fields use the preset colors."
        ttk.Label(body, text=hint, style="Muted.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 8),
        )
        for row, (key, label) in enumerate(PLOT_COLOR_LABELS.items(), start=1):
            ttk.Label(body, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=3)
            ttk.Entry(body, textvariable=self.fields[key], width=17).grid(row=row, column=1, sticky="ew")
            ttk.Button(body, text="Pick…", command=lambda k=key: self._pick(k)).grid(
                row=row, column=2, padx=(6, 0),
            )
        buttons = ttk.Frame(body)
        buttons.grid(row=len(self.fields) + 1, column=0, columnspan=3, sticky="ew", pady=(12, 0))
        ttk.Button(buttons, text="Reset colors", command=self._reset).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="Apply", style="Primary.TButton", command=self._accept).pack(side="right")
        self.bind("<Escape>", lambda _event: self.destroy())
        self.bind("<Return>", lambda _event: self._accept())
        self.grab_set()

    def _pick(self, key):
        value = self.fields[key].get().strip()
        initial = to_hex(value) if is_color_like(value) else None
        _, color = colorchooser.askcolor(color=initial, title=PLOT_COLOR_LABELS[key], parent=self)
        if color:
            self.fields[key].set(color)

    def _reset(self):
        for field in self.fields.values():
            field.set("")

    def _accept(self):
        colors = {key: value for key, field in self.fields.items() if (value := field.get().strip())}
        try:
            PlotConfig(colors=colors)
        except ValueError as exc:
            messagebox.showerror("Invalid color", str(exc), parent=self)
            return
        self.result = colors
        self.destroy()


class LegendOrderDialog(tk.Toplevel):
    def __init__(self, parent, entries, current_order):
        super().__init__(parent)
        self.title("Legend order")
        self.transient(parent)
        self.minsize(430, 300)
        self.result = None
        self.drawing_order = tuple(entries)

        body = ttk.Frame(self, padding=18)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(body, columns=("source",), selectmode="browse", height=8)
        self.tree.heading("#0", text="Legend entry")
        self.tree.heading("source", text="Source")
        self.tree.column("#0", width=235)
        self.tree.column("source", width=165, stretch=False)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)
        order = dict.fromkeys((*current_order, *entries))
        for entry_id in order:
            if entry_id in entries:
                name, source = entries[entry_id]
                self.tree.insert("", "end", iid=entry_id, text=name, values=(source,))

        actions = ttk.Frame(body)
        actions.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.up_button = ttk.Button(actions, text="Move up", command=lambda: self._move(-1))
        self.down_button = ttk.Button(actions, text="Move down", command=lambda: self._move(1))
        self.up_button.pack(side="left")
        self.down_button.pack(side="left", padx=(6, 0))
        ttk.Button(actions, text="Use drawing order", command=self._reset).pack(side="right")
        buttons = ttk.Frame(body)
        buttons.grid(row=2, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="Apply", style="Primary.TButton", command=self._accept).pack(side="right")
        self.tree.bind("<<TreeviewSelect>>", self._update_buttons)
        self.bind("<Escape>", lambda _event: self.destroy())
        self.bind("<Return>", lambda _event: self._accept())
        if first := self.tree.get_children():
            self.tree.selection_set(first[0])
            self.tree.focus(first[0])
        self._update_buttons()
        self.grab_set()
        self.tree.focus_set()

    def _update_buttons(self, _event=None):
        selected = self.tree.selection()
        self.up_button.state(["!disabled"] if selected and self.tree.prev(selected[0]) else ["disabled"])
        self.down_button.state(["!disabled"] if selected and self.tree.next(selected[0]) else ["disabled"])

    def _move(self, direction):
        selected = self.tree.selection()
        if selected:
            item = selected[0]
            position = self.tree.index(item) + direction
            if 0 <= position < len(self.tree.get_children()):
                self.tree.move(item, "", position)
                self.tree.see(item)
        self._update_buttons()

    def _reset(self):
        self.tree.set_children("", *self.drawing_order)
        self._update_buttons()

    def _accept(self):
        order = self.tree.get_children()
        self.result = () if order == self.drawing_order else order
        self.destroy()
