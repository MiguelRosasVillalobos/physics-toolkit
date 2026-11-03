"""Directed graph, pagination, offline persistence and year-filter regressions."""
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from phystools.references.graph import chronological_layout, filter_graph
from phystools.references.inspire import InspireClient, InspireError, Paper, RelatedPage, paper_from_record
from phystools.references.store import BibliographyStore


def record(recid, title="A paper", year=2000):
    return {"id": str(recid), "metadata": {"control_number": recid, "titles": [{"title": title}],
                                           "publication_info": [{"year": year}]}}


class RelatedApiTests(unittest.TestCase):
    def test_direction_pagination_and_papers_without_doi(self):
        data = {"hits": {"total": 52, "hits": [record(20)]}, "links": {"next": "https://inspirehep.net/api/literature?page=3"}}
        for direction, operator in (("references", "citedby"), ("citations", "refersto")):
            with patch("phystools.references.inspire.urlopen", return_value=BytesIO(json.dumps(data).encode())) as get:
                page = InspireClient().fetch_related("10", direction, 2)
            query = parse_qs(urlsplit(get.call_args.args[0].full_url).query)
            self.assertEqual(query["q"], [operator + ":recid:10"])
            self.assertEqual(query["size"], ["25"])
            self.assertEqual(query["page"], ["2"])
            self.assertEqual(page.next_page, 3)
            self.assertEqual(page.papers[0].dois, ())
            self.assertEqual(page.papers[0].inspire_id, "20")
        self.assertEqual(paper_from_record(record(20)).year, "2000")

    def test_last_page_search_window_and_malformed_response(self):
        data = {"hits": {"total": {"value": 15000}, "hits": [record(20)]}, "links": {"next": "ignored"}}
        with patch("phystools.references.inspire.urlopen", return_value=BytesIO(json.dumps(data).encode())):
            self.assertIsNone(InspireClient().fetch_related("10", "citations", 400).next_page)
        for data in ({}, {"hits": {"total": 3, "hits": [{}]}},
                     {"hits": {"total": 99, "hits": []}, "links": {"next": "ignored"}}):
            with patch("phystools.references.inspire.urlopen", return_value=BytesIO(json.dumps(data).encode())):
                with self.assertRaises(InspireError):
                    InspireClient().fetch_related("10", "references")


class CitationGraphTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "graph.sqlite3"
        self.store = BibliographyStore(self.path)
        self.addCleanup(lambda: self.store.close())
        self.a = self.store.create_bibliography("A")
        self.b = self.store.create_bibliography("B")
        self.root = Paper("10", "Root", year="2000", abstract="Keep this abstract", metadata={"references": [{"record": {"$ref": "https://inspirehep.net/api/literature/20"}}]})
        self.ref = Paper("20", "Reference", year="1990")
        self.citer = Paper("30", "Citing paper", year="2010")
        self.unknown = Paper("40", "No date")
        self.store.add_paper(self.a, self.root)
        self.store.add_paper(self.b, self.root)

    def test_edges_are_directed_scoped_and_survive_reopening(self):
        self.store.save_expansion(self.a, "10", "references", 1, RelatedPage((self.ref, self.ref), 1, None))
        self.store.save_expansion(self.a, "10", "citations", 1, RelatedPage((self.citer,), 2, 2))
        papers, edges = self.store.graph_data(self.a)
        self.assertEqual(set(papers), {"10", "20", "30"})
        self.assertEqual(edges, {("10", "20"), ("30", "10")})
        self.assertEqual(set(self.store.graph_data(self.b)[0]), {"10"})
        self.assertEqual(len(self.store.papers(self.a)), 1)
        self.store.close()
        self.store = BibliographyStore(self.path)
        self.assertEqual(self.store.graph_data(self.a)[1], edges)
        self.assertEqual(self.store.expansion_state(self.a, "10", "citations"), {"next_page": 2, "total": 2})
        self.store.copy_papers(["20"], self.a)
        self.assertEqual(len(self.store.papers(self.a)), 2)

    def test_failed_page_rolls_back_and_can_be_retried(self):
        conflicting = Paper("99", "Conflict", dois=("10.1234/conflict",))
        self.store.add_paper(self.b, conflicting)
        broken = Paper("98", "Bad", dois=("10.1234/conflict",))
        with self.assertRaises(ValueError):
            self.store.save_expansion(self.a, "10", "references", 1, RelatedPage((self.ref, broken), 2, None))
        self.assertEqual(set(self.store.graph_data(self.a)[0]), {"10"})
        self.assertEqual(self.store.expansion_state(self.a, "10", "references")["next_page"], 1)
        self.store.save_expansion(self.a, "10", "references", 1, RelatedPage((self.ref,), 1, None))
        with self.assertRaises(ValueError):
            self.store.save_expansion(self.a, "10", "references", 1, RelatedPage((self.ref,), 1, None))

    def test_offline_metadata_links_and_sparse_search_preserve_rich_metadata(self):
        self.store.add_paper(self.a, self.ref)
        self.assertEqual(self.store.graph_data(self.a)[1], {("10", "20")})
        self.store.save_expansion(self.a, "20", "citations", 1, RelatedPage((Paper("10", "Root"),), 1, None))
        paper = self.store.graph_data(self.a)[0]["10"]
        self.assertEqual(paper.abstract, self.root.abstract)
        self.assertEqual(paper.metadata, self.root.metadata)
        self.assertEqual(paper.year, "2000")

    def test_migration_preserves_bibliographies_and_deleted_ids_cannot_receive_pages(self):
        self.store.db.executescript("DROP TABLE expansions; DROP TABLE graph_nodes; DROP TABLE citation_edges; PRAGMA user_version=1;")
        self.store.close()
        self.store = BibliographyStore(self.path)
        self.assertEqual(self.store.papers(self.a), [self.root])
        self.assertEqual(self.store.db.execute("PRAGMA user_version").fetchone()[0], 4)
        self.store.delete_bibliography(self.a)
        other = self.store.create_bibliography("Another")
        with self.assertRaises(ValueError):
            self.store.save_expansion(self.a, "10", "references", 1, RelatedPage((self.ref,), 1, None))
        self.assertEqual(self.store.graph_data(other), ({}, set()))

    def test_inclusive_filter_unknown_year_and_deterministic_layout(self):
        papers = {p.inspire_id: p for p in (self.root, self.ref, self.citer, self.unknown)}
        edges = {("10", "20"), ("30", "10"), ("40", "10")}
        visible, filtered = filter_graph(papers, edges, "2000", "2010", False)
        self.assertEqual(set(visible), {"10", "30"})
        self.assertEqual(filtered, {("30", "10")})
        self.assertIn("40", filter_graph(papers, edges, "2000", "2000", True)[0])
        for lower, upper in (("20x0", ""), ("2010", "2000")):
            with self.assertRaises(ValueError):
                filter_graph(papers, edges, lower, upper)
        positions, columns = chronological_layout(papers)
        self.assertLess(positions["20"][0], positions["10"][0])
        self.assertEqual(positions, chronological_layout(dict(reversed(list(papers.items()))))[0])
        self.assertIn("Sin año", columns.values())
        dense = {str(i): Paper(str(i), f"Paper {i}", year="2026") for i in range(25)}
        positions, _ = chronological_layout(dense)
        self.assertEqual(len({x for x, _ in positions.values()}), 5)
        self.assertLessEqual(max(y for _, y in positions.values()), 440)
