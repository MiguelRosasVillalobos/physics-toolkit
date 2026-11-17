"""Band editing must update the chosen band and survive redraw/project reload."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import tkinter as tk
import unittest
from unittest.mock import patch
from uuid import uuid4

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgba
from matplotlib.lines import Line2D
from matplotlib.offsetbox import DrawingArea
from matplotlib.patches import Rectangle
import numpy as np
import pandas as pd

from phystools.gui.plot_app import BandDialog, PlotLabApp
from phystools.gui.plot_style_dialogs import LegendOrderDialog, PlotColorsDialog


class BandEditingTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"A Tk display is required: {exc}")
        self.root.overrideredirect(True)
        self.app = PlotLabApp(self.root)
        self.root.geometry("1380x860+40+40")
        self.errors = []
        self.root.report_callback_exception = lambda _type, value, _tb: self.errors.append(str(value))
        self.temp = TemporaryDirectory()
        self.path = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.destroy)
        x = np.linspace(1, 5, 20)
        data = pd.DataFrame({"x": x, "y": x*x})
        for index, name in enumerate(("Lower", "Upper", "Alternative", "Other panel")):
            frame = data.assign(y=data.y + 2*index)
            self.app._append_column_series("curves.csv", frame, 0, 1, name)
            self.app.records[-1].subplot_index = 1 if index == 3 else 0
        self.app.subplot_columns_var.set("2")
        self.app._refresh_tree()
        self.app._select_tree_index(0)
        self.original = {"band_id": uuid4().hex, "lower_id": self.app.records[0].series_id,
                         "upper_id": self.app.records[1].series_id,
                         "color": "#16a6a1", "alpha": .22, "label": "Original"}
        self.app.uncertainty_bands = [dict(self.original)]
        self.app._refresh_bands_tree(selected_index=0)
        self.app.schedule_redraw()
        self.pump()

    def destroy(self):
        for job in self.root.tk.call("after", "info"):
            self.root.tk.call("after", "cancel", job)
        plt.close("all")
        self.root.destroy()

    def pump(self, seconds=.4):
        end = time.monotonic()+seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(.01)
        self.assertEqual(self.errors, [])

    def during_dialog(self, callback, dialog_type=BandDialog):
        def run():
            dialog = next(child for child in self.root.winfo_children() if isinstance(child, dialog_type))
            try:
                callback(dialog)
            finally:
                if dialog.winfo_exists():
                    dialog.destroy()
        self.root.after(50, run)

    def test_panel_colors_and_legend_order_roundtrip(self):
        app = self.app
        app.notebook.select(1)
        app._set_panel_target(0)
        app.title_var.set("Panel title")
        app.legend_title_var.set("Models")
        app.legend_frame_var.set(True)
        app.grid_var.set(True)
        self.pump()
        colors = {
            "axes": "#16476a", "ticks": "#284a62", "xlabel": "#15494b",
            "ylabel": "#60244b", "title": "#2d3060", "grid": "#c0cadd",
            "legend": "#351940", "legend_background": "#f8ead7", "legend_border": "#97684a",
        }

        def set_colors(dialog):
            for field, color in colors.items():
                dialog.fields[field].set(color)
            dialog._accept()

        self.during_dialog(set_colors, PlotColorsDialog)
        app.plot_colors_button.invoke()
        self.pump()
        series_id = f"series-{app.records[2].series_id}"

        def reorder(dialog):
            dialog.tree.selection_set(series_id)
            dialog._update_buttons()
            while dialog.tree.prev(series_id):
                dialog.up_button.invoke()
            dialog._accept()

        self.during_dialog(reorder, LegendOrderDialog)
        app.legend_order_button.invoke()
        self.pump()
        app._select_tree_index(2)
        self.pump()
        app.series_name.set("Renamed curve")
        self.pump()
        project = self.path / "ordered.plotlab"
        with patch("tkinter.filedialog.asksaveasfilename", return_value=str(project)):
            app.save_project()
        app._plot_colors = {}
        app._legend_order = ()
        with patch("tkinter.filedialog.askopenfilename", return_value=str(project)):
            app.load_project()
        self.pump()

        first, second = app.axes
        legend = first.get_legend()
        self.assertEqual(
            [entry.get_text() for entry in legend.get_texts()],
            ["Renamed curve", "Original", "Lower", "Upper"],
        )
        key = legend.findobj(DrawingArea)[1]
        fill, center = key.get_children()
        self.assertIsInstance(fill, Rectangle)
        self.assertIsInstance(center, Line2D)
        self.assertEqual(fill.get_facecolor(), to_rgba(self.original["color"], self.original["alpha"]))
        self.assertEqual(center.get_linestyle(), first.lines[0].get_linestyle())
        self.assertEqual(center.get_color(), first.lines[0].get_color())
        np.testing.assert_allclose(center.get_ydata(), fill.get_y() + fill.get_height() / 2)
        self.assertEqual([line.get_label() for line in first.lines[1:4]], ["Lower", "Upper", "Renamed curve"])
        self.assertEqual(app._plot_colors, colors)
        self.assertEqual(first.spines["left"].get_edgecolor(), to_rgba(colors["axes"]))
        self.assertEqual(first.xaxis.get_major_ticks()[0].tick1line.get_color(), colors["axes"])
        self.assertEqual(first.xaxis.get_ticklabels()[0].get_color(), colors["ticks"])
        self.assertEqual(first.xaxis.label.get_color(), colors["xlabel"])
        self.assertEqual(first.yaxis.label.get_color(), colors["ylabel"])
        self.assertEqual(first.title.get_color(), colors["title"])
        self.assertEqual(first.get_xgridlines()[0].get_color(), colors["grid"])
        self.assertEqual(legend.get_title().get_color(), colors["legend"])
        self.assertEqual(legend.get_texts()[0].get_color(), colors["legend"])
        self.assertEqual(legend.get_frame().get_facecolor(), to_rgba(colors["legend_background"]))
        np.testing.assert_allclose(legend.get_frame().get_edgecolor()[:3], to_rgba(colors["legend_border"])[:3])
        self.assertNotEqual(second.xaxis.label.get_color(), colors["xlabel"])
        target = self.path / "ordered.svg"
        with patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)):
            app.export_current_figure()
        svg = target.read_text()
        self.assertIn(colors["axes"], svg)
        self.assertIn(colors["legend"], svg)
        self.assertIn(colors["legend_background"], svg)
        self.assertLess(svg.index("<!-- Renamed curve -->"), svg.index("<!-- Original -->"))
        self.assertNotIn("<!-- Original mean -->", svg)

    def test_edit_replaces_selected_band_redraws_and_persists(self):
        untouched = dict(self.original, band_id=uuid4().hex, label="Other band", alpha=.1)
        self.app.uncertainty_bands.append(untouched)
        self.app._refresh_bands_tree(selected_index=0)
        def edit(dialog):
            self.assertEqual(dialog.title(), "Edit uncertainty band")
            self.assertEqual(dialog.color.get(), self.original["color"])
            self.assertEqual(float(dialog.alpha.get()), self.original["alpha"])
            self.assertEqual(dialog.label.get(), "Original")
            self.assertEqual(dialog.records_by_label[dialog.upper.get()].series_id, self.original["upper_id"])
            dialog.upper.set(next(label for label, record in dialog.records_by_label.items() if record is self.app.records[2]))
            dialog.color.set("#cc5577")
            dialog.alpha.set("0.48")
            dialog.label.set("Revised band")
            dialog._accept()
        self.during_dialog(edit)
        self.app.edit_band_button.invoke()
        self.pump()
        expected = dict(self.original, upper_id=self.app.records[2].series_id,
                        color="#cc5577", alpha=.48, label="Revised band")
        self.assertEqual(self.app.uncertainty_bands, [expected, untouched])
        self.assertEqual(self.app.bands_tree.selection(), ("0",))
        self.assertTrue(self.app.edit_band_button.instate(["!disabled"]))
        self.assertIn("Revised band", self.app.bands_tree.item("0", "text"))
        artist = next(collection for collection in self.app.axes[0].collections if collection.get_label() == "Revised band")
        self.assertEqual(artist.get_alpha(), .48)
        np.testing.assert_allclose(artist.get_facecolor()[0], to_rgba("#cc5577", .48))
        # A regular redraw must preserve the edited band's selection.
        self.app.grid_var.set(True)
        self.app.schedule_redraw()
        self.pump()
        self.assertEqual(self.app.bands_tree.selection(), ("0",))
        project = self.path / "edited.plotlab"
        with patch("tkinter.filedialog.asksaveasfilename", return_value=str(project)):
            self.app.save_project()
        self.app.uncertainty_bands.clear()
        with patch("tkinter.filedialog.askopenfilename", return_value=str(project)):
            self.app.load_project()
        self.pump()
        self.assertEqual(self.app.uncertainty_bands, [expected, untouched])
        self.app._refresh_bands_tree(selected_index=0)
        self.during_dialog(lambda dialog: self.assertEqual(dialog.label.get(), "Revised band"))
        self.app.edit_uncertainty_band()
        self.assertEqual(self.errors, [])

    def test_cancel_and_invalid_edits_leave_original_untouched(self):
        snapshot = deepcopy(self.app.uncertainty_bands)
        def edit(dialog):
            dialog.label.set("Discard this")
            with patch("tkinter.messagebox.showerror") as error:
                dialog.upper.set(dialog.lower.get())
                dialog._accept()
                error.assert_called_once()
                self.assertIsNone(dialog.result)
            dialog.upper.set(next(label for label, record in dialog.records_by_label.items() if record is self.app.records[3]))
            with patch("tkinter.messagebox.showerror") as error:
                dialog._accept()
                error.assert_called_once()
                self.assertIsNone(dialog.result)
            dialog.upper.set(next(label for label, record in dialog.records_by_label.items() if record is self.app.records[1]))
            for color, alpha in (("not-a-color", ".3"), ("#112233", "nan"), ("#112233", "1.5")):
                dialog.color.set(color)
                dialog.alpha.set(alpha)
                with patch("tkinter.messagebox.showerror") as error:
                    dialog._accept()
                    error.assert_called_once()
                    self.assertIsNone(dialog.result)
        self.during_dialog(edit)
        self.app.edit_uncertainty_band()
        self.assertEqual(self.app.uncertainty_bands, snapshot)
        self.assertEqual(self.app.bands_tree.selection(), ("0",))
        self.assertEqual(self.errors, [])

    def test_add_still_works_and_keyboard_delete_only_removes_band(self):
        self.during_dialog(lambda dialog: dialog._accept())
        self.app.add_uncertainty_band()
        self.pump()
        self.assertEqual(len(self.app.uncertainty_bands), 2)
        self.assertEqual(self.app.bands_tree.selection(), ("1",))
        self.app.notebook.select(2)
        self.pump()
        self.app.bands_tree.focus_force()
        self.app.bands_tree.event_generate("<KeyPress-Delete>")
        self.pump()
        self.assertEqual(len(self.app.uncertainty_bands), 1)
        self.assertEqual(len(self.app.records), 4)
        self.app.bands_tree.selection_remove(self.app.bands_tree.selection())
        self.pump()
        self.assertTrue(self.app.edit_band_button.instate(["disabled"]))
        self.assertTrue(self.app.remove_band_button.instate(["disabled"]))

    def test_initial_curves_follow_ids_after_reordering(self):
        records = list(reversed(self.app.records))
        records[0].series.name = "Same name"
        records[1].series.name = "Same name"
        dialog = BandDialog(self.root, records, initial=self.original)
        try:
            self.assertEqual(dialog.records_by_label[dialog.lower.get()].series_id, self.original["lower_id"])
            self.assertEqual(dialog.records_by_label[dialog.upper.get()].series_id, self.original["upper_id"])
            dialog.color.set("tab:blue")
            with patch("phystools.gui.plot_app.colorchooser.askcolor", return_value=(None, None)) as chooser:
                dialog._choose_color()
            self.assertEqual(chooser.call_args.kwargs["color"], "#1f77b4")
            self.assertEqual(dialog.color.get(), "tab:blue")
        finally:
            dialog.destroy()
