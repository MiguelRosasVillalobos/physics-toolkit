"""Round trips and numerical interaction tests for the scientific workflow additions."""
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import tkinter as tk
from threading import Event
import unittest
from unittest.mock import patch

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.backend_bases import MouseEvent
import numpy as np
import pandas as pd
from PIL import Image

from phystools.fit import fit_model, ParameterConfig, parse_model
from phystools.fit.session import decode_result, encode_result, read_session, write_session
from phystools.gui.fit_app import CurveFitApp
from phystools.gui.plot_app import ColumnSelectionDialog, PdfExportDialog, PlotLabApp
from phystools.gui.plot_annotations import TextAnnotationDialog
from phystools.gui.digit_app import DigitLab
from phystools.gui.pdf_import import pdf_page_count, render_pdf_page
from phystools.plotting import PlotConfig, PlotSeries, draw_plot
from phystools.plotting.engine import export_figure, parse_pdf_background_color
from phystools.plotting.panels import panel_config, validate_shared_axes


class CoreFeatureTests(unittest.TestCase):
    def test_pdf_background_color_and_legend_fill(self):
        color = parse_pdf_background_color("HTML", "#DCEBFA")
        self.assertEqual(parse_pdf_background_color("RGB", "220, 235, 250"), color)
        np.testing.assert_allclose(parse_pdf_background_color("CMYK", "12 6 0 2"), (.8624, .9212, .98))
        for color_format, value in (("HTML", "#mistake"), ("RGB", "256, 0, 50"), ("CMYK", "0 75 50 nan")):
            with self.subTest(color_format=color_format), self.assertRaises(ValueError):
                parse_pdf_background_color(color_format, value)

        fig = plt.Figure()
        ax, custom_ax = fig.subplots(ncols=2)
        ax.plot([0, 1], [0, 1], label="Curve")
        frame = ax.legend(facecolor="yellow", framealpha=.35).get_frame()
        original_fill = frame.get_facecolor()
        custom_fill = "#112233"
        draw_plot(
            custom_ax, [PlotSeries(name="Custom", x=np.array([0, 1]), y=np.array([0, 1]))],
            PlotConfig(colors={"legend_background": custom_fill}),
        )
        custom_frame = custom_ax.get_legend().get_frame()
        custom_rgba = (17 / 255, 34 / 255, 51 / 255, 1)
        for background, expected in ((color, (*color, 1)), ("transparent", (1, 1, 1, 1))):
            def check_fill(*args, **kwargs):
                self.assertEqual(frame.get_facecolor(), expected)
                self.assertEqual(custom_frame.get_facecolor(), custom_rgba)
                self.assertTrue(kwargs["transparent"])
                self.assertEqual(kwargs["facecolor"], "none" if background == "transparent" else color)
            with (
                self.subTest(background=background),
                TemporaryDirectory() as directory,
                patch.object(fig, "savefig", side_effect=check_fill),
            ):
                export_figure(fig, Path(directory) / "figure.pdf", pdf_background=background)
            self.assertEqual(frame.get_facecolor(), original_fill)
            self.assertEqual(frame.get_alpha(), .35)
        with self.assertRaisesRegex(ValueError, "opaque"):
            PlotConfig(colors={"legend_background": "none"})

    def test_result_roundtrip_including_nonfinite_uncertainty(self):
        x = np.linspace(0, 2, 20)
        result = fit_model(x, 1+2*x, parse_model("a+b*x"), {"a": ParameterConfig(), "b": ParameterConfig()})
        result.covariance[0, 0] = np.inf
        result.errors["a"] = np.inf
        payload = json.loads(json.dumps(encode_result(result, x, 1+2*x), allow_nan=False))
        restored, rx, ry = decode_result(payload)
        np.testing.assert_array_equal(rx, x)
        np.testing.assert_array_equal(ry, 1+2*x)
        self.assertEqual(restored.parameters, result.parameters)
        self.assertEqual(restored.covariance[0, 0], np.inf)
        self.assertEqual(restored.errors["a"], np.inf)
        bad = dict(payload, y_fit=[0])
        with self.assertRaises(ValueError):
            decode_result(bad)

    def test_shared_panel_validation_and_large_fonts(self):
        default = PlotConfig()
        custom = asdict(PlotConfig(title="Other", xlim=(1, 3)))
        resolved = panel_config(1, default, {1: custom})
        self.assertEqual(resolved.title, "Other")
        self.assertEqual(panel_config(0, default, {1: custom}), default)
        with self.assertRaisesRegex(ValueError, "Shared X"):
            validate_shared_axes([default, resolved], share_x=True)
        fig = plt.Figure(figsize=(8.5,6.5))
        ax = fig.add_subplot()
        draw_plot(ax, [PlotSeries(name="Curve", x=np.array([1., 2.]), y=np.array([1., 3.]))])
        self.assertEqual(ax.xaxis.label.get_fontsize(), 30)
        self.assertEqual(ax.yaxis.label.get_fontsize(), 30)
        self.assertTrue(all(t.get_fontsize() == 25 for t in ax.get_xticklabels()))
        self.assertEqual(ax.get_legend().get_texts()[0].get_fontsize(), 25)

    def test_pdf_page_selection_resolution_and_errors(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)/"two-pages.pdf"
            with PdfPages(path) as pdf:
                for n in (1, 2):
                    fig = plt.Figure(figsize=(3,2))
                    ax = fig.add_subplot()
                    ax.text(.5,.5,f"Page {n}",ha="center")
                    if n == 2:
                        ax.set_facecolor("#d0e0ff")
                    pdf.savefig(fig)
            self.assertEqual(pdf_page_count(path), 2)
            first = render_pdf_page(path,1,72)
            second = render_pdf_page(path,2,144)
            self.assertEqual(second.shape[0], 2*first.shape[0])
            self.assertEqual(second.shape[1], 2*first.shape[1])
            with self.assertRaises(ValueError):
                render_pdf_page(path,3,72)
            with self.assertRaises(ValueError):
                render_pdf_page(path,1,20)


class GraphicalFeatureTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.root.overrideredirect(True)
        def destroy():
            for job in self.root.tk.call("after", "info"):
                self.root.tk.call("after", "cancel", job)
            self.root.destroy()
        self.addCleanup(destroy)
        self.addCleanup(plt.close, "all")
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.errors = []
        self.root.report_callback_exception = lambda _t,v,_tb: self.errors.append(str(v))
        self.dialog_errors = []
        patcher = patch("tkinter.messagebox.showerror", side_effect=lambda *a,**kw:self.dialog_errors.append(a))
        patcher.start()
        self.addCleanup(patcher.stop)

    def pump(self, seconds=.4):
        end = time.monotonic()+seconds
        while time.monotonic()<end:
            self.root.update()
            time.sleep(.01)
        self.assertEqual(self.errors, [])

    def wait_for(self, predicate, seconds=10):
        end=time.monotonic()+seconds
        while not predicate() and time.monotonic()<end:
            self.pump(.05)
        self.assertTrue(predicate())

    def fit_app(self):
        app = CurveFitApp(self.root)
        self.root.geometry("1380x860+40+40")
        self.pump()
        app.auto_fit.set(False)
        app.expression_text.delete("1.0","end")
        app.expression_text.insert("1.0","a+b*x")
        app.apply_model()
        x=np.linspace(0,10,51)
        path=self.path/"source.csv"
        pd.DataFrame({"field":x,"energy":1+2*x}).to_csv(path,index=False)
        app.load_file(path)
        self.wait_for(lambda:app.fit_result is not None)
        return app

    def test_fitlab_session_restores_embedded_data_range_and_results(self):
        app=self.fit_app()
        app._set_fit_range(2,6)
        app.fit_data()
        self.wait_for(lambda:app.fit_result is not None)
        app.parameter_rows["a"]["fixed_var"].set(True)
        app.parameter_rows["a"]["value_var"].set("1")
        app.parameter_rows["b"]["lower_var"].set("0")
        app.parameter_rows["b"]["upper_var"].set("5")
        saved=app._session_payload()
        path=self.path/"complete.fitlab"
        app.save_session(path)
        self.assertTrue(path.exists())
        original=app.data.copy()
        Path(app.filename).unlink()
        app.fit_result=None
        app.data=None
        app.load_session(path)
        self.assertEqual(app._collect_parameter_state(),saved["controls"]["parameters"])
        pd.testing.assert_frame_equal(app.data,original)
        self.assertEqual(app._fit_bounds(),(2.,6.))
        self.assertIsNotNone(app.fit_result)
        self.assertTrue(app.parameter_rows["a"]["fixed_var"].get())
        self.assertFalse(app.auto_fit.get())
        np.testing.assert_allclose(app.fit_result.parameters["b"],2,rtol=1e-8)
        self.assertIsNone(app.fit_job)
        self.assertEqual(self.dialog_errors,[])
        # Invalid files are rejected before replacing the open data/model.
        bad=self.path/"bad.fitlab"
        bad.write_text('{"format":"bad","version":1}')
        app.load_session(bad)
        pd.testing.assert_frame_equal(app.data,original)
        self.assertTrue(self.dialog_errors)
        # A model-only session also clears a previously loaded preview.
        empty=json.loads(path.read_text())
        empty["data"]=None
        empty["filename"]=None
        empty["result"]=None
        model_only=self.path/"model-only.fitlab"
        write_session(model_only,empty)
        app.load_session(model_only)
        self.assertIsNone(app.data)
        self.assertIsNone(app.fit_result)
        self.assertEqual(app.plot_info.cget("text"),"No data loaded")
        self.assertTrue(app.run_fit_button.instate(["disabled"]))

    def test_restoring_session_ignores_a_late_fit_result(self):
        app=self.fit_app()
        path=self.path/"stable.fitlab"
        app.save_session(path)
        app.data.isetitem(1,100+3*pd.to_numeric(app.data.iloc[:,0]))
        started, release=Event(), Event()
        self.addCleanup(release.set)
        def late_fit(*args,**kwargs):
            started.set()
            release.wait(2)
            # Simulate an optimizer that completes just after cancellation.
            kwargs["cancel_event"]=None
            return fit_model(*args,**kwargs)
        with patch("phystools.gui.fit_app.fit_model",side_effect=late_fit):
            app.fit_data()
            self.assertTrue(started.wait(1))
            worker=app._fit_thread
            app.load_session(path)
            release.set()
            worker.join(2)
            self.pump()
        self.assertAlmostEqual(app.fit_result.parameters["b"],2)
        self.assertIn("Session restored",app.fit_status.cget("text"))
        self.assertEqual(self.dialog_errors,[])

    def test_fit_range_drag_keeps_excluded_data_and_restores_all(self):
        app=self.fit_app()
        self.pump()
        app.canvas.draw()
        app.select_fit_range()
        y=sum(app.ax.get_ylim())/2
        start=app.ax.transData.transform((2,y))
        end=app.ax.transData.transform((6,y))
        for name,xy in (("button_press_event",start),("motion_notify_event",end),("button_release_event",end)):
            event=MouseEvent(name,app.canvas,*xy,button=1)
            app.canvas.callbacks.process(name,event)
        self.pump()
        lower,upper=app._fit_bounds()
        self.assertAlmostEqual(lower,2,places=2)
        self.assertAlmostEqual(upper,6,places=2)
        self.assertEqual(len(app.data),51)
        selected=app._get_fit_data()[0]
        self.assertTrue(np.all((selected>=lower)&(selected<=upper)))
        self.assertTrue(any(collection.get_label()=="Excluded" for collection in app.ax.collections))
        self.assertIsNone(app.fit_result)
        app.clear_fit_range()
        self.assertEqual(len(app._get_fit_data()[0]),51)
        self.assertEqual(self.dialog_errors,[])

    def plot_app(self):
        app=PlotLabApp(self.root)
        self.root.geometry("1450x900+40+40")
        self.pump()
        x=np.linspace(1,10,20)
        data=pd.DataFrame({"x":x,"linear":x,"square":x*x})
        for i in (1,2):
            app._append_column_series("data.csv",data,0,i,f"Curve {i}")
            app.records[-1].subplot_index=i-1
        app.subplot_columns_var.set("2")
        app._refresh_tree()
        app._select_tree_index(0)
        app.schedule_redraw()
        self.pump()
        return app

    def test_plotlab_paper_preset_and_single_column_export(self):
        app = PlotLabApp(self.root)
        self.root.geometry("1450x900+40+40")
        x = np.linspace(0, 1, 20)
        data = pd.DataFrame({"x": x, "a": x, "b": x**2, "c": x**3})
        for index in (1, 2, 3):
            app._append_column_series("data.csv", data, 0, index, f"Curve {index}")
        app.records[-1].series.linewidth = 2.0
        app.records[-1].series.linestyle = ":"
        app._refresh_tree()
        app.notebook.select(app.notebook.tabs()[1])
        self.pump()

        original_size = app._get_figure_config().figsize
        app.style_combo.set("paper")
        app.style_combo.event_generate("<<ComboboxSelected>>")
        self.pump()
        self.assertEqual(app._get_figure_config().figsize, original_size)
        self.assertFalse(app.minor_ticks_var.get())
        self.assertFalse(app.ax.get_legend().get_frame_on())
        self.assertEqual(app.ax.xaxis.label.get_fontsize(), 9)
        lines = app.ax.get_lines()[:3]
        self.assertEqual([line.get_linewidth() for line in lines], [1.0, 1.0, 2.0])
        self.assertEqual([line.get_linestyle() for line in lines], ["-", "--", ":"])

        app.preset_size_button.invoke()
        self.assertEqual(app._get_figure_config().figsize, (3.35, 2.55))
        path = self.path / "paper.png"
        with patch("tkinter.filedialog.asksaveasfilename", return_value=str(path)):
            app.export_current_figure()
        with Image.open(path) as exported:
            self.assertEqual(exported.size, (1005, 765))
        self.assertEqual(self.dialog_errors, [])

    def test_pdf_export_dialog_passes_background_or_cancels(self):
        app = self.plot_app()
        path = self.path / "slides.PDF"

        def choose_options(parent):
            dialog = PdfExportDialog(parent)
            if selected == "custom":
                dialog.background_format.set("RGB")
                dialog.background_value.set("220, 235, 250")
            dialog.background.set(selected)
            dialog.after_idle(dialog._accept if expected is not None else dialog.destroy)
            return dialog

        custom = (220 / 255, 235 / 255, 250 / 255)
        with patch("tkinter.filedialog.asksaveasfilename", return_value=str(path)):
            for selected, expected in (("transparent", None), ("transparent", "transparent"), ("custom", custom)):
                with (
                    patch("phystools.gui.plot_app.PdfExportDialog", side_effect=choose_options),
                    patch("phystools.gui.plot_app.export_figure") as export,
                ):
                    app.export_current_figure()
                    if expected is None:
                        export.assert_not_called()
                    else:
                        self.assertEqual(export.call_args.kwargs["pdf_color"], "rgb")
                        self.assertEqual(export.call_args.kwargs["pdf_background"], expected)

    def test_independent_panels_roundtrip_and_export(self):
        app=self.plot_app()
        app._set_panel_target(0)
        app.title_var.set("Linear")
        app.xlabel_var.set("Field A")
        app.xmin_var.set("1")
        app.xmax_var.set("5")
        self.pump()
        app._set_panel_target(1)
        app.title_var.set("Squared")
        app.xlabel_var.set("Field B")
        app.y_axis_scale_var.set("log")
        app.legend_var.set("none")
        app.schedule_redraw()
        self.pump()
        self.assertIsNone(app._last_plot_error)
        self.assertEqual([ax.get_title() for ax in app.axes],["Linear","Squared"])
        self.assertEqual(app.axes[1].get_yscale(),"log")
        self.assertEqual(app.axes[0].get_xlim(),(1.,5.))
        self.assertIsNone(app.axes[1].get_legend())
        self.assertEqual(app.axes[0].xaxis.label.get_fontsize(),30)
        payload=app._project_payload()
        path=self.path/"panels.plotlab"
        with patch("tkinter.filedialog.asksaveasfilename",return_value=str(path)):
            app.save_project()
        payload=json.loads(path.read_text())
        with patch("tkinter.filedialog.askopenfilename",return_value=str(path)):
            app.load_project()
        self.pump()
        self.assertEqual(json.dumps(app._project_payload(),sort_keys=True),json.dumps(payload,sort_keys=True))
        before=app.figure.bbox.size.copy()
        app.figure_width_var.set("14")
        app.figure_height_var.set("7")
        for suffix in ("png","svg","pdf"):
            target=self.path/("figure."+suffix)
            options = {"pdf_color": "rgb", "pdf_background": "white"} if suffix == "pdf" else {}
            with (
                patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)),
                patch.object(app, "_pdf_export_options", return_value=options),
            ):
                app.export_current_figure()
            self.assertGreater(target.stat().st_size,1000)
            np.testing.assert_allclose(app.figure.bbox.size,before,atol=1)
        self.root.geometry("1024x680+40+40")
        self.pump(.7)
        app.canvas.draw()
        renderer=app.canvas.get_renderer()
        for ax in app.axes:
            for text in (ax.xaxis.label, ax.yaxis.label, ax.title):
                box=text.get_window_extent(renderer)
                self.assertGreaterEqual(box.x0,-2)
                self.assertLessEqual(box.x1,app.figure.bbox.width+2)
                self.assertGreaterEqual(box.y0,-2)
                self.assertLessEqual(box.y1,app.figure.bbox.height+2)
        app._set_panel_target(0)
        app.reset_panel_settings()
        self.pump()
        self.assertNotIn(0,app._panel_configs)
        self.assertEqual(app.axes[0].get_title(),"")
        self.assertEqual(self.dialog_errors,[])

    def test_pending_series_edit_survives_preview_resize(self):
        app=self.plot_app()
        app.series_name.set("Renamed curve")
        # A window resize schedules a global redraw while the series edit is pending.
        self.root.geometry("1024x680+40+40")
        self.pump(.8)
        self.assertEqual(app.records[0].series.name,"Renamed curve")
        self.assertEqual(app.axes[0].xaxis.label.get_fontsize(),30)
        self.assertTrue(all(text.get_fontsize()==25 for text in app.axes[0].get_xticklabels()))
        self.assertIsNone(app._last_plot_error)

    def test_point_tooltips_fit_canvas_at_all_corners(self):
        app = PlotLabApp(self.root)
        self.root.geometry("1024x680+40+40")
        data = pd.DataFrame({"x": [0., 1.], "up": [0., 1.], "down": [1., 0.]})
        for column in (1, 2):
            app._append_column_series("corners.csv", data, 0, column, f"Very long series name {'sample ' * 20}{column}")
        app.legend_var.set("none")
        app._refresh_tree()
        app._select_tree_index(0)
        app.schedule_redraw()
        self.pump(.8)
        self.assertIsNone(app._last_plot_error)
        for point in ((0., 0.), (1., 1.), (1., 0.), (0., 1.)):
            pixel = app.ax.transData.transform(point)
            event = MouseEvent("motion_notify_event", app.canvas, *pixel)
            app._inspect_plot_event(event)
            app.canvas.draw()
            label = app._hover_artists[app.ax][1]
            self.assertTrue(label.get_visible())
            box = label.get_bbox_patch().get_window_extent(app.canvas.get_renderer())
            self.assertGreaterEqual(box.x0, 5)
            self.assertGreaterEqual(box.y0, 5)
            self.assertLessEqual(box.x1, app.figure.bbox.width - 5)
            self.assertLessEqual(box.y1, app.figure.bbox.height - 5)

    def test_csv_dialog_stays_within_parent_with_many_columns(self):
        self.root.geometry("1024x680+40+40")
        self.pump()
        data = pd.DataFrame(np.arange(150).reshape(3, 50))
        data.columns = [f"Column {column} " + "Long scientific variable name " * 8 for column in range(50)]
        dialog = ColumnSelectionDialog(self.root, data, allow_header=False)
        self.pump()
        self.assertLessEqual(dialog.winfo_width(), self.root.winfo_width() * .9)
        self.assertLessEqual(dialog.winfo_height(), self.root.winfo_height() * .9)
        self.assertGreaterEqual(dialog.winfo_rootx(), self.root.winfo_rootx())
        self.assertGreaterEqual(dialog.winfo_rooty(), self.root.winfo_rooty())
        self.assertLessEqual(dialog.winfo_rootx() + dialog.winfo_width(), self.root.winfo_rootx() + self.root.winfo_width())
        self.assertLessEqual(dialog.winfo_rooty() + dialog.winfo_height(), self.root.winfo_rooty() + self.root.winfo_height())
        self.assertLess(dialog.preview_tree.xview()[1], 1)
        self.assertLess(dialog.column_canvas.yview()[1], 1)
        footer = dialog.grid_slaves(row=4, column=0)[0]
        self.assertLessEqual(footer.winfo_rooty() + footer.winfo_height(), dialog.winfo_rooty() + dialog.winfo_height())
        for variable in dialog.y_indices:
            variable.set(False)
        dialog.y_indices[-1].set(True)
        dialog._accept()
        self.assertEqual(dialog.result[1:3], (0, [49]))
        pd.testing.assert_frame_equal(dialog.result[0], data)

    def test_text_annotation_edit_styles_persist_and_export(self):
        app = self.plot_app()
        original = {"type": "text", "xy": [2., 4.], "text": "Legacy note", "panel": 1}
        app.annotations = [original]
        app.schedule_redraw()
        self.pump()

        def edit(parent, item, artist):
            dialog = TextAnnotationDialog(parent, item, artist)
            dialog.fields["fontsize"].set("nan")
            with patch("tkinter.messagebox.showerror") as error:
                dialog._accept()
            error.assert_called_once()
            self.assertIsNone(dialog.result)
            self.assertNotIn("text_style", item)
            dialog.text.delete("1.0", "end")
            dialog.text.insert("1.0", "Revised note")
            for key, value in {
                "x": "5", "y": "30", "fontsize": "17", "color": "#123456",
                "facecolor": "#f5f8fc", "edgecolor": "#3b556b", "alpha": ".85",
                "linewidth": "1.2", "padding": ".4", "rotation": "12",
            }.items():
                dialog.fields[key].set(value)
            dialog.background.set(True)
            dialog.border.set(True)
            dialog.rounded.set(True)
            dialog.bold.set(True)
            dialog.after_idle(dialog._accept)
            return dialog

        with patch("phystools.gui.plot_app.TextAnnotationDialog", side_effect=edit):
            app.canvas.draw()
            annotation = next(iter(app._annotation_artist_map))
            bounds = annotation.get_window_extent(app.canvas.get_renderer())
            click = MouseEvent("button_press_event", app.canvas, (bounds.x0 + bounds.x1) / 2,
                               (bounds.y0 + bounds.y1) / 2, button=1, dblclick=True)
            app._on_plot_double_click(click)
        self.pump()
        self.assertEqual(original["text"], "Revised note")
        self.assertEqual(original["xy"], [5., 30.])
        artist = next(iter(app._annotation_artist_map))
        self.assertEqual(artist.get_color(), "#123456")
        self.assertEqual(artist.get_fontsize(), 17)
        self.assertEqual(artist.get_rotation(), 12)
        self.assertAlmostEqual(artist.get_bbox_patch().get_facecolor()[3], .85)
        def cancel(parent, item, artist):
            dialog = TextAnnotationDialog(parent, item, artist)
            dialog.fields["color"].set("#ff0000")
            dialog.after_idle(dialog.destroy)
            return dialog
        with patch("phystools.gui.plot_app.TextAnnotationDialog", side_effect=cancel):
            app.edit_annotation_button.invoke()
        self.assertEqual(original["text_style"]["color"], "#123456")

        preview = plt.Figure()
        ax = preview.add_subplot()
        app._draw_export_annotations(ax, 1)
        self.assertEqual(ax.texts[0].get_fontsize(), 17)
        self.assertEqual(ax.texts[0].get_position(), (5., 30.))
        self.assertEqual(ax.texts[0].get_color(), "#123456")
        self.assertEqual(ax.texts[0].get_bbox_patch().get_facecolor(), artist.get_bbox_patch().get_facecolor())
        saved = json.loads(json.dumps(app.annotations))
        project = self.path / "styled-text.plotlab"
        with patch("tkinter.filedialog.asksaveasfilename", return_value=str(project)):
            app.save_project()
        with patch("tkinter.filedialog.askopenfilename", return_value=str(project)):
            app.load_project()
        self.pump()
        self.assertEqual(app.annotations, saved)
        target = self.path / "styled-text.svg"
        with patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)):
            app.export_current_figure()
        svg = target.read_text()
        self.assertIn("Revised note", svg)
        self.assertIn("#123456", svg)
        self.assertIn("#f5f8fc", svg)
        self.assertEqual(self.dialog_errors, [])

    def test_legend_background_inherits_in_custom_panels(self):
        app = self.plot_app()
        app._set_panel_target(0)
        app.title_var.set("Custom panel title")
        app._plot_colors = {"xlabel": "#334455"}
        app._set_panel_target(None)
        app._plot_colors = {"legend_background": "#F5F8FC"}
        app.schedule_redraw()
        self.pump()
        expected_fill = (245 / 255, 248 / 255, 252 / 255, 1)
        self.assertEqual(app.axes[0].get_title(), "Custom panel title")
        self.assertEqual(app.axes[0].xaxis.label.get_color(), "#334455")
        self.assertEqual(app.axes[0].get_legend().get_frame().get_facecolor(), expected_fill)

        app._set_panel_target(0)
        self.assertEqual(app._plot_colors, {"xlabel": "#334455"})
        app._plot_colors["legend_background"] = "#ddeeff"
        app._set_panel_target(None)
        app.schedule_redraw()
        self.pump()
        self.assertEqual(app.axes[0].get_legend().get_frame().get_facecolor(), (221 / 255, 238 / 255, 1, 1))
        self.assertEqual(app.axes[1].get_legend().get_frame().get_facecolor(), expected_fill)

    def test_legacy_plotlab_and_shared_axis_conflict(self):
        app=self.plot_app()
        payload=app._project_payload()
        payload["version"]=1
        payload.pop("panels")
        payload.pop("editing_panel")
        path=self.path/"legacy.plotlab"
        path.write_text(json.dumps(payload))
        with patch("tkinter.filedialog.askopenfilename",return_value=str(path)):
            app.load_project()
        self.pump()
        self.assertEqual(app._panel_configs,{})
        app._set_panel_target(1)
        app.xmin_var.set("2")
        app.xmax_var.set("8")
        app.share_x_var.set(True)
        app.schedule_redraw()
        self.pump()
        self.assertIn("Shared X",str(app._last_plot_error))
        app.share_x_var.set(False)
        app.schedule_redraw()
        self.pump()
        self.assertIsNone(app._last_plot_error)

    def digit_app(self):
        app=DigitLab(self.root)
        self.root.geometry("1380x860+40+40")
        self.pump()
        app._install_image(np.ones((200,300,3)),"figure.png",{"kind":"image"})
        app.anchors=[(10,180),(280,180),(10,180),(10,10)]
        for variable,value in zip(app.anchor_values,("1","10","1","100")):
            variable.set(value)
        app.points.extend([(50.,150.),(100.,100.),(200.,40.)])
        app._redraw_data_points()
        app._update_anchor_table()
        self.pump()
        return app

    def test_point_table_calibrated_edit_nudge_delete_undo_and_log(self):
        app=self.digit_app()
        table=app.point_table
        table.select(1)
        self.pump()
        self.assertIsNotNone(table.highlight)
        table.x_value.set("5")
        table.y_value.set("40")
        table.apply()
        calibrated=table._coordinates([app.points[1]])[0]
        np.testing.assert_allclose(calibrated,[5,40])
        original=app.points[1]
        table.nudge(1,-1)
        np.testing.assert_allclose(app.points[1],np.array(original)+[1,-1])
        app.undo_point()
        np.testing.assert_allclose(app.points[1],original)
        app.redo_point()
        self.assertNotEqual(app.points[1],original)
        table.select(0,2)
        table.delete()
        self.assertEqual(len(app.points),1)
        app.undo_point()
        self.assertEqual(len(app.points),3)
        app.x_scale.set("log")
        app.y_scale.set("log")
        app._update_anchor_table()
        table.select(1)
        table.x_value.set("3")
        table.y_value.set("10")
        table.apply()
        np.testing.assert_allclose(table._coordinates([app.points[1]])[0],[3,10])
        prior=list(app.points)
        table.x_value.set("-1")
        table.apply()
        self.assertEqual(app.points,prior)
        self.assertIn("positiva",app.status.get())
        self.assertEqual(self.dialog_errors,[])

    def test_all_series_csv_exports_preserve_units_and_existing_files(self):
        app=self.digit_app()
        app.series_data["other/curve"]=[(80.,140.),(160.,70.)]
        app.x_unit.set("GeV")
        app.y_unit.set("MeV")
        app.include_sigma.set(True)
        app.sigma_value.set("0.2")
        app.csv_delimiter.set(";")
        target=self.path/"all.csv"
        with patch("tkinter.filedialog.asksaveasfilename",return_value=str(target)):
            app.export_csv("Todas en un CSV")
        data=pd.read_csv(target,sep=";")
        self.assertEqual(list(data.columns),["serie","x (GeV)","y (MeV)","sigma_y"])
        self.assertEqual(set(data.serie),{"series1","other/curve"})
        self.assertEqual(len(data),5)
        reserved=self.path/"series1.csv"
        reserved.write_text("keep me")
        with patch("tkinter.filedialog.askdirectory",return_value=str(self.path)):
            app.export_csv("Un CSV por serie")
        self.assertEqual(reserved.read_text(),"keep me")
        self.assertTrue((self.path/"series1_2.csv").exists())
        self.assertTrue((self.path/"other_curve.csv").exists())
        self.assertEqual(self.dialog_errors,[])

    def test_pdf_import_project_remains_self_contained(self):
        app=DigitLab(self.root)
        self.root.geometry("1380x860+40+40")
        self.pump()
        path=self.path/"paper.pdf"
        with PdfPages(path) as pdf:
            for n in (1,2):
                fig=plt.Figure(figsize=(3,2))
                ax=fig.add_subplot()
                ax.plot([0,1],[0,n])
                pdf.savefig(fig)
        app.import_pdf(path,2,144)
        self.wait_for(lambda:app.image is not None)
        self.assertEqual(app.source_info["page"],2)
        self.assertEqual(app.image.shape[:2],(288,432))
        project=self.path/"pdf.digitlab"
        expected=app.image.copy()
        with patch("tkinter.filedialog.asksaveasfilename",return_value=str(project)):
            app.save_project()
        path.unlink()
        with patch("tkinter.filedialog.askopenfilename",return_value=str(project)):
            app.load_project()
        self.pump()
        np.testing.assert_array_equal(app.image,expected)
        self.assertEqual(app.source_info["page"],2)
        self.assertEqual(app.source_info["dpi"],144)
        self.assertEqual(self.dialog_errors,[])
