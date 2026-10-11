"""Model Registry manager for Phase 9 Production MLOps.

Enforces lifecycle state machine, single-active-champion constraint,
audit event logging, and bundle provenance tracking.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.database import SessionLocal, check_database_health
from backend.models import ModelLifecycleEvent, ModelRegistry
from src.mlops.bundle import ModelBundle, ModelIntegrityError

logger = logging.getLogger(__name__)


class RegistryError(Exception):
    """Base exception for Model Registry errors."""
    pass


class ModelNotFoundError(RegistryError):
    """Raised when a requested bundle is not found in the registry."""
    pass


class InvalidStateTransitionError(RegistryError):
    """Raised when an illegal model lifecycle state transition is requested."""
    pass


class ModelRegistryManager:
    """Authoritative manager for model registration, promotion, demotion, and rollback."""

    def __init__(self, db: Optional[Session] = None):
        self._db = db

    def _get_session(self) -> Session:
        if self._db is not None:
            return self._db
        return SessionLocal()

    def register_candidate(
        self,
        bundle: ModelBundle,
        registered_by: str = "system",
        db: Optional[Session] = None,
    ) -> ModelRegistry:
        """Register a validated candidate model bundle into the registry."""
        session = db or self._get_session()
        close_session = (db is None and self._db is None)

        try:
            # Check if bundle_id is already registered
            existing = session.query(ModelRegistry).filter_by(bundle_id=bundle.bundle_id).first()
            if existing:
                logger.info(f"Bundle {bundle.bundle_id} is already registered.")
                return existing

            manifest = bundle.manifest
            vm = manifest.get("version_metadata", {})

            m_ver = manifest.get("model_version") or vm.get("model_version", "1.0.0")
            c_ver = manifest.get("calibration_version") or vm.get("calibration_version", "1.0.0")
            f_ver = manifest.get("feature_pipeline_version") or vm.get("feature_pipeline_version", "1.0.0")
            p_ver = manifest.get("policy_version") or vm.get("policy_version", "1.0.0")

            entry = ModelRegistry(
                bundle_id=bundle.bundle_id,
                bundle_path=str(bundle.bundle_dir.resolve()),
                bundle_hash=bundle.bundle_hash,
                status="candidate",
                is_active_champion=False,
                model_version=m_ver,
                calibration_version=c_ver,
                feature_pipeline_version=f_ver,
                policy_version=p_ver,
                registered_at=datetime.now(timezone.utc),
                registered_by=registered_by,
                manifest_metadata=manifest,
            )
            session.add(entry)
            session.flush()

            event = ModelLifecycleEvent(
                bundle_id=bundle.bundle_id,
                event_type="registered",
                timestamp=datetime.now(timezone.utc),
                actor=registered_by,
                details={"bundle_hash": bundle.bundle_hash, "path": str(bundle.bundle_dir)},
            )
            session.add(event)
            session.commit()
            session.refresh(entry)
            logger.info(f"Candidate bundle {bundle.bundle_id} successfully registered.")
            return entry
        except Exception:
            session.rollback()
            raise
        finally:
            if close_session:
                session.close()

    def get_champion(self, db: Optional[Session] = None) -> Optional[ModelRegistry]:
        """Retrieve the currently active champion record from the registry."""
        session = db or self._get_session()
        close_session = (db is None and self._db is None)
        try:
            return session.query(ModelRegistry).filter_by(is_active_champion=True).first()
        finally:
            if close_session:
                session.close()

    def get_bundle_record(self, bundle_id: str, db: Optional[Session] = None) -> Optional[ModelRegistry]:
        """Retrieve a bundle record by its bundle_id."""
        session = db or self._get_session()
        close_session = (db is None and self._db is None)
        try:
            return session.query(ModelRegistry).filter_by(bundle_id=bundle_id).first()
        finally:
            if close_session:
                session.close()

    def list_models(
        self,
        status: Optional[str] = None,
        db: Optional[Session] = None,
    ) -> list[ModelRegistry]:
        """List all registered model records, optionally filtered by status."""
        session = db or self._get_session()
        close_session = (db is None and self._db is None)
        try:
            query = session.query(ModelRegistry)
            if status:
                query = query.filter_by(status=status)
            return query.order_by(desc(ModelRegistry.registered_at)).all()
        finally:
            if close_session:
                session.close()

    def get_lifecycle_history(
        self,
        bundle_id: str,
        db: Optional[Session] = None,
    ) -> list[ModelLifecycleEvent]:
        """Return immutable audit history of lifecycle events for a given bundle."""
        session = db or self._get_session()
        close_session = (db is None and self._db is None)
        try:
            return (
                session.query(ModelLifecycleEvent)
                .filter_by(bundle_id=bundle_id)
                .order_by(desc(ModelLifecycleEvent.timestamp))
                .all()
            )
        finally:
            if close_session:
                session.close()

    def promote_to_champion(
        self,
        bundle_id: str,
        reason: str,
        actor: str = "system",
        gate_results: Optional[dict[str, Any]] = None,
        db: Optional[Session] = None,
    ) -> ModelRegistry:
        """Promote a registered bundle to active champion, atomically demoting previous champion."""
        session = db or self._get_session()
        close_session = (db is None and self._db is None)

        try:
            candidate = session.query(ModelRegistry).filter_by(bundle_id=bundle_id).first()
            if not candidate:
                raise ModelNotFoundError(f"Bundle '{bundle_id}' not found in registry.")

            if candidate.is_active_champion:
                logger.info(f"Bundle '{bundle_id}' is already the active champion.")
                return candidate

            # Verify bundle filesystem integrity before promoting
            bundle_dir = Path(candidate.bundle_path)
            bundle = ModelBundle.load(bundle_dir)
            if bundle.bundle_hash != candidate.bundle_hash:
                raise ModelIntegrityError(
                    f"Bundle integrity mismatch on promotion: registry={candidate.bundle_hash}, disk={bundle.bundle_hash}"
                )

            now = datetime.now(timezone.utc)

            # Demote currently active champion if one exists
            current_champion = session.query(ModelRegistry).filter_by(is_active_champion=True).first()
            if current_champion:
                current_champion.is_active_champion = False
                current_champion.status = "archived"
                current_champion.archived_at = now

                demote_event = ModelLifecycleEvent(
                    bundle_id=current_champion.bundle_id,
                    event_type="demoted",
                    timestamp=now,
                    actor=actor,
                    details={"superseded_by": bundle_id, "reason": reason},
                )
                session.add(demote_event)
                session.flush()
                logger.info(f"Demoted previous champion '{current_champion.bundle_id}' to archived.")

            # Promote candidate
            candidate.is_active_champion = True
            candidate.status = "champion"
            candidate.promoted_at = now
            candidate.promotion_reason = reason
            candidate.gate_evaluation_results = gate_results

            promote_event = ModelLifecycleEvent(
                bundle_id=candidate.bundle_id,
                event_type="promoted_champion",
                timestamp=now,
                actor=actor,
                details={"reason": reason, "gate_evaluation": gate_results},
            )
            session.add(promote_event)
            session.commit()
            session.refresh(candidate)
            logger.info(f"Successfully promoted '{bundle_id}' to active champion.")
            return candidate
        except Exception:
            session.rollback()
            raise
        finally:
            if close_session:
                session.close()

    def rollback_champion(
        self,
        target_bundle_id: Optional[str] = None,
        reason: str = "Emergency automated rollback",
        actor: str = "system",
        db: Optional[Session] = None,
    ) -> ModelRegistry:
        """Rollback from current champion to a designated or previous champion."""
        session = db or self._get_session()
        close_session = (db is None and self._db is None)

        try:
            current_champion = session.query(ModelRegistry).filter_by(is_active_champion=True).first()
            if not current_champion:
                raise InvalidStateTransitionError("Cannot rollback: No active champion exists.")

            now = datetime.now(timezone.utc)

            # Determine target rollback candidate
            if target_bundle_id:
                target = session.query(ModelRegistry).filter_by(bundle_id=target_bundle_id).first()
                if not target:
                    raise ModelNotFoundError(f"Target rollback bundle '{target_bundle_id}' not found.")
            else:
                # Find the most recently promoted model before current
                target = (
                    session.query(ModelRegistry)
                    .filter(
                        ModelRegistry.bundle_id != current_champion.bundle_id,
                        ModelRegistry.status.in_(["archived", "champion"]),
                        ModelRegistry.promoted_at.isnot(None),
                    )
                    .order_by(desc(ModelRegistry.promoted_at))
                    .first()
                )
                if not target:
                    raise ModelNotFoundError("No previous champion available in registry for automatic rollback.")

            # Verify target bundle exists and is uncorrupted
            target_bundle = ModelBundle.load(Path(target.bundle_path))
            if target_bundle.bundle_hash != target.bundle_hash:
                raise ModelIntegrityError(
                    f"Rollback target bundle '{target.bundle_id}' failed integrity check."
                )

            # Demote current champion with rollback reason
            current_champion.is_active_champion = False
            current_champion.status = "rolled_back"
            current_champion.archived_at = now
            current_champion.rollback_reason = reason

            rollback_event = ModelLifecycleEvent(
                bundle_id=current_champion.bundle_id,
                event_type="rolled_back",
                timestamp=now,
                actor=actor,
                details={"rolled_back_to": target.bundle_id, "reason": reason},
            )
            session.add(rollback_event)
            session.flush()

            # Reactivate target
            target.is_active_champion = True
            target.status = "champion"
            target.promoted_at = now
            target.promotion_reason = f"Rolled back from {current_champion.bundle_id}: {reason}"

            target_promote_event = ModelLifecycleEvent(
                bundle_id=target.bundle_id,
                event_type="promoted_champion",
                timestamp=now,
                actor=actor,
                details={"restored_via_rollback_from": current_champion.bundle_id},
            )
            session.add(target_promote_event)

            session.commit()
            session.refresh(target)
            logger.info(f"Successfully rolled back from '{current_champion.bundle_id}' to '{target.bundle_id}'.")
            return target
        except Exception:
            session.rollback()
            raise
        finally:
            if close_session:
                session.close()


def resolve_active_champion_bundle(
    db: Optional[Session] = None,
    default_bundle_dir: Optional[Path] = None,
) -> ModelBundle:
    """Resolve and load the verified active champion bundle.

    If database is available, queries ModelRegistry for the active champion.
    If database is unavailable or empty, falls back to default_bundle_dir or models/bundles/champion-v1.0.0.
    """
    # An explicitly configured serving bundle wins, so readiness reports the model that actually serves.
    from src.predict import configured_champion_dir

    configured = configured_champion_dir()
    if configured is not None:
        return ModelBundle.load(configured)

    if default_bundle_dir is None:
        default_bundle_dir = Path(__file__).resolve().parent.parent.parent / "models" / "bundles" / "champion-v1.0.0"

    # Attempt database lookup if connection is healthy
    if check_database_health() or db is not None:
        try:
            manager = ModelRegistryManager(db=db)
            champ_record = manager.get_champion()
            if champ_record:
                bundle_path = Path(champ_record.bundle_path)
                bundle = ModelBundle.load(bundle_path)
                if bundle.bundle_hash != champ_record.bundle_hash:
                    raise ModelIntegrityError(
                        f"Active champion bundle hash mismatch: registry={champ_record.bundle_hash}, disk={bundle.bundle_hash}"
                    )
                return bundle
        except Exception as e:
            logger.warning(f"Could not resolve champion from database registry: {e}. Falling back to filesystem.")

    # Filesystem fallback
    if default_bundle_dir.exists():
        return ModelBundle.load(default_bundle_dir)

    raise FileNotFoundError(f"No champion bundle found at {default_bundle_dir} and database lookup failed.")
