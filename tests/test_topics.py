"""Topic provenance, multi-label filtering, persistence and comparison evidence."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from phystools.references.inspire import InspireClient, InspireError, Paper
from phystools.references.store import BibliographyStore
from phystools.references.topics import (
    UNTAGGED, assignments, clean_topics, compare_topics, filter_topics,
    inspire_keywords, thematic_layout, topic_catalog, topic_key,
)


class TopicLogicTests(unittest.TestCase):
    def setUp(self):
        self.papers = {
            "1": Paper("1", "Magnetic pion mass", year="2000", metadata={"keywords": [
                {"value": "QCD", "schema": "INSPIRE"}, {"value": "12.38.Aw", "schema": "PACS"},
                {"value": "Magnetic field", "source": "author"}]}),
            "2": Paper("2", "QCD sum rules", year="2010"),
            "3": Paper("3", "Both topics", year="2020"),
            "4": Paper("4", "Unclassified"),
        }
        self.personal = {"1": clean_topics(["Campo magnético"]), "2": clean_topics(["FESR"]),
                         "3": clean_topics(["Campo magnético", "FESR"])}
        self.edges = {("1", "2"), ("2", "1"), ("3", "1"), ("3", "2"), ("4", "2")}

    def test_unicode_and_provenance_are_explicit(self):
        labels = clean_topics(" Campo   magnético ; CAMPO MAGNE\u0301TICO\nFESR")
        self.assertEqual(len(labels), 2)
        self.assertEqual(topic_key("ＱＣＤ"), "qcd")
        with self.assertRaises(ValueError):
            clean_topics(["x" * 121])
        external = assignments(self.papers, self.personal, "inspire")
        self.assertIn("qcd", external["1"])
        self.assertNotIn("12.38.aw", external["1"])
        self.assertNotIn("campo magnético", external["1"])
        combined = assignments(self.papers, self.personal, "both")
        self.assertIn("campo magnético", combined["1"])
        self.assertIn(("12.38.Aw", "PACS"), inspire_keywords(self.papers["1"]))

    def test_any_all_unclassified_search_and_induced_edges(self):
        topics = assignments(self.papers, self.personal)
        a, b = topic_key("Campo magnético"), "fesr"
        self.assertEqual(set(filter_topics(self.papers, self.edges, topics, {a, b})[0]), {"1", "2", "3"})
        both, links = filter_topics(self.papers, self.edges, topics, {a, b}, "all")
        self.assertEqual(set(both), {"3"})
        self.assertEqual(links, set())
        self.assertEqual(set(filter_topics(self.papers, self.edges, topics, {UNTAGGED})[0]), {"4"})
        self.assertEqual(set(filter_topics(self.papers, self.edges, topics, query="sum rules")[0]), {"2"})
        self.assertEqual(next(count for key, _, count in topic_catalog(topics) if key == a), 2)

    def test_comparison_separates_overlap_and_exclusive_directed_links(self):
        topics = assignments(self.papers, self.personal)
        result = compare_topics(self.papers, self.edges, topics, "campo magnético", "fesr")
        self.assertEqual(result.shared, {"3"})
        self.assertEqual(result.a_to_b, {("1", "2")})
        self.assertEqual(result.b_to_a, {("2", "1")})
        with self.assertRaises(ValueError):
            compare_topics(self.papers, self.edges, topics, UNTAGGED, "fesr")
        empty = compare_topics(self.papers, set(), topics, "campo magnético", "fesr")
        self.assertEqual(empty.a_to_b, set())
        self.assertEqual(empty.shared, {"3"})

    def test_thematic_layout_has_one_node_per_paper_and_honors_chosen_topics(self):
        topics = assignments(self.papers, self.personal)
        first, columns = thematic_layout(self.papers, topics)
        self.assertEqual(set(first), set(self.papers))
        self.assertIn("Sin tema", columns.values())
        self.assertEqual(first, thematic_layout(dict(reversed(list(self.papers.items()))), topics)[0])
        preferred, _ = thematic_layout(self.papers, topics, {"fesr"})
        self.assertNotEqual(first["3"][0], preferred["3"][0])


class TopicStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "library.sqlite3"
        self.store = BibliographyStore(self.path)
        self.addCleanup(lambda: self.store.close())
        self.a = self.store.create_bibliography("A")
        self.b = self.store.create_bibliography("B")
        self.paper = Paper("1", "A paper", dois=("10.1234/paper",))
        self.store.add_paper(self.a, self.paper)
        self.store.add_paper(self.a, Paper("2", "Another paper"))

    def test_batch_edits_share_across_bibliographies_and_survive_metadata_and_reopen(self):
        self.store.set_topics(["1", "2"], "QCD; FESR")
        self.store.copy_papers(["1"], self.b)
        self.store.set_topics(["1"], "fesr", "remove")
        self.assertEqual(set(self.store.personal_topics()["1"]), {"qcd"})
        self.assertEqual(set(self.store.personal_topics()["2"]), {"qcd", "fesr"})
        self.store.refresh_metadata(self.a, "1", replace(self.paper, metadata={"keywords": [{"value": "New keyword"}]}))
        self.assertEqual(set(self.store.personal_topics()["1"]), {"qcd"})
        merged = self.store.merge_bibliographies("Merged", [self.a, self.b])
        subset = self.store.create_bibliography("Subset", ["1"])
        self.store.close()
        self.store = BibliographyStore(self.path)
        self.assertEqual(len(self.store.papers(merged)), 2)
        self.assertEqual(len(self.store.papers(subset)), 1)
        self.assertIn("qcd", self.store.personal_topics()["1"])
        self.store.set_topics(["1"], "", "replace")
        self.assertNotIn("1", self.store.personal_topics())

    def test_invalid_batch_rolls_back_and_refresh_does_not_import_into_other_bibliographies(self):
        self.store.set_topics(["1"], "Keep")
        with self.assertRaises(ValueError):
            self.store.set_topics(["1", "missing"], "Wrong", "replace")
        self.assertEqual(self.store.personal_topics()["1"], {"keep": "Keep"})
        with self.assertRaises(ValueError):
            self.store.refresh_metadata(self.b, "1", self.paper)
        self.assertEqual(self.store.papers(self.b), [])

    def test_version_two_migration_preserves_articles(self):
        self.store.db.executescript("DROP TABLE paper_topics; DROP TABLE topics; PRAGMA user_version=2;")
        self.store.close()
        self.store = BibliographyStore(self.path)
        self.assertEqual(self.store.papers(self.a)[0], self.paper)
        self.assertEqual(self.store.db.execute("PRAGMA user_version").fetchone()[0], 4)
        self.store.set_topics(["1"], "New topic")
        self.assertIn("new topic", self.store.personal_topics()["1"])

    def test_metadata_lookup_validates_identity(self):
        data = {"metadata": {"control_number": 1, "titles": [{"title": "A paper"}],
                             "keywords": [{"value": "QCD", "schema": "INSPIRE"}]}}
        with patch.object(InspireClient, "_get_json", return_value=data):
            self.assertEqual(InspireClient().fetch_record("1").inspire_id, "1")
            with self.assertRaises(InspireError):
                InspireClient().fetch_record("2")
