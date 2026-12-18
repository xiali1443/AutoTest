"""Persist execution provenance, request fingerprint and defect resolution audit."""
from alembic import op
import sqlalchemy as sa
revision = "8af02c11b202"
down_revision = "68d40025e07b"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("runs",sa.Column("request_fingerprint",sa.String(64),nullable=True))
    op.add_column("results",sa.Column("script_ref",sa.String(100),nullable=True))
    op.add_column("results",sa.Column("assertion_revision",sa.String(64),nullable=True))
    op.add_column("results",sa.Column("case_version",sa.Integer(),nullable=True))
    op.add_column("defects",sa.Column("resolution_method",sa.String(24),nullable=True))
    op.add_column("defects",sa.Column("resolution_reason",sa.Text(),nullable=True))
    op.add_column("defects",sa.Column("resolved_by",sa.String(64),nullable=True))
    op.add_column("defects",sa.Column("resolved_at",sa.String(40),nullable=True))
    # Historical resolutions were not verified; no inferred assertion or actor.
    op.execute(sa.text("UPDATE defects SET resolution_method='legacy_unverified' WHERE status IN ('resolved','closed')"))

def downgrade():
    for table,columns in (("defects",("resolved_at","resolved_by","resolution_reason","resolution_method")),("results",("case_version","assertion_revision","script_ref")),("runs",("request_fingerprint",))):
        with op.batch_alter_table(table) as batch:
            for column in columns: batch.drop_column(column)
