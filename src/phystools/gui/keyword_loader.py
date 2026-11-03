"""Cancelable, paced keyword loading. Only the Tk thread writes to SQLite."""
from queue import Empty, Queue
from datetime import datetime, timezone
import sqlite3
from threading import Event, Thread


class KeywordLoader:
    def __init__(self, root, store, inspire, openalex, on_changed, on_progress, on_done):
        self.root, self.store = root, store
        self.clients = {"inspire": inspire, "openalex": openalex}
        self.on_changed, self.on_progress, self.on_done = on_changed, on_progress, on_done
        self.results = Queue()
        self.busy = False
        self.closed = False
        self.stop = Event()
        self.stats = {}
        self.poll_job = root.after(100, self._poll)

    def start(self, bibliography_id, papers, providers=("inspire", "openalex"), force=False):
        if self.busy:
            return False
        tasks = []
        cached = 0
        for paper in papers.values():
            for provider in providers:
                if provider not in self.clients:
                    raise ValueError("Proveedor de palabras clave no válido.")
                snapshot = paper.enrichments.get(provider, {})
                known = "keywords" in paper.metadata if provider == "inspire" else (
                    snapshot.get("status") == "ok" and snapshot.get("doi") in paper.dois
                    or snapshot.get("status") == "no_doi" and not paper.dois
                    or snapshot.get("status") in ("not_found", "doi_mismatch") and snapshot.get("dois") == list(paper.dois))
                if known and not force:
                    cached += 1
                else:
                    tasks.append((provider, paper))
        self.stats = {"total": len(tasks), "done": 0, "saved": 0, "without_data": 0,
                      "errors": [], "cached": cached, "canceled": False, "skipped": 0}
        self.busy = True
        self.stop.clear()
        self.on_progress(f"Cargando palabras: 0/{len(tasks)} consultas · {cached} fichas reutilizadas.")

        def fetch():
            blocked = set()
            for provider, paper in tasks:
                if self.stop.is_set():
                    break
                if provider in blocked:
                    self.results.put(("skipped",))
                    continue
                try:
                    client = self.clients[provider]
                    result = client.fetch_keywords(paper.inspire_id) if provider == "inspire" else client.fetch_paper(paper)
                except Exception as exc:
                    result = exc
                    if getattr(exc, "stop_batch", False):
                        blocked.add(provider)
                self.results.put(("result", bibliography_id, paper.inspire_id, provider, result))
                if self.stop.wait(.4):
                    break
            self.results.put(("done",))

        Thread(target=fetch, daemon=True).start()
        return True

    def _poll(self):
        if self.closed:
            return
        changed = False
        for _ in range(20):
            try:
                event = self.results.get_nowait()
            except Empty:
                break
            if event[0] == "done":
                self.busy = False
                self.stats["canceled"] = self.stop.is_set()
                self.on_changed()
                self.on_done(dict(self.stats))
                changed = False
                break
            if event[0] == "skipped":
                self.stats["done"] += 1
                self.stats["skipped"] += 1
                continue
            _, bibliography_id, paper_id, provider, result = event
            self.stats["done"] += 1
            try:
                if isinstance(result, Exception):
                    raise result
                if provider == "inspire":
                    self.store.refresh_metadata(bibliography_id, paper_id, result)
                    has_data = bool(result.metadata.get("keywords"))
                else:
                    self.store.save_enrichment(bibliography_id, paper_id, result)
                    has_data = result.get("status") == "ok" and bool(result.get("keywords") or result.get("primary_topic"))
                self.stats["saved"] += 1
                self.stats["without_data"] += not has_data
                changed = True
            except Exception as exc:
                self.stats["errors"].append(f"{provider}: {exc}")
                if provider == "openalex" and getattr(exc, "kind", None) == "doi_mismatch":
                    try:
                        self.store.save_enrichment(bibliography_id, paper_id, {
                            "status": "doi_mismatch", "dois": exc.expected_dois, "received_doi": exc.received_doi,
                            "fetched_at": datetime.now(timezone.utc).isoformat(), "keywords": [], "topics": [], "primary_topic": None})
                        changed = True
                    except (ValueError, sqlite3.Error) as save_error:
                        self.stats["errors"].append(str(save_error))
            self.on_progress(f"Cargando palabras: {self.stats['done']}/{self.stats['total']} · "
                             f"{self.stats['saved']} guardadas · {len(self.stats['errors'])} errores.")
        if changed and self.stats["done"] % 10 == 0:
            self.on_changed()
        self.poll_job = self.root.after(100, self._poll)

    def cancel(self):
        self.stop.set()
        self.on_progress("Cancelando tras la consulta actual; se conservan los resultados guardados.")

    def close(self):
        self.closed = True
        self.stop.set()
        self.root.after_cancel(self.poll_job)
