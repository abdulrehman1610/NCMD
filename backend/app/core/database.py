"""Database engine, session management, and initial demo seed."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import inspect, text
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.config import settings

_connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=_connect_args)


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session


def serialize_model(instance: SQLModel) -> dict[str, object]:
    """Serialize a SQLModel instance across both Pydantic v1 and v2."""
    if hasattr(instance, "model_dump"):
        return instance.model_dump()
    return instance.dict()


def _sync_sqlite_columns() -> None:
    """Add any newly introduced nullable/defaulted columns on existing SQLite tables."""
    if not settings.database_url.startswith("sqlite"):
        return
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table in SQLModel.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            existing_cols = {col["name"] for col in inspector.get_columns(table.name)}
            for col in table.columns:
                if col.name in existing_cols:
                    continue
                col_type = col.type.compile(engine.dialect)
                default_clause = ""
                if col.default is not None and isinstance(col.default.arg, (str, int, float, bool)):
                    val = col.default.arg
                    if isinstance(val, bool):
                        default_clause = f" DEFAULT {1 if val else 0}"
                    elif isinstance(val, str):
                        default_clause = f" DEFAULT '{val}'"
                    else:
                        default_clause = f" DEFAULT {val}"
                conn.execute(
                    text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col_type}{default_clause}')
                )


def create_db_and_seed() -> None:
    """Create all relational tables and populate starter demo records if empty."""
    # Import models so SQLModel.metadata discovers every table definition.
    from app.core.security import get_password_hash
    from app.models import (  # noqa: F401
        Annotation,
        ApiKey,
        AuditLog,
        Dataset,
        DatasetItem,
        DatasetValidationRecord,
        Deployment,
        Evaluation,
        LabelSchema,
        Notification,
        Organization,
        OrganizationMember,
        Project,
        RefreshToken,
        RegisteredModel,
        RevokedAccessToken,
        RunMetric,
        TrainingLog,
        TrainingRun,
        User,
    )

    SQLModel.metadata.create_all(engine)
    _sync_sqlite_columns()

    with Session(engine) as session:
        demo_user = session.exec(select(User)).first()
        if not demo_user:
            demo_user = User(
                email="demo@visionstudio.ai",
                name="Demo User",
                hashed_password=get_password_hash("password123"),
                is_admin=True,
            )
            session.add(demo_user)
            session.commit()
            session.refresh(demo_user)

        default_org = session.exec(select(Organization)).first()
        if not default_org:
            default_org = Organization(
                name="Vision Studio Workspace",
                slug="vision-studio",
                owner_id=demo_user.id,
                plan_type="free",
            )
            session.add(default_org)
            session.commit()
            session.refresh(default_org)

            membership = OrganizationMember(
                organization_id=default_org.id,
                user_id=demo_user.id,
                role="owner",
            )
            session.add(membership)
            session.commit()

        if not session.exec(select(Project)).first():
            project = Project(
                organization_id=default_org.id,
                name="Defect Inspection",
                description="Manufacturing quality control project",
            )
            session.add(project)
            session.commit()
            session.refresh(project)

            dataset_1 = Dataset(project_id=project.id, name="train-set", source="local upload", items=240)
            dataset_2 = Dataset(project_id=project.id, name="val-set", source="cloud import", items=60)
            session.add_all([dataset_1, dataset_2])
            project.datasets = 2

            training_run = TrainingRun(
                project_id=project.id,
                name="baseline",
                framework="PyTorch",
                model="ResNet50",
                status="completed",
            )
            session.add(training_run)
            project.training_runs = 1

            evaluation = Evaluation(project_id=project.id, metric="mAP", score=0.87)
            session.add(evaluation)

            deployment = Deployment(
                project_id=project.id,
                name="defect-api",
                environment="staging",
                status="active",
            )
            session.add(deployment)

            session.add(project)
            session.commit()
