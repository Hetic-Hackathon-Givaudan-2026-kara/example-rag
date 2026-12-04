"""Repository PostgreSQL/pgvector : le seul module qui parle à la base."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.core.errors import DatabaseUnavailableError

EMBED_DIMENSIONS = 768

SCHEMA_SQL = f"""
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS knowledge_chunks (
  id TEXT PRIMARY KEY,
  doc_type TEXT NOT NULL,          -- fiche_produit | guide | reglementation | commande
  source TEXT NOT NULL,            -- fichier d'origine
  section TEXT NOT NULL,           -- titre de section ou nom du produit
  ref_code TEXT,                   -- renseigné pour les fiches produits
  content TEXT NOT NULL,
  metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb,
  embedding vector({EMBED_DIMENSIONS}) NOT NULL,
  embed_model TEXT NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS catalog_items (
  id SERIAL PRIMARY KEY,
  ref_code VARCHAR(50) UNIQUE NOT NULL,
  name VARCHAR(255) NOT NULL,
  category VARCHAR(50) NOT NULL,
  application_type VARCHAR(100) NOT NULL,
  sensory_notes TEXT NOT NULL,
  is_natural BOOLEAN DEFAULT true,
  embedding vector({EMBED_DIMENSIONS}),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


def to_vector(values: list[float]) -> str:
    return "[" + ",".join(f"{v:.7f}" for v in values) + "]"


class KnowledgeRepository:
    def __init__(self, database_url: str, embed_model: str) -> None:
        self._url = database_url
        self._embed_model = embed_model

    @contextmanager
    def _connect(self) -> Iterator[psycopg.Connection[dict[str, Any]]]:
        try:
            with psycopg.connect(self._url, row_factory=dict_row, autocommit=True) as conn:
                yield conn
        except psycopg.OperationalError as exc:
            raise DatabaseUnavailableError(f"PostgreSQL injoignable : {exc}") from exc
        except psycopg.errors.UndefinedTable as exc:
            raise DatabaseUnavailableError("Base vide : lancez d'abord `python -m scripts.ingest`.") from exc

    def chunk_counts(self) -> dict[str, int]:
        with self._connect() as conn:
            conn.execute(SCHEMA_SQL)
            rows = conn.execute("SELECT doc_type, count(*) AS n FROM knowledge_chunks GROUP BY doc_type").fetchall()
        return {r["doc_type"]: r["n"] for r in rows}

    def search(
        self,
        embedding: list[float],
        top_k: int,
        doc_types: list[str] | None = None,
        category: str | None = None,
        ref_codes: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Passages les plus proches de la requête (similarité cosinus, 1 = identique)."""
        vector = to_vector(embedding)
        clauses = ["embed_model = %s"]
        args: list[Any] = [self._embed_model]
        if doc_types:
            clauses.append("doc_type = ANY(%s)")
            args.append(doc_types)
        if category:
            clauses.append("metadata->>'categorie' = %s")
            args.append(category)
        if ref_codes is not None:
            clauses.append("ref_code = ANY(%s)")
            args.append(ref_codes)
        sql = f"""
            SELECT id, doc_type, source, section, ref_code, content, metadata,
                   1 - (embedding <=> %s::vector) AS score
              FROM knowledge_chunks
             WHERE {" AND ".join(clauses)}
             ORDER BY embedding <=> %s::vector
             LIMIT %s
        """
        with self._connect() as conn:
            rows = conn.execute(sql.encode(), [vector, *args, vector, top_k]).fetchall()
        for row in rows:
            row["score"] = round(float(row["score"]), 4)
        return rows

    def product_names(self) -> list[tuple[str, str]]:
        """(nom, ref_code) de chaque fiche produit."""
        with self._connect() as conn:
            rows = conn.execute("SELECT section, ref_code FROM knowledge_chunks WHERE doc_type = 'fiche_produit'")
            return [(r["section"], r["ref_code"]) for r in rows.fetchall()]

    def sheets(self, ref_codes: list[str]) -> list[dict[str, Any]]:
        """Fiches produits complètes, par ref_code (score 1 : citées par le client)."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, doc_type, source, section, ref_code, content, metadata, 1.0::float AS score "
                "FROM knowledge_chunks WHERE doc_type = 'fiche_produit' AND ref_code = ANY(%s)", [ref_codes])
            return rows.fetchall()

    def catalog_ids(self, ref_codes: list[str]) -> dict[str, int]:
        with self._connect() as conn:
            rows = conn.execute("SELECT ref_code, id FROM catalog_items WHERE ref_code = ANY(%s)", [ref_codes])
            return {r["ref_code"]: r["id"] for r in rows.fetchall()}

    def replace_corpus(self, chunks: list[dict[str, Any]], vectors: list[list[float]]) -> dict[str, int]:
        """Écrit le corpus (relançable sans doublons) et renvoie le nombre de passages par type."""
        pairs = list(zip(chunks, vectors, strict=True))
        with self._connect() as conn:
            conn.execute(SCHEMA_SQL)
            conn.execute("DELETE FROM knowledge_chunks WHERE NOT (id = ANY(%s))", [[c["id"] for c in chunks]])
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO knowledge_chunks
                      (id, doc_type, source, section, ref_code, content, metadata, embedding, embed_model)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s::vector, %s)
                    ON CONFLICT (id) DO UPDATE SET
                      doc_type = EXCLUDED.doc_type, source = EXCLUDED.source,
                      section = EXCLUDED.section, ref_code = EXCLUDED.ref_code,
                      content = EXCLUDED.content, metadata = EXCLUDED.metadata,
                      embedding = EXCLUDED.embedding, embed_model = EXCLUDED.embed_model,
                      updated_at = now()
                    """,
                    [
                        (c["id"], c["doc_type"], c["source"], c["section"], c["ref_code"],
                         c["content"], Jsonb(c["metadata"]), to_vector(v), self._embed_model)
                        for c, v in pairs
                    ],
                )
                # Catalogue : donne le catalogId des recommandations
                cur.executemany(
                    """
                    INSERT INTO catalog_items
                      (ref_code, name, category, application_type, sensory_notes, is_natural, embedding)
                    VALUES (%s, %s, %s, %s, %s, %s, %s::vector)
                    ON CONFLICT (ref_code) DO UPDATE SET
                      name = EXCLUDED.name, category = EXCLUDED.category,
                      application_type = EXCLUDED.application_type,
                      sensory_notes = EXCLUDED.sensory_notes, is_natural = EXCLUDED.is_natural,
                      embedding = EXCLUDED.embedding
                    """,
                    [
                        (c["ref_code"], c["section"], c["metadata"]["famille"],
                         c["metadata"].get("format_application", "Parfumerie fonctionnelle"),
                         c["metadata"].get("profil_sensoriel") or c["metadata"].get("profil_olfactif"),
                         bool(c["metadata"].get("naturel")), to_vector(v))
                        for c, v in pairs
                        if c["doc_type"] == "fiche_produit"
                    ],
                )
        return self.chunk_counts()
