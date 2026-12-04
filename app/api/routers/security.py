"""Journal de sécurité : derniers blocages des garde-fous."""

from fastapi import APIRouter

from app.api.deps import Auth
from app.services import guard

router = APIRouter(tags=["sécurité"], dependencies=[Auth])


@router.get("/security/events")
def security_events(limit: int = 20) -> list[dict[str, str]]:
    """Derniers blocages détectés (les contenus écartés n'y sont jamais recopiés)."""
    return guard.read_events(max(1, min(limit, 200)))
