"""Regression checks for interactions exercised during the workspace redesign.

Run with a graphical display: python -m unittest discover -s tests -v
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import tkinter as tk
import unittest
from unittest.mock import patch

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backend_bases import MouseEvent
import numpy as np
import pandas as pd

from phystools.gui.digit_app import DigitLab
from phystools.gui.plot_app import PlotLabApp


class GuiWorkflowTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"A graphical Tk display is required: {exc}")
        def destroy():
            for job in self.root.tk.call("after", "info"):
                self.root.tk.call("after", "cancel", job)
            self.root.destroy()
        self.addCleanup(destroy)
        self.addCleanup(plt.close, "all")
        self.callback_errors = []
        self.root.report_callback_exception = lambda _type, value, _tb: self.callback_errors.append(value)
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)

    def pump(self, duration=0.4):
        end = time.monotonic() + duration
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)
        self.assertEqual(self.callback_errors, [])

    def test_legend_drag_survives_redraw_and_resize(self):
        app = PlotLabApp(self.root)
        self.pump()
        x = np.linspace(0, 3, 30)
        app._append_column_series("fixture.csv", pd.DataFrame({"x": x, "y": x**2}), 0, 1, "Curve")
        app._refresh_tree()
        app._select_tree_index(0)
        app.schedule_redraw()
        self.pump()
        app.canvas.draw()
        bbox = app.ax.get_legend().get_window_extent()
        x, y = bbox.x0 + bbox.width / 2, bbox.y0 + bbox.height / 2
        for name, dx, dy in (("button_press_event", 0, 0), ("motion_notify_event", 35, 15), ("button_release_event", 35, 15)):
            event = MouseEvent(name, app.canvas, x + dx, y + dy, button=1)
            app.canvas.callbacks.process(name, event)
        self.pump()
        anchor = np.array([float(app.legend_anchor_x_var.get()), float(app.legend_anchor_y_var.get())])
        self.assertTrue(np.isfinite(anchor).all())
        self.assertTrue((np.abs(anchor) < 3).all())
        self.assertEqual(app.legend_location_var.get(), "lower left")
        app.grid_var.set(True)
        self.root.geometry("1024x680")
        self.pump()
        self.assertIsNone(app._last_plot_error)
        self.assertTrue(app.ax.get_legend().get_visible())

    def test_digitlab_reopens_project_with_existing_artists(self):
        app = DigitLab(self.root)
        self.pump()
        app.image = np.ones((120, 180, 3))
        app.image_path = self.path / "fixture.png"
        app._show_image()
        app.anchors = [(10., 100.), (160., 100.), (10., 100.), (10., 10.)]
        app.points.extend([(40., 80.), (80., 50.)])
        app._redraw_data_points()
        app._update_anchor_table()
        self.pump()
        project = self.path / "fixture.digitlab"
        with patch("phystools.gui.digit_app.filedialog.asksaveasfilename", return_value=str(project)):
            app.save_project()
        expected_points = list(app.points)
        expected_anchors = list(app.anchors)
        # The second reopen previously attempted to remove artists cleared by ax.clear().
        for _ in range(2):
            with patch("phystools.gui.digit_app.filedialog.askopenfilename", return_value=str(project)), \
                 patch("phystools.gui.digit_app.messagebox.showerror") as error:
                app.load_project()
            error.assert_not_called()
            self.pump()
            self.assertEqual(app.points, expected_points)
            self.assertEqual(app.anchors, expected_anchors)
            self.assertTrue(all(artist in app.ax.lines for artist in app.point_artists))
            self.assertEqual(len(app.anchor_markers), 8)


if __name__ == "__main__":
    unittest.main()
