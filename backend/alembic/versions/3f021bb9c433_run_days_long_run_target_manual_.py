"""run days, long run target, manual activities, calendar token

Revision ID: 3f021bb9c433
Revises: d46cbb5afd19
Create Date: 2026-11-27 20:17:26.563448

"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy import orm

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '3f021bb9c433'
down_revision: str | Sequence[str] | None = 'd46cbb5afd19'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The old day-template logic (app/engine/planner.py, before this migration), reproduced
# here so existing saved plans get an equivalent run_days list instead of losing their
# schedule shape on upgrade.
_OLD_DAY_TEMPLATES = {3: [1, 3, 6], 4: [0, 2, 4, 6], 5: [0, 1, 3, 4, 6], 6: [0, 1, 3, 4, 5, 6]}


def _old_slots(days: int, long_run_day: int) -> list[int]:
    shift = long_run_day - 6
    return sorted((d + shift) % 7 for d in _OLD_DAY_TEMPLATES[days])


def upgrade() -> None:
    bind = op.get_bind()
    session = orm.Session(bind=bind)

    op.add_column('activities', sa.Column('source', sa.String(length=10), nullable=True))
    op.alter_column('activities', 'strava_id', existing_type=sa.BIGINT(), nullable=True)
    session.execute(sa.text("UPDATE activities SET source = 'strava' WHERE source IS NULL"))
    session.commit()
    op.alter_column('activities', 'source', existing_type=sa.String(length=10), nullable=False)

    op.add_column('plans', sa.Column('run_days', sa.JSON(), nullable=True))
    op.add_column('plans', sa.Column('long_run_target_m', sa.Float(), nullable=True))

    plans_table = sa.table(
        'plans',
        sa.column('id', sa.Integer),
        sa.column('days_per_week', sa.Integer),
        sa.column('long_run_day', sa.Integer),
        sa.column('run_days', sa.JSON),
    )
    for plan_id, days_per_week, long_run_day in session.execute(
        sa.select(plans_table.c.id, plans_table.c.days_per_week, plans_table.c.long_run_day)
    ):
        run_days = _old_slots(days_per_week, long_run_day)
        session.execute(
            plans_table.update().where(plans_table.c.id == plan_id).values(run_days=run_days)
        )
    session.commit()

    op.alter_column('plans', 'run_days', existing_type=sa.JSON(), nullable=False)
    op.drop_column('plans', 'days_per_week')
    op.drop_column('plans', 'long_run_day')

    op.add_column('users', sa.Column('calendar_token', sa.String(length=64), nullable=True))
    op.create_unique_constraint('uq_users_calendar_token', 'users', ['calendar_token'])


def downgrade() -> None:
    op.drop_constraint('uq_users_calendar_token', 'users', type_='unique')
    op.drop_column('users', 'calendar_token')

    op.add_column('plans', sa.Column('long_run_day', sa.INTEGER(), nullable=True))
    op.add_column('plans', sa.Column('days_per_week', sa.INTEGER(), nullable=True))

    bind = op.get_bind()
    session = orm.Session(bind=bind)
    plans_table = sa.table(
        'plans',
        sa.column('id', sa.Integer),
        sa.column('days_per_week', sa.Integer),
        sa.column('long_run_day', sa.Integer),
        sa.column('run_days', sa.JSON),
    )
    for plan_id, run_days in session.execute(sa.select(plans_table.c.id, plans_table.c.run_days)):
        days = sorted(run_days)
        session.execute(
            plans_table.update()
            .where(plans_table.c.id == plan_id)
            .values(days_per_week=len(days), long_run_day=days[-1])
        )
    session.commit()

    op.alter_column('plans', 'days_per_week', existing_type=sa.INTEGER(), nullable=False)
    op.alter_column('plans', 'long_run_day', existing_type=sa.INTEGER(), nullable=False)
    op.drop_column('plans', 'long_run_target_m')
    op.drop_column('plans', 'run_days')

    op.alter_column('activities', 'strava_id', existing_type=sa.BIGINT(), nullable=False)
    op.drop_column('activities', 'source')
