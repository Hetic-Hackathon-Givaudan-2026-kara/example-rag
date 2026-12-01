"""Recommandations de POST /match."""

from pydantic import BaseModel, Field

from app.schemas.brief import LiveBrief
from app.schemas.rag import Source


class MatchRequest(BaseModel):
    brief: LiveBrief


class Recommendation(BaseModel):
    id: str = Field(description="ref_code de la référence")
    name: str
    justification: str
    price: str
    minimumVolume: str
    score: float
    details: str = Field("", description="Fiche technique complète, affichée par « Voir la fiche »")
    catalogId: int | None = Field(None, description="Identifiant catalog_items, pour demander un échantillon")
    packaging: str = Field("", description="Conditionnement proposé pour le volume du brief")
    quantityKg: int | None = Field(None, description="Quantité proposée pour la commande (kg)")
    overBudget: bool = Field(False, description="Prix indicatif au-dessus du prix cible du client")


class MatchResponse(BaseModel):
    recommendations: list[Recommendation]
    assistantMessage: str
    sources: list[Source]
