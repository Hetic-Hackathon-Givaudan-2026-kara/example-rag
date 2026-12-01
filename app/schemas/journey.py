"""Schémas du parcours client : critères et proximité sémantique."""

from pydantic import BaseModel, Field


class CriteriaRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000,
                      examples=["Un arôme vanille naturel pour une boisson protéinée en poudre"])
    families: list[str] = Field(..., description="Familles connues du catalogue")
    applications: list[str] = Field(..., description="Applications connues du catalogue")


class CriteriaResponse(BaseModel):
    family: str | None = None
    format: str | None = None
    natural: bool | None = None
    application: str | None = None
    custom: bool = False


class SimilarityRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    codes: list[str] = Field(..., max_length=200, description="Codes des fiches à comparer")
