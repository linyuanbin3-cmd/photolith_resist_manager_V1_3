"""add process templates and schemas

Revision ID: 7a2d2c5d5c1b
Revises: 3f39ef972b03
Create Date: 2025-12-13

"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "7a2d2c5d5c1b"
down_revision = "3f39ef972b03"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "process_templates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project", sa.String(length=80), nullable=False),
        sa.Column("layer", sa.String(length=120), nullable=False),
        sa.Column("version", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project", "layer", "version", name="uq_template_project_layer_version"),
    )
    with op.batch_alter_table("process_templates", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_process_templates_project"), ["project"], unique=False)
        batch_op.create_index(batch_op.f("ix_process_templates_layer"), ["layer"], unique=False)

    op.create_table(
        "step_defs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("template_id", sa.Integer(), nullable=False),
        sa.Column("step_id", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("order", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=True),
        sa.Column("type", sa.String(length=20), nullable=True),
        sa.ForeignKeyConstraint(["template_id"], ["process_templates.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("template_id", "step_id", name="uq_stepdef_template_stepid"),
    )
    with op.batch_alter_table("step_defs", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_step_defs_template_id"), ["template_id"], unique=False)

    op.create_table(
        "step_param_schemas",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project", sa.String(length=80), nullable=False),
        sa.Column("layer", sa.String(length=120), nullable=False),
        sa.Column("step_id", sa.String(length=80), nullable=False),
        sa.Column("schema", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project", "layer", "step_id", name="uq_step_param_schema"),
    )
    with op.batch_alter_table("step_param_schemas", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_step_param_schemas_project"), ["project"], unique=False)
        batch_op.create_index(batch_op.f("ix_step_param_schemas_layer"), ["layer"], unique=False)

    with op.batch_alter_table("layer_runs", schema=None) as batch_op:
        batch_op.add_column(sa.Column("template_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("template_version", sa.String(length=40), nullable=True))

    with op.batch_alter_table("step_runs", schema=None) as batch_op:
        batch_op.add_column(sa.Column("status", sa.String(length=20), nullable=True, server_default="pending"))
        batch_op.add_column(sa.Column("values", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("updated_at", sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table("step_runs", schema=None) as batch_op:
        batch_op.drop_column("updated_at")
        batch_op.drop_column("values")
        batch_op.drop_column("status")

    with op.batch_alter_table("layer_runs", schema=None) as batch_op:
        batch_op.drop_column("template_version")
        batch_op.drop_column("template_id")

    with op.batch_alter_table("step_param_schemas", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_step_param_schemas_layer"))
        batch_op.drop_index(batch_op.f("ix_step_param_schemas_project"))

    op.drop_table("step_param_schemas")

    with op.batch_alter_table("step_defs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_step_defs_template_id"))

    op.drop_table("step_defs")

    with op.batch_alter_table("process_templates", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_process_templates_layer"))
        batch_op.drop_index(batch_op.f("ix_process_templates_project"))

    op.drop_table("process_templates")

