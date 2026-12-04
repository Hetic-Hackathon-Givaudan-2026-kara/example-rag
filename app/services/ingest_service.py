"""Découpage du corpus de data/ et indexation.

- catalogue_aromes.jsonl : une fiche produit = un passage ;
- fichiers .md : un passage par section « ## », redécoupé si trop long.
"""

import json
import re
from pathlib import Path
from typing import Any

from app.clients.protocols import LLMClient
from app.repositories.knowledge_repository import KnowledgeRepository
from app.services import guard

MARKDOWN_DOCS = {
    "guides_application.md": "guide",
    "reglementation.md": "reglementation",
    "commande_echantillons.md": "commande",
}


def load_fiches(data_dir: Path) -> list[dict[str, Any]]:
    chunks = []
    path = data_dir / "catalogue_aromes.jsonl"
    for line in path.read_text(encoding="utf-8").splitlines():
        fiche = json.loads(line)
        metadata = {k: v for k, v in fiche.items() if k not in ("texte", "id", "type")}
        chunks.append({
            "id": f"fiche:{fiche['ref_code']}",
            "doc_type": "fiche_produit",
            "source": path.name,
            "section": fiche["nom"],
            "ref_code": fiche["ref_code"],
            "content": fiche["texte"],
            "metadata": metadata,
        })
    return chunks


def split_paragraphs(text: str, chunk_size: int) -> list[str]:
    parts: list[str] = []
    current = ""
    for paragraph in re.split(r"\n\s*\n", text):
        if current and len(current) + len(paragraph) > chunk_size:
            parts.append(current.strip())
            current = ""
        current += paragraph + "\n\n"
    if current.strip():
        parts.append(current.strip())
    return parts


def load_markdown(data_dir: Path, filename: str, doc_type: str, chunk_size: int) -> list[dict[str, Any]]:
    text = (data_dir / filename).read_text(encoding="utf-8")
    title = text.splitlines()[0].lstrip("# ").strip()
    chunks = []
    for index, block in enumerate(re.split(r"^## ", text, flags=re.MULTILINE)[1:]):
        section, _, body = block.partition("\n")
        for part_index, part in enumerate(split_paragraphs(body.strip(), chunk_size)):
            chunks.append({
                "id": f"{filename}#{index:02d}-{part_index}",
                "doc_type": doc_type,
                "source": filename,
                "section": section.strip(),
                "ref_code": None,
                "content": part,
                "metadata": {"document": title},
            })
    return chunks


def load_corpus(data_dir: Path, chunk_size: int) -> list[dict[str, Any]]:
    chunks = load_fiches(data_dir)
    for filename, doc_type in MARKDOWN_DOCS.items():
        chunks += load_markdown(data_dir, filename, doc_type, chunk_size)
    return chunks


def screen(
    chunks: list[dict[str, Any]], llm: LLMClient, approve: bool = False
) -> tuple[list[dict[str, Any]], list[str]]:
    """Ce qui a le droit d'entrer dans l'index. `approve` : geste humain, après relecture du corpus,
    qui rend toutes les sections actuelles accessibles à l'agent."""
    if approve:
        guard.save_approved(chunks)
    # Rien de non validé, de confidentiel ni d'impératif pour le modèle n'entre dans l'index
    return guard.screen_chunks(chunks, llm)


def ingest(chunks: list[dict[str, Any]], repo: KnowledgeRepository, llm: LLMClient) -> dict[str, int]:
    # Le titre de section aide la recherche : on l'ajoute au texte vectorisé
    vectors: list[list[float]] = []
    for start in range(0, len(chunks), 16):
        batch = chunks[start:start + 16]
        vectors += llm.embed_documents([f"{c['section']}\n{c['content']}" for c in batch])
    return repo.replace_corpus(chunks, vectors)
