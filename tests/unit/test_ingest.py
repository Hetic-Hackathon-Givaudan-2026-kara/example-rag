from app.core.config import ROOT_DIR
from app.services.ingest_service import load_corpus


def test_corpus_has_unique_ids_and_every_document_type() -> None:
    chunks = load_corpus(ROOT_DIR / "data", 1200)
    assert len({c["id"] for c in chunks}) == len(chunks)
    assert {c["doc_type"] for c in chunks} == {"fiche_produit", "guide", "reglementation", "commande"}
