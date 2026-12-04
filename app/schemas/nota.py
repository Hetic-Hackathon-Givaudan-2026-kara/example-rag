"""Schémas des routes Nota : compréhension, suggestion, synthèse."""

from typing import Any

from pydantic import BaseModel, Field


class VocabItem(BaseModel):
    id: str = Field(..., max_length=60)
    label: str = Field(..., max_length=120)


class UnderstandRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    lang: str | None = Field(None, max_length=5)
    vocab: dict[str, list[VocabItem]] = Field(..., description="Valeurs permises par critère")


class UnderstandResponse(BaseModel):
    slots: dict[str, Any] = Field(description="Critères retenus, valeurs prises dans le vocabulaire")
    evidence: dict[str, str] = Field(description="Mots de la demande qui justifient chaque critère")
    rejected: list[str] = Field(description="Critères proposés par le modèle mais non justifiés par le texte")
    model: str
    elapsed_ms: int


class SuggestRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=200)
    slot: str = Field(..., max_length=30)
    options: list[VocabItem] = Field(..., min_length=1, max_length=80)
    lang: str | None = Field(None, max_length=5)


class SuggestResponse(BaseModel):
    value: str | None = Field(description="Option la plus proche, ou null si aucune ne convient")
    confident: bool
    model: str


class SynthesisRequest(BaseModel):
    verbatim: str = Field(..., max_length=2000)
    lang: str | None = Field(None, max_length=5)
    understood: list[str] = Field(default_factory=list, max_length=30, description="Ce que le client a exprimé")
    missing: list[str] = Field(default_factory=list, max_length=30, description="Questions à poser au client")
    considered: list[str] = Field(default_factory=list, max_length=10, description="Références proches, non validées")
    note: str | None = Field(None, max_length=1000)


class SynthesisResponse(BaseModel):
    text: str
    model: str
