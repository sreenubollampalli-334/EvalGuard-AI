"""RefreshToken repository supporting atomic rotation and family revocation."""

from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.refresh_token import RefreshToken


class RefreshTokenRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        *,
        user_id: str,
        token_hash: str,
        token_family_id: str,
        expires_at: datetime,
    ) -> RefreshToken:
        record = RefreshToken(
            user_id=user_id,
            token_hash=token_hash,
            token_family_id=token_family_id,
            expires_at=expires_at,
        )
        self.db.add(record)
        self.db.flush()
        return record

    def get_by_hash_for_update(self, token_hash: str) -> RefreshToken | None:
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
        return self.db.execute(stmt).scalar_one_or_none()

    def revoke_token(
        self,
        token: RefreshToken,
        *,
        revoked_at: datetime,
        replaced_by_token_id: str | None = None,
    ) -> None:
        token.revoked_at = revoked_at
        if replaced_by_token_id is not None:
            token.replaced_by_token_id = replaced_by_token_id
        self.db.flush()

    def revoke_family(self, token_family_id: str, *, revoked_at: datetime) -> int:
        stmt = (
            update(RefreshToken)
            .where(
                RefreshToken.token_family_id == token_family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
        result = self.db.execute(stmt)
        self.db.flush()
        return int(result.rowcount or 0)
