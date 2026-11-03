"""Tk workflow checks; no network calls or personal bibliography writes."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import time
import tkinter as tk
from tkinter import ttk
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from phystools.gui.reference_app import ReferenceLab
from phystools.references.inspire import InspireError, Paper, RelatedPage
from phystools.references.openalex import OpenAlexError


class ReferenceGuiTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"A graphical Tk display is required: {exc}")
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.errors = []
        self.root.report_callback_exception = lambda _type, value, _tb: self.errors.append(value)
        self.paper = Paper("51188", "A Model of Leptons", ("Weinberg, Steven",), "1967",
                           "Phys.Rev.Lett.", ("10.1103/physrevlett.19.1264",))
        self.client = Mock()
        self.client.fetch_doi.return_value = self.paper
        self.app = ReferenceLab(self.root, Path(self.temp.name) / "library.sqlite3", self.client)
        self.addCleanup(self.app.close)

    def pump(self, predicate=lambda: True):
        deadline = time.monotonic() + 3
        while True:
            self.root.update()
            if predicate():
                break
            if time.monotonic() > deadline:
                self.fail("Tk workflow timed out")
            time.sleep(.01)
        self.assertEqual(self.errors, [])

    def new(self, name):
        with patch("phystools.gui.reference_app.simpledialog.askstring", return_value=name):
            self.app.new_bibliography()
        self.pump()
        return self.app.active_id

    def test_import_cache_selection_merge_and_persistence(self):
        a = self.new("Tesis")
        self.app.doi.set("https://doi.org/10.1103/PhysRevLett.19.1264")
        self.app.add_button.invoke()
        self.pump(lambda: not self.app.busy)
        self.assertEqual(len(self.app.paper_rows), 1)
        b = self.new("QCD")
        self.app.doi.set(self.paper.dois[0])
        self.app.add_doi()
        self.pump()
        self.client.fetch_doi.assert_called_once()
        self.app.select_all()
        with patch("phystools.gui.reference_app.simpledialog.askstring", return_value="Subset"):
            self.app.subset_button.invoke()
        self.pump()
        self.assertEqual(len(self.app.paper_rows), 1)
        self.app.libraries.selection_set(str(a), str(b))
        self.pump()
        with patch("phystools.gui.reference_app.simpledialog.askstring", return_value="Unión"):
            self.app.merge_button.invoke()
        self.pump()
        self.assertEqual(self.app.heading.get(), "Unión")
        self.assertEqual(len(self.app.paper_rows), 1)
        self.assertEqual(len(self.app.store.papers(a)), 1)
        self.assertEqual(len(self.app.store.papers(b)), 1)
        self.app.select_all()
        # Drive the actual modal destination picker through Tk's event loop.
        def choose_destination():
            dialog = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
            body = dialog.winfo_children()[0]
            button = next(w for w in body.winfo_children() if isinstance(w, ttk.Button))
            button.invoke()
        self.root.after(50, choose_destination)
        self.app.copy_selection()
        self.pump()
        self.assertIn("ya estaban", self.app.status.get())
        with patch("phystools.gui.reference_app.messagebox.askyesno", return_value=True):
            self.app.select_all()
            self.app.remove_selection()
        self.pump()
        self.assertEqual(len(self.app.paper_rows), 0)
        self.assertEqual(len(self.app.store.papers(a)), 1)
        self.root.geometry("1024x680")
        self.pump()

    def test_inflight_result_stays_with_original_bibliography_and_error_recovers(self):
        a = self.new("Tesis")
        release = Event()
        self.addCleanup(release.set)
        self.client.fetch_doi.side_effect = lambda _doi: (release.wait(2), self.paper)[1]
        self.app.doi.set(self.paper.dois[0])
        self.app.add_doi()
        b = self.new("Otra")
        release.set()
        self.pump(lambda: not self.app.busy)
        self.assertEqual(self.app.active_id, b)
        self.assertEqual(self.app.store.papers(a), [self.paper])
        self.assertEqual(self.app.store.papers(b), [])
        self.client.fetch_doi.side_effect = InspireError("Sin conexión")
        self.app.doi.set("10.1234/notcached")
        with patch("phystools.gui.reference_app.messagebox.showerror") as error:
            self.app.add_doi()
            self.pump(lambda: not self.app.busy)
        error.assert_called_once()
        self.assertFalse(self.app.add_button.instate(["disabled"]))
        self.assertEqual(self.app.store.papers(b), [])

    def test_map_expand_select_filter_zoom_drag_open_and_add(self):
        bibliography = self.new("Mapa")
        self.app.store.add_paper(bibliography, self.paper)
        self.app.refresh_libraries()
        self.app.papers.selection_set(self.paper.inspire_id)
        self.app.explore_selection()
        self.root.overrideredirect(True)
        self.root.geometry("1280x800+60+60")
        self.pump()
        explorer = self.app.explorer
        ref = Paper("20", "Earlier paper", year="1961")
        citer = Paper("30", "Later paper", year="2020", metadata={"arxiv_eprints": [{"value": "2001.12345"}]})
        unknown = Paper("40", "No year")
        self.client.fetch_related.side_effect = [RelatedPage((ref,), 1, None), RelatedPage((citer,), 2, 2),
                                                 RelatedPage((unknown,), 2, None)]
        explorer.references_button.invoke()
        self.pump(lambda: not explorer.busy)
        self.assertEqual(explorer.edges, {(self.paper.inspire_id, "20")})
        self.assertTrue(explorer.references_button.instate(["disabled"]))
        explorer.citations_button.invoke()
        self.pump(lambda: not explorer.busy)
        self.assertIn(("30", self.paper.inspire_id), explorer.edges)
        explorer.citations_button.invoke()
        self.pump(lambda: not explorer.busy)
        self.assertTrue(explorer.citations_button.instate(["disabled"]))
        self.assertEqual(self.client.fetch_related.call_args.args, (self.paper.inspire_id, "citations", 2))
        self.assertEqual(len(self.app.store.papers(bibliography)), 1)

        explorer.lower.set("2020")
        explorer.upper.set("2020")
        explorer.unknown.set(False)
        explorer.apply_filter()
        self.assertEqual(set(explorer.visible), {"30"})
        self.assertEqual(explorer.view.edges, set())
        explorer.clear_filter()
        self.pump()
        view, canvas = explorer.view, explorer.view.canvas
        # Select a node through real canvas events, then drag it vertically.
        x, y = (v * view.zoom for v in view.positions["20"])
        x -= canvas.canvasx(0)
        y -= canvas.canvasy(0)
        old_y = view.positions["20"][1]
        canvas.event_generate("<ButtonPress-1>", x=int(x), y=int(y))
        canvas.event_generate("<B1-Motion>", x=int(x), y=int(y + 30))
        canvas.event_generate("<ButtonRelease-1>", x=int(x), y=int(y + 30))
        self.pump()
        self.assertEqual(explorer.selected, "20")
        self.assertGreater(view.positions["20"][1], old_y)
        old_zoom = view.zoom
        canvas.event_generate("<Button-4>", x=100, y=100)
        self.pump()
        self.assertGreater(view.zoom, old_zoom)
        x, y = (v * view.zoom for v in view.positions["20"])
        canvas.event_generate("<Motion>", x=int(x - canvas.canvasx(0)), y=int(y - canvas.canvasy(0)))
        self.pump()
        tooltip_text = [canvas.itemcget(item, "text") for item in canvas.find_withtag("tooltip")
                        if canvas.type(item) == "text"]
        self.assertTrue(any("Earlier paper" in text for text in tooltip_text))
        with patch("phystools.gui.reference_map.webbrowser.open") as open_url:
            explorer.open_button.invoke()
            open_url.assert_called_once_with(ref.url)
        explorer.select_node("30")
        with patch("phystools.gui.reference_map.webbrowser.open") as open_url:
            explorer.article_button.invoke()
            open_url.assert_called_once_with("https://arxiv.org/abs/2001.12345")
        explorer.add_button.invoke()
        self.pump()
        self.assertEqual(len(self.app.store.papers(bibliography)), 2)
        self.assertTrue(explorer.add_button.instate(["disabled"]))
        self.root.geometry("1024x680+60+60")
        self.pump()
        self.assertLessEqual(explorer.add_button.winfo_rooty() + explorer.add_button.winfo_height(),
                             self.root.winfo_rooty() + self.root.winfo_height())

    def test_map_inflight_switch_failure_retry_and_close(self):
        a = self.new("Origen")
        self.app.store.add_paper(a, self.paper)
        self.app.refresh_libraries()
        explorer = self.app.explorer
        release = Event()
        self.addCleanup(release.set)
        ref = Paper("20", "Reference", year="1961")
        self.client.fetch_related.side_effect = lambda *_args: (release.wait(2), RelatedPage((ref,), 1, None))[1]
        explorer.expand("references")
        b = self.new("Destino")
        release.set()
        self.pump(lambda: not explorer.busy)
        self.assertEqual(explorer.bibliography_id, b)
        self.assertEqual(explorer.papers, {})
        self.assertIn("20", self.app.store.graph_data(a)[0])
        self.app.refresh_libraries(a)
        self.client.fetch_related.side_effect = InspireError("Sin conexión")
        with patch("phystools.gui.reference_app.messagebox.showerror") as error:
            explorer.expand("citations")
            self.pump(lambda: not explorer.busy)
        error.assert_called_once()
        self.assertEqual(self.app.store.expansion_state(a, self.paper.inspire_id, "citations")["next_page"], 1)
        self.assertFalse(explorer.citations_button.instate(["disabled"]))
        release.clear()
        self.client.fetch_related.side_effect = lambda *_args: (release.wait(2), RelatedPage((), 0, None))[1]
        explorer.expand("citations")
        self.app.close()
        release.set()
        self.assertTrue(explorer.closed)

    def test_topic_batch_edit_filter_compare_and_create_bibliography(self):
        bibliography = self.new("Temática")
        other = Paper("20", "Pion QCD sum rules", year="2020", metadata={"keywords": [{"value": "QCD", "schema": "INSPIRE"}]})
        self.app.store.add_paper(bibliography, self.paper)
        self.app.store.add_paper(bibliography, other)
        self.app.refresh_libraries()
        self.app.papers.selection_set(self.paper.inspire_id, "20")
        editor = self.app.edit_selected_topics()
        editor.text.insert("1.0", "Campo magnético; FESR")
        editor.save()
        self.pump()
        topics = self.app.topic_workspace
        self.app.notebook.select(topics)
        self.pump()
        self.assertEqual(len(topics.table.get_children()), 2)
        self.assertEqual(len(self.app.store.personal_topics()), 2)
        ids = [iid for iid, key in topics.topic_keys.items() if key in ("campo magnético", "fesr")]
        topics.topic_tree.selection_set(ids)
        self.pump()
        self.assertFalse(topics.compare_button.instate(["disabled"]))
        topics.lower.set("20")  # Draft text must not alter a comparison or a background refresh.
        self.app.refresh_libraries()
        self.pump()
        comparison = topics.compare()
        self.pump()
        self.assertEqual(len(comparison.tree.get_children()), 2)
        self.assertNotIn("años 20–", comparison.scope)
        comparison.tree.selection_set("20")
        with patch("phystools.gui.topic_dialogs.webbrowser.open") as open_url:
            comparison.open_selected()
            open_url.assert_called_once_with(other.url)
        comparison.destroy()
        topics.lower.set("")
        topics.query.set("Pion")
        topics.filter_table()
        self.assertEqual(set(topics.visible), {"20"})
        topics.select_all()
        with patch("phystools.gui.topic_workspace.simpledialog.askstring", return_value="Piones"):
            topics.create_bibliography()
        self.pump()
        subset = next(row["id"] for row in self.app.store.bibliographies() if row["name"] == "Piones")
        self.assertEqual(self.app.store.papers(subset), [other])
        self.assertEqual(len(self.app.store.papers(bibliography)), 2)
        topics.query.set("")
        topics.source.set("INSPIRE")
        topics._source_changed()
        key = next(iid for iid, key in topics.topic_keys.items() if key == "qcd")
        topics.topic_tree.selection_set(key)
        self.pump()
        self.assertEqual(set(topics.visible), {"20"})
        topics.select_all()
        editor = topics.edit_selected()
        editor.keywords.selection_set("0")
        editor.adopt()
        editor.save()
        self.pump()
        self.assertIn("qcd", self.app.store.personal_topics()["20"])

    def test_topic_map_filters_and_metadata_refresh_preserve_personal_tags(self):
        bibliography = self.new("Mapa temático")
        self.app.store.add_paper(bibliography, self.paper)
        other = Paper("20", "Another paper", year="2020")
        self.app.store.add_paper(bibliography, other)
        self.app.store.set_topics([self.paper.inspire_id], "FESR")
        self.app.store.set_topics(["20"], "QCD")
        self.app.refresh_libraries()
        explorer = self.app.explorer
        self.app.notebook.select(explorer)
        explorer.grouping.set("Temas")
        explorer.apply_filter()
        self.pump()
        self.assertTrue(explorer.view.thematic)
        self.assertEqual(set(explorer.view.columns.values()), {"FESR", "QCD"})
        dialog = explorer.show_filters()
        chosen = next(iid for iid, key in dialog.keys.items() if key == "fesr")
        dialog.tree.selection_set(chosen)
        dialog.lower.set("1960")
        dialog.upper.set("1970")
        dialog.apply()
        self.pump()
        self.assertEqual(set(explorer.visible), {self.paper.inspire_id})
        self.assertIn("3", explorer.filters_button.cget("text"))
        self.client.fetch_record.return_value = replace(self.paper, metadata={"keywords": [{"value": "Fresh keyword", "schema": "INSPIRE"}]})
        explorer.metadata_button.invoke()
        self.pump(lambda: not explorer.busy)
        self.client.fetch_record.assert_called_once_with(self.paper.inspire_id)
        self.assertEqual(self.app.store.personal_topics()[self.paper.inspire_id], {"fesr": "FESR"})
        explorer.topic_source.set("INSPIRE")
        explorer._topic_source_changed()
        self.assertIn("fresh keyword", explorer.topics[self.paper.inspire_id])
        self.assertEqual(len(self.app.store.papers(bibliography)), 2)

    def test_load_words_repairs_sparse_cache_and_reuses_external_results(self):
        bibliography = self.new("Palabras")
        self.app.store.add_paper(bibliography, self.paper)
        self.app.store.set_topics([self.paper.inspire_id], "My label")
        self.app.refresh_libraries()
        snapshot = {"status": "ok", "doi": self.paper.dois[0], "id": "https://openalex.org/W1",
                    "keywords": [{"display_name": "leptons", "score": .9}],
                    "primary_topic": {"display_name": "Particle physics", "score": .99},
                    "fetched_at": "2026-11-01T00:00:00+00:00"}
        external = Mock()
        external.fetch_paper.return_value = snapshot
        self.app.keyword_loader.clients["openalex"] = external
        sparse = Paper(self.paper.inspire_id, self.paper.title, metadata={"keywords": [{"value": "Electroweak", "schema": "INSPIRE"}]})
        self.client.fetch_keywords.return_value = sparse
        dialog = self.app.load_words()
        dialog.start()
        self.pump(lambda: not self.app.keyword_loader.busy)
        paper = self.app.store.papers(bibliography)[0]
        self.assertEqual(paper.dois, self.paper.dois)
        self.assertEqual(paper.year, self.paper.year)
        self.assertEqual(paper.enrichments["openalex"]["status"], "ok")
        self.assertIn("my label", self.app.store.personal_topics()[self.paper.inspire_id])
        topics = self.app.topic_workspace
        topics.source.set("OpenAlex")
        topics._source_changed()
        self.assertIn("leptons", topics.topics[self.paper.inspire_id])
        topics.source.set("Temas OA")
        topics._source_changed()
        self.assertIn("particle physics", topics.topics[self.paper.inspire_id])
        dialog = self.app.load_words()
        dialog.start()
        self.pump(lambda: not self.app.keyword_loader.busy)
        self.assertEqual(self.app.keyword_loader.stats["cached"], 2)
        self.client.fetch_keywords.assert_called_once()
        external.fetch_paper.assert_called_once()

    def test_word_loading_stops_limited_provider_and_cancels_without_changing_destination(self):
        a = self.new("Origen")
        self.app.store.add_paper(a, self.paper)
        self.app.store.add_paper(a, Paper("20", "Another", dois=("10.1234/another",)))
        self.app.refresh_libraries()
        external = Mock()
        external.fetch_paper.side_effect = OpenAlexError("Rate limit", stop_batch=True)
        self.app.keyword_loader.clients["openalex"] = external
        dialog = self.app.load_words()
        dialog.provider.set("OpenAlex")
        dialog.start()
        self.pump(lambda: not self.app.keyword_loader.busy)
        external.fetch_paper.assert_called_once()
        self.assertEqual(len(self.app.keyword_loader.stats["errors"]), 1)
        self.assertEqual(self.app.keyword_loader.stats["skipped"], 1)
        def reject_doi(paper):
            error = OpenAlexError("Different DOI", kind="doi_mismatch")
            error.expected_dois = list(paper.dois)
            error.received_doi = "10.1234/wrong"
            raise error
        external.fetch_paper.side_effect = reject_doi
        dialog = self.app.load_words()
        dialog.provider.set("OpenAlex")
        dialog.start()
        self.pump(lambda: not self.app.keyword_loader.busy)
        self.assertTrue(all(p.enrichments["openalex"]["status"] == "doi_mismatch" for p in self.app.store.papers(a)))
        dialog = self.app.load_words()
        dialog.provider.set("OpenAlex")
        dialog.start()
        self.pump(lambda: not self.app.keyword_loader.busy)
        self.assertEqual(self.app.keyword_loader.stats["cached"], 2)
        release = Event()
        self.addCleanup(release.set)
        snapshot = {"status": "ok", "doi": self.paper.dois[0], "keywords": [{"display_name": "Leptons", "score": .9}]}
        external.fetch_paper.side_effect = lambda _paper: (release.wait(2), snapshot)[1]
        dialog = self.app.load_words()
        dialog.provider.set("OpenAlex")
        dialog.force.set(True)
        dialog.start()
        b = self.new("Destino")
        self.app.keyword_loader.cancel()
        release.set()
        self.pump(lambda: not self.app.keyword_loader.busy)
        self.assertTrue(self.app.keyword_loader.stats["canceled"])
        self.assertEqual(self.app.active_id, b)
        self.assertEqual(self.app.store.papers(b), [])
        self.assertEqual(self.app.store.papers(a)[0].enrichments["openalex"]["status"], "ok")


if __name__ == "__main__":
    unittest.main()
