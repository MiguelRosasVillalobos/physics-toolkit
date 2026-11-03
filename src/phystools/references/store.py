"""SQLite catalog: papers are shared; bibliography membership is independent."""
import json
from dataclasses import asdict, replace
import os
from pathlib import Path
import sqlite3

from .inspire import Paper, normalize_doi
from .topics import clean_topics


def default_database_path() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "phystools/referencelab.sqlite3"


class BibliographyStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1, 2, 3, 4):
            self.db.close()
            raise ValueError("Esta biblioteca fue creada por una versión más reciente de ReferenceLab.")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS papers (
                inspire_id TEXT PRIMARY KEY, payload TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS dois (
                doi TEXT PRIMARY KEY,
                paper_id TEXT NOT NULL REFERENCES papers(inspire_id)
            );
            CREATE TABLE IF NOT EXISTS bibliographies (
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL COLLATE NOCASE UNIQUE
            );
            CREATE TABLE IF NOT EXISTS memberships (
                bibliography_id INTEGER NOT NULL REFERENCES bibliographies(id) ON DELETE CASCADE,
                paper_id TEXT NOT NULL REFERENCES papers(inspire_id),
                PRIMARY KEY (bibliography_id, paper_id)
            );
            CREATE TABLE IF NOT EXISTS graph_nodes (
                bibliography_id INTEGER NOT NULL REFERENCES bibliographies(id) ON DELETE CASCADE,
                paper_id TEXT NOT NULL REFERENCES papers(inspire_id),
                PRIMARY KEY (bibliography_id, paper_id)
            );
            CREATE TABLE IF NOT EXISTS citation_edges (
                source TEXT NOT NULL REFERENCES papers(inspire_id),
                target TEXT NOT NULL REFERENCES papers(inspire_id),
                PRIMARY KEY (source, target)
            );
            CREATE TABLE IF NOT EXISTS expansions (
                bibliography_id INTEGER NOT NULL REFERENCES bibliographies(id) ON DELETE CASCADE,
                paper_id TEXT NOT NULL REFERENCES papers(inspire_id),
                direction TEXT NOT NULL CHECK(direction IN ('references', 'citations')),
                next_page INTEGER, total INTEGER NOT NULL,
                PRIMARY KEY (bibliography_id, paper_id, direction)
            );
            CREATE TABLE IF NOT EXISTS topics (
                key TEXT PRIMARY KEY, label TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS paper_topics (
                paper_id TEXT NOT NULL REFERENCES papers(inspire_id),
                topic_key TEXT NOT NULL REFERENCES topics(key),
                PRIMARY KEY (paper_id, topic_key)
            );
            CREATE TABLE IF NOT EXISTS paper_enrichments (
                paper_id TEXT NOT NULL REFERENCES papers(inspire_id),
                provider TEXT NOT NULL, payload TEXT NOT NULL,
                PRIMARY KEY (paper_id, provider)
            );
            PRAGMA user_version = 4;
        """)

    def close(self):
        self.db.close()

    def personal_topics(self):
        result = {}
        for row in self.db.execute("SELECT pt.paper_id, t.key, t.label FROM paper_topics pt JOIN topics t ON pt.topic_key=t.key ORDER BY t.key"):
            result.setdefault(row["paper_id"], {})[row["key"]] = row["label"]
        return result

    def known_topics(self):
        return [row[0] for row in self.db.execute("SELECT label FROM topics ORDER BY key")]

    def set_topics(self, paper_ids, labels, mode="add"):
        labels = clean_topics(labels)
        if mode not in ("add", "remove", "replace"):
            raise ValueError("Operación de temas no válida.")
        with self.db:
            for paper_id in dict.fromkeys(paper_ids):
                if not self.db.execute("SELECT 1 FROM papers WHERE inspire_id=?", (paper_id,)).fetchone():
                    raise ValueError("Uno de los artículos seleccionados ya no existe.")
                if mode == "replace":
                    self.db.execute("DELETE FROM paper_topics WHERE paper_id=?", (paper_id,))
                for key, label in labels.items():
                    if mode == "remove":
                        self.db.execute("DELETE FROM paper_topics WHERE paper_id=? AND topic_key=?", (paper_id, key))
                    else:
                        self.db.execute("INSERT OR IGNORE INTO topics VALUES (?, ?)", (key, label))
                        self.db.execute("INSERT OR IGNORE INTO paper_topics VALUES (?, ?)", (paper_id, key))

    def refresh_metadata(self, bibliography_id, paper_id, paper):
        with self.db:
            self._require_bibliography(bibliography_id)
            if paper.inspire_id != paper_id or paper_id not in self.graph_data(bibliography_id)[0]:
                raise ValueError("El registro actualizado no corresponde al artículo de este mapa.")
            self._cache_paper(paper)

    @staticmethod
    def _name(name):
        name = name.strip()
        if not name:
            raise ValueError("La bibliografía necesita un nombre.")
        return name

    def _require_bibliography(self, bibliography_id):
        if not self.db.execute("SELECT 1 FROM bibliographies WHERE id=?", (bibliography_id,)).fetchone():
            raise ValueError("La bibliografía ya no existe.")

    def _create(self, name):
        try:
            return self.db.execute("INSERT INTO bibliographies(name) VALUES (?)", (self._name(name),)).lastrowid
        except sqlite3.IntegrityError as exc:
            raise ValueError("Ya existe una bibliografía con ese nombre.") from exc

    def create_bibliography(self, name, paper_ids=()):
        with self.db:
            bibliography_id = self._create(name)
            self._copy(paper_ids, bibliography_id)
        return bibliography_id

    def rename_bibliography(self, bibliography_id, name):
        with self.db:
            self._require_bibliography(bibliography_id)
            try:
                self.db.execute("UPDATE bibliographies SET name=? WHERE id=?", (self._name(name), bibliography_id))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Ya existe una bibliografía con ese nombre.") from exc
        return True

    def delete_bibliography(self, bibliography_id):
        with self.db:
            self.db.execute("DELETE FROM bibliographies WHERE id=?", (bibliography_id,))
        return True

    def bibliographies(self):
        return self.db.execute("""
            SELECT b.id, b.name, COUNT(m.paper_id) AS count FROM bibliographies b
            LEFT JOIN memberships m ON b.id=m.bibliography_id GROUP BY b.id
            ORDER BY b.name COLLATE NOCASE, b.id
        """).fetchall()

    def _decode(self, row):
        data = json.loads(row["payload"])
        data["authors"] = tuple(data["authors"])
        data["dois"] = tuple(data["dois"])
        data["enrichments"] = {item["provider"]: json.loads(item["payload"]) for item in self.db.execute(
            "SELECT provider, payload FROM paper_enrichments WHERE paper_id=?", (data["inspire_id"],))}
        return Paper(**data)

    def papers(self, bibliography_id):
        rows = self.db.execute("""
            SELECT p.payload FROM papers p JOIN memberships m ON p.inspire_id=m.paper_id
            WHERE m.bibliography_id=? ORDER BY p.rowid
        """, (bibliography_id,))
        return [self._decode(row) for row in rows]

    def find_doi(self, value):
        row = self.db.execute("SELECT p.payload FROM papers p JOIN dois d ON p.inspire_id=d.paper_id WHERE d.doi=?",
                              (normalize_doi(value),)).fetchone()
        return self._decode(row) if row else None

    def _cache_paper(self, paper):
        row = self.db.execute("SELECT payload FROM papers WHERE inspire_id=?", (paper.inspire_id,)).fetchone()
        if row:
            old = self._decode(row)
            paper = replace(paper, authors=paper.authors or old.authors, year=paper.year or old.year,
                            journal=paper.journal or old.journal, abstract=paper.abstract or old.abstract,
                            dois=tuple(sorted(set(paper.dois) | set(old.dois))),
                            metadata={**old.metadata, **paper.metadata}, enrichments={**old.enrichments, **paper.enrichments})
        payload = asdict(paper)
        payload.pop("enrichments")
        self.db.execute("INSERT INTO papers VALUES (?, ?) ON CONFLICT(inspire_id) DO UPDATE SET payload=excluded.payload",
                        (paper.inspire_id, json.dumps(payload, ensure_ascii=False)))
        for provider, snapshot in paper.enrichments.items():
            self.db.execute("INSERT INTO paper_enrichments VALUES (?, ?, ?) ON CONFLICT(paper_id, provider) DO UPDATE SET payload=excluded.payload",
                            (paper.inspire_id, provider, json.dumps(snapshot, ensure_ascii=False)))
        for doi in paper.dois:
            normalized = normalize_doi(doi)
            owner = self.db.execute("SELECT paper_id FROM dois WHERE doi=?", (normalized,)).fetchone()
            if owner and owner[0] != paper.inspire_id:
                raise ValueError("El DOI ya está asociado a otro registro INSPIRE en la biblioteca local.")
            self.db.execute("INSERT OR IGNORE INTO dois VALUES (?, ?)", (normalized, paper.inspire_id))

    def add_paper(self, bibliography_id, paper):
        with self.db:
            self._require_bibliography(bibliography_id)
            self._cache_paper(paper)
            return self._copy([paper.inspire_id], bibliography_id)

    def save_enrichment(self, bibliography_id, paper_id, snapshot):
        with self.db:
            self._require_bibliography(bibliography_id)
            paper = self.graph_data(bibliography_id)[0].get(paper_id)
            if paper is None:
                raise ValueError("El artículo ya no pertenece a este mapa.")
            if snapshot.get("status") == "ok" and snapshot.get("doi") not in paper.dois:
                raise ValueError("El DOI de las palabras externas no coincide con el artículo.")
            self.db.execute("INSERT INTO paper_enrichments VALUES (?, 'openalex', ?) ON CONFLICT(paper_id, provider) DO UPDATE SET payload=excluded.payload",
                            (paper_id, json.dumps(snapshot, ensure_ascii=False)))

    def _copy(self, paper_ids, target):
        self._require_bibliography(target)
        count = 0
        for paper_id in dict.fromkeys(paper_ids):
            if not self.db.execute("SELECT 1 FROM papers WHERE inspire_id=?", (paper_id,)).fetchone():
                raise ValueError("Uno de los artículos seleccionados ya no existe.")
            count += self.db.execute("INSERT OR IGNORE INTO memberships VALUES (?, ?)", (target, paper_id)).rowcount
        return count

    def copy_papers(self, paper_ids, target):
        with self.db:
            return self._copy(paper_ids, target)

    def remove_papers(self, bibliography_id, paper_ids):
        with self.db:
            self.db.executemany("DELETE FROM memberships WHERE bibliography_id=? AND paper_id=?",
                                ((bibliography_id, paper_id) for paper_id in paper_ids))
        return True

    def merge_bibliographies(self, name, source_ids):
        source_ids = list(dict.fromkeys(source_ids))
        if len(source_ids) < 2:
            raise ValueError("Selecciona al menos dos bibliografías para unir.")
        with self.db:
            paper_ids = []
            for source_id in source_ids:
                self._require_bibliography(source_id)
                paper_ids.extend(p.inspire_id for p in self.papers(source_id))
            target = self._create(name)
            self._copy(paper_ids, target)
        return target

    def graph_data(self, bibliography_id):
        rows = self.db.execute("""
            SELECT p.payload FROM papers p WHERE p.inspire_id IN (
                SELECT paper_id FROM memberships WHERE bibliography_id=?
                UNION SELECT paper_id FROM graph_nodes WHERE bibliography_id=?
            ) ORDER BY p.rowid
        """, (bibliography_id, bibliography_id))
        papers = {paper.inspire_id: paper for paper in map(self._decode, rows)}
        edges = {(row[0], row[1]) for row in self.db.execute("""
            SELECT e.source, e.target FROM citation_edges e
            WHERE e.source IN (SELECT paper_id FROM memberships WHERE bibliography_id=?
                               UNION SELECT paper_id FROM graph_nodes WHERE bibliography_id=?)
              AND e.target IN (SELECT paper_id FROM memberships WHERE bibliography_id=?
                               UNION SELECT paper_id FROM graph_nodes WHERE bibliography_id=?)
        """, (bibliography_id,) * 4)}
        # DOI imports already carry references. Show those links between known nodes offline.
        for paper in papers.values():
            for reference in paper.metadata.get("references", []):
                target = reference.get("record", {}).get("$ref", "").rstrip("/").rsplit("/", 1)[-1]
                if target in papers and target != paper.inspire_id:
                    edges.add((paper.inspire_id, target))
        return papers, edges

    def expansion_state(self, bibliography_id, paper_id, direction):
        row = self.db.execute("SELECT next_page, total FROM expansions WHERE bibliography_id=? AND paper_id=? AND direction=?",
                              (bibliography_id, paper_id, direction)).fetchone()
        return dict(row) if row else {"next_page": 1, "total": None}

    def save_expansion(self, bibliography_id, paper_id, direction, page_number, page):
        if direction not in ("references", "citations"):
            raise ValueError("Dirección de citas no válida.")
        with self.db:
            self._require_bibliography(bibliography_id)
            papers, _ = self.graph_data(bibliography_id)
            if paper_id not in papers:
                raise ValueError("El artículo de origen ya no está en este mapa.")
            if self.expansion_state(bibliography_id, paper_id, direction)["next_page"] != page_number:
                raise ValueError("Esta página ya se cargó o no corresponde al siguiente paso.")
            self.db.execute("INSERT OR IGNORE INTO graph_nodes VALUES (?, ?)", (bibliography_id, paper_id))
            for paper in page.papers:
                self._cache_paper(paper)
                self.db.execute("INSERT OR IGNORE INTO graph_nodes VALUES (?, ?)", (bibliography_id, paper.inspire_id))
                if paper.inspire_id != paper_id:
                    edge = (paper_id, paper.inspire_id) if direction == "references" else (paper.inspire_id, paper_id)
                    self.db.execute("INSERT OR IGNORE INTO citation_edges VALUES (?, ?)", edge)
            self.db.execute("""
                INSERT INTO expansions VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(bibliography_id, paper_id, direction)
                DO UPDATE SET next_page=excluded.next_page, total=excluded.total
            """, (bibliography_id, paper_id, direction, page.next_page, page.total))
