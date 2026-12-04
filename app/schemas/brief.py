"""Brief du client : mêmes champs en entrée et en sortie."""

from pydantic import BaseModel, Field


class LiveBrief(BaseModel):
    application: str | None = None
    profil_olfactif: str | None = None
    volume: str | None = None
    prix_cible: str | None = None
    allergenes: str | None = None
    contraintes: str | None = None
    a_clarifier: str | None = Field(None, description="Contradiction à lever avant de recommander")


class BriefRequest(BaseModel):
    message: str = Field(
        ..., min_length=1, examples=["Je cherche un arôme vanille pour une boisson protéinée en poudre"]
    )
    brief: LiveBrief = LiveBrief(a_clarifier=None)
