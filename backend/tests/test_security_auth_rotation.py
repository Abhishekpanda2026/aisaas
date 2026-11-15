import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import create_refresh_token, hash_token
from app.integrations.llm.exceptions import redact_secrets
from app.models.refresh_token_session import RefreshTokenSession
from app.models.user import User


def test_production_config_guardrails_and_dsn_redaction():
    """Production settings enforce DEBUG=False, strong JWT secret, and safe CORS; DSN passwords scrub cleanly."""
    with pytest.raises(ValueError, match="DEBUG must be False"):
        Settings(
            ENVIRONMENT="production",
            DEBUG=True,
            DATABASE_URL="postgresql+asyncpg://u:p@localhost:5432/db",
            JWT_SECRET_KEY="a" * 48,
            CORS_ORIGINS="https://app.example.com",
        )

    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(
            ENVIRONMENT="production",
            DEBUG=False,
            DATABASE_URL="postgresql+asyncpg://u:p@localhost:5432/db",
            JWT_SECRET_KEY="CHANGE-ME-short-placeholder",
            CORS_ORIGINS="https://app.example.com",
        )

    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(
            ENVIRONMENT="production",
            DEBUG=False,
            DATABASE_URL="postgresql+asyncpg://u:p@localhost:5432/db",
            JWT_SECRET_KEY="x" * 64,
            CORS_ORIGINS="*",
        )

    valid_prod = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        DATABASE_URL="postgresql+asyncpg://u:p@localhost:5432/db",
        JWT_SECRET_KEY="z" * 64,
        CORS_ORIGINS="https://crm.realty.in",
    )
    assert valid_prod.ENVIRONMENT == "production"
    assert valid_prod.DEBUG is False

    scrubbed = redact_secrets(
        "asyncpg error connecting to postgresql+asyncpg://postgres:MySecPwd%401@127.0.0.1:5432/prod_db"
    )
    assert "MySecPwd" not in scrubbed
    assert "postgres:[REDACTED]@127.0.0.1:5432/prod_db" in scrubbed


@pytest.mark.asyncio
async def test_refresh_session_hashed_storage_and_rotation(
    client: AsyncClient, db_session: AsyncSession
):
    """Refresh tokens are stored hashed server-side and rotated cleanly on each /refresh call."""
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "rotate_owner@sec.in",
            "password": "StrongPassword123!",
            "full_name": "Rotate Owner",
            "organisation_name": "Secure Homes Ltd",
        },
    )
    assert reg.status_code == 201
    t1 = reg.json()
    rt1 = t1["refresh_token"]
    at1 = t1["access_token"]

    # Existing access-token auth continues working
    me1 = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {at1}"}
    )
    assert me1.status_code == 200
    assert me1.json()["user"]["email"] == "rotate_owner@sec.in"

    # Server stores SHA-256 hash only, never raw JWT
    sessions = list(
        (await db_session.execute(select(RefreshTokenSession))).scalars().all()
    )
    assert len(sessions) == 1
    assert sessions[0].token_hash == hash_token(rt1)
    assert sessions[0].revoked_at is None
    family_id = sessions[0].family_id

    # Rotate rt1 -> rt2
    ref1 = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert ref1.status_code == 200
    t2 = ref1.json()
    rt2 = t2["refresh_token"]
    at2 = t2["access_token"]
    assert rt2 != rt1

    me2 = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {at2}"}
    )
    assert me2.status_code == 200

    db_session.expire_all()
    sessions_after = list(
        (
            await db_session.execute(
                select(RefreshTokenSession).order_by(
                    RefreshTokenSession.created_at.asc()
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(sessions_after) == 2
    old_sess, new_sess = sessions_after
    assert old_sess.revoked_reason == "rotated"
    assert old_sess.revoked_at is not None
    assert old_sess.replaced_by_id == new_sess.id
    assert new_sess.family_id == family_id
    assert new_sess.revoked_at is None


@pytest.mark.asyncio
async def test_refresh_token_replay_revokes_entire_family(client: AsyncClient):
    """Reusing an already-rotated refresh token fails with 401 and revokes the entire token family."""
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "replay_victim@sec.in",
            "password": "StrongPassword123!",
            "full_name": "Replay Victim",
            "organisation_name": "Victim Builders",
        },
    )
    assert reg.status_code == 201
    rt_fam1_v1 = reg.json()["refresh_token"]

    # Independent second login creates a separate token family
    login2 = await client.post(
        "/api/v1/auth/login",
        json={"email": "replay_victim@sec.in", "password": "StrongPassword123!"},
    )
    assert login2.status_code == 200
    rt_fam2 = login2.json()["refresh_token"]

    # Legitimately rotate family 1 twice: v1 -> v2 -> v3
    r_v2 = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": rt_fam1_v1}
    )
    assert r_v2.status_code == 200
    rt_fam1_v2 = r_v2.json()["refresh_token"]

    r_v3 = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": rt_fam1_v2}
    )
    assert r_v3.status_code == 200
    rt_fam1_v3 = r_v3.json()["refresh_token"]

    # Attacker replays already-rotated v1 -> MUST return 401 AND revoke family 1
    replay_resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": rt_fam1_v1}
    )
    assert replay_resp.status_code == 401

    # Child token v3 in the compromised family 1 must now also be rejected
    compromised_child = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": rt_fam1_v3}
    )
    assert compromised_child.status_code == 401

    # Independent family 2 remains unaffected
    fam2_ok = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": rt_fam2}
    )
    assert fam2_ok.status_code == 200


@pytest.mark.asyncio
async def test_logout_revokes_session_and_all_sessions(client: AsyncClient):
    """POST /auth/logout revokes the targeted family or all sessions without breaking access tokens."""
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "logout_user@sec.in",
            "password": "StrongPassword123!",
            "full_name": "Logout User",
            "organisation_name": "Logout Realty",
        },
    )
    assert reg.status_code == 201
    at1 = reg.json()["access_token"]
    rt1 = reg.json()["refresh_token"]

    login2 = await client.post(
        "/api/v1/auth/login",
        json={"email": "logout_user@sec.in", "password": "StrongPassword123!"},
    )
    rt2 = login2.json()["refresh_token"]

    login3 = await client.post(
        "/api/v1/auth/login",
        json={"email": "logout_user@sec.in", "password": "StrongPassword123!"},
    )
    rt3 = login3.json()["refresh_token"]

    # Logout session 1 only
    lo1 = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": rt1, "revoke_all_sessions": False},
    )
    assert lo1.status_code == 200

    # Session 1 cannot refresh; existing access token continues working; session 2 still refreshes
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    ).status_code == 401
    assert (
        await client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {at1}"}
        )
    ).status_code == 200

    ref2 = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt2})
    assert ref2.status_code == 200
    rt2_rotated = ref2.json()["refresh_token"]

    # Logout with revoke_all_sessions=True invalidates both rt2_rotated and rt3
    lo_all = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": rt2_rotated, "revoke_all_sessions": True},
    )
    assert lo_all.status_code == 200

    assert (
        await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": rt2_rotated}
        )
    ).status_code == 401
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": rt3})
    ).status_code == 401


@pytest.mark.asyncio
async def test_invalid_and_expired_token_handling(
    client: AsyncClient, db_session: AsyncSession
):
    """Reject wrong token types, forged JWTs, unknown sessions, expired sessions, and inactive users."""
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "invalid_tok@sec.in",
            "password": "StrongPassword123!",
            "full_name": "Invalid Token User",
            "organisation_name": "Token Guard Ltd",
        },
    )
    assert reg.status_code == 201
    access_token = reg.json()["access_token"]
    refresh_token = reg.json()["refresh_token"]

    # 1. Access token cannot be used on /refresh or /logout
    assert (
        await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": access_token}
        )
    ).status_code == 401
    assert (
        await client.post(
            "/api/v1/auth/logout", json={"refresh_token": access_token}
        )
    ).status_code == 401

    # 2. Refresh token cannot be used as Bearer access token on /me
    assert (
        await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {refresh_token}"},
        )
    ).status_code == 401

    # 3. Malformed / tampered JWT rejected cleanly
    assert (
        await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": "not.a.jwt"}
        )
    ).status_code == 401
    assert (
        await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer not.a.jwt"},
        )
    ).status_code == 401

    # 4. Signed refresh token whose jti does not exist in refresh_token_sessions rejected
    me = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"}
    )
    user_id = me.json()["user"]["id"]
    forged_untracked_rt = create_refresh_token(
        subject=user_id,
        jti=str(uuid.uuid4()),
        family_id=str(uuid.uuid4()),
    )
    assert (
        await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": forged_untracked_rt}
        )
    ).status_code == 401

    # 5. DB-expired refresh session rejected with 401
    sess = (
        await db_session.execute(
            select(RefreshTokenSession).where(
                RefreshTokenSession.token_hash == hash_token(refresh_token)
            )
        )
    ).scalar_one()
    sess.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.add(sess)
    await db_session.commit()

    assert (
        await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
        )
    ).status_code == 401

    # 6. Deactivated user cannot refresh a new login session
    sess.expires_at = datetime.now(timezone.utc) + timedelta(days=5)
    sess.revoked_at = None
    sess.revoked_reason = None
    db_session.add(sess)
    user = (
        await db_session.execute(
            select(User).where(User.id == uuid.UUID(user_id))
        )
    ).scalar_one()
    user.is_active = False
    db_session.add(user)
    await db_session.commit()

    assert (
        await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
        )
    ).status_code == 401
