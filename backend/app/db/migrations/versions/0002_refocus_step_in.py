"""allow the refocus step-in"""
from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

OLD = "'approve', 'warn', 'force_replan', 'cut_budget', 'rollback_retry', 'pause_for_human', 'terminate'"


def upgrade():
    op.drop_constraint('ck_type', 'interventions', type_='check')
    op.create_check_constraint('ck_type', 'interventions', f"type in ({OLD}, 'refocus')")


def downgrade():
    op.execute("delete from interventions where type = 'refocus'")
    op.drop_constraint('ck_type', 'interventions', type_='check')
    op.create_check_constraint('ck_type', 'interventions', f"type in ({OLD})")
