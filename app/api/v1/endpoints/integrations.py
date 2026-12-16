import base64, hashlib, json
from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.dependencies.auth_deps import get_current_user
from app.api.dependencies.database_deps import get_db
from app.core.config import settings
from app.domain.entities.user import User
from app.infrastructure.persistence.postgres.models.organization_integration_model import OrganizationIntegrationModel

router = APIRouter(prefix="/integrations", tags=["Workspace integrations"])
PROVIDERS = {"github", "jira", "slack", "prometheus", "grafana", "openai", "smtp", "teams"}

def _cipher() -> Fernet:
    raw = settings.INTEGRATION_ENCRYPTION_KEY or settings.JWT_SECRET_KEY
    key = base64.urlsafe_b64encode(hashlib.sha256(raw.encode()).digest())
    return Fernet(key)

class IntegrationConfig(BaseModel):
    config: dict[str, str] = Field(min_length=1)
    enabled: bool = True

@router.get("")
async def list_integrations(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = await db.execute(select(OrganizationIntegrationModel).where(OrganizationIntegrationModel.org_id == user.org_id))
    configured = {row.provider: row.enabled for row in rows.scalars().all()}
    return [{"provider": provider, "configured": provider in configured, "enabled": configured.get(provider, False)} for provider in sorted(PROVIDERS)]

@router.put("/{provider}")
async def save_integration(provider: str, payload: IntegrationConfig, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if user.role.value != "ADMIN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Workspace administrator role required")
    if provider not in PROVIDERS:
        raise HTTPException(status_code=404, detail="Unsupported integration provider")
    if any(not key.strip() or len(value) > 10000 for key, value in payload.config.items()):
        raise HTTPException(status_code=422, detail="Invalid integration configuration")
    encrypted = _cipher().encrypt(json.dumps(payload.config).encode()).decode()
    result = await db.execute(select(OrganizationIntegrationModel).where(
        OrganizationIntegrationModel.org_id == user.org_id, OrganizationIntegrationModel.provider == provider
    ))
    row = result.scalar_one_or_none()
    if row is None:
        row = OrganizationIntegrationModel(org_id=user.org_id, provider=provider, encrypted_config=encrypted, enabled=payload.enabled)
        db.add(row)
    else:
        row.encrypted_config = encrypted
        row.enabled = payload.enabled
    await db.commit()
    return {"provider": provider, "configured": True, "enabled": row.enabled}
