"""initial schema

Revision ID: 0001
Revises: 
Create Date: 2026-11-24 00:18:58.096614
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('pipeline_runs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=32), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('params', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('cursor', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('stats', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('raw_documents',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('source', sa.String(length=32), nullable=False),
    sa.Column('url', sa.String(length=1024), nullable=False),
    sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('http_status', sa.Integer(), nullable=False),
    sa.Column('content_type', sa.String(length=128), nullable=True),
    sa.Column('content_sha256', sa.String(length=64), nullable=False),
    sa.Column('size_bytes', sa.Integer(), nullable=False),
    sa.Column('storage_path', sa.String(length=512), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('source', 'url', name='uq_raw_documents_source_url')
    )
    op.create_table('sandbox_aliases',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entity_type', sa.Enum('tender', 'bid', 'company', 'institution', 'appeal', name='entity_type', native_enum=False, create_constraint=True, length=16), nullable=False),
    sa.Column('entity_id', sa.Integer(), nullable=False),
    sa.Column('alias', sa.String(length=64), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('entity_type', 'alias', name='uq_sandbox_alias_name'),
    sa.UniqueConstraint('entity_type', 'entity_id', name='uq_sandbox_alias_entity')
    )
    op.create_table('subsectors',
    sa.Column('code', sa.String(length=32), nullable=False),
    sa.Column('name_sq', sa.String(length=128), nullable=False),
    sa.Column('sort_order', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('code'),
    sa.UniqueConstraint('name_sq')
    )
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('username', sa.String(length=32), nullable=False),
    sa.Column('display_name', sa.String(length=80), nullable=True),
    sa.Column('role', sa.Enum('admin', 'analyst', 'viewer', name='role', native_enum=False, create_constraint=True, length=16), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('must_change_password', sa.Boolean(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('token_version', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('created_by_id', sa.Integer(), nullable=True),
    sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('username')
    )
    op.create_table('audit_events',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('actor_id', sa.Integer(), nullable=True),
    sa.Column('action', sa.String(length=64), nullable=False),
    sa.Column('target_user_id', sa.Integer(), nullable=True),
    sa.Column('details', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['target_user_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('companies',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('dataset', sa.Enum('real', 'demo', name='dataset', native_enum=False, create_constraint=True, length=16), nullable=False),
    sa.Column('nipt', sa.String(length=16), nullable=True),
    sa.Column('name', sa.String(length=512), nullable=False),
    sa.Column('name_normalized', sa.String(length=512), nullable=False),
    sa.Column('legal_form', sa.String(length=128), nullable=True),
    sa.Column('city', sa.String(length=128), nullable=True),
    sa.Column('registered_on', sa.Date(), nullable=True),
    sa.Column('status', sa.String(length=64), nullable=True),
    sa.Column('source_url', sa.String(length=1024), nullable=True),
    sa.Column('raw_document_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['raw_document_id'], ['raw_documents.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('dataset', 'nipt', name='uq_companies_dataset_nipt')
    )
    with op.batch_alter_table('companies', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_companies_name_normalized'), ['name_normalized'], unique=False)

    op.create_table('derived_values',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entity_type', sa.Enum('tender', 'bid', 'company', 'institution', 'appeal', name='entity_type', native_enum=False, create_constraint=True, length=16), nullable=False),
    sa.Column('entity_id', sa.Integer(), nullable=False),
    sa.Column('field', sa.String(length=64), nullable=False),
    sa.Column('value_numeric', sa.Numeric(precision=24, scale=6), nullable=True),
    sa.Column('value_text', sa.Text(), nullable=True),
    sa.Column('unit', sa.String(length=32), nullable=True),
    sa.Column('method', sa.String(length=64), nullable=False),
    sa.Column('model_version', sa.String(length=64), nullable=True),
    sa.Column('evidence_url', sa.String(length=1024), nullable=True),
    sa.Column('evidence_page', sa.Integer(), nullable=True),
    sa.Column('evidence_text', sa.Text(), nullable=True),
    sa.Column('raw_document_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['raw_document_id'], ['raw_documents.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('derived_values', schema=None) as batch_op:
        batch_op.create_index('ix_derived_values_entity', ['entity_type', 'entity_id', 'field'], unique=False)

    op.create_table('institutions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('dataset', sa.Enum('real', 'demo', name='dataset', native_enum=False, create_constraint=True, length=16), nullable=False),
    sa.Column('name', sa.String(length=512), nullable=False),
    sa.Column('name_normalized', sa.String(length=512), nullable=False),
    sa.Column('nipt', sa.String(length=16), nullable=True),
    sa.Column('city', sa.String(length=128), nullable=True),
    sa.Column('source_url', sa.String(length=1024), nullable=True),
    sa.Column('raw_document_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['raw_document_id'], ['raw_documents.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('dataset', 'name_normalized', name='uq_institutions_dataset_name')
    )
    op.create_table('company_owner_links',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('owner_key', sa.String(length=64), nullable=False),
    sa.Column('relation', sa.String(length=16), nullable=False),
    sa.Column('source_url', sa.String(length=1024), nullable=True),
    sa.Column('raw_document_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['company_id'], ['companies.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['raw_document_id'], ['raw_documents.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('company_id', 'owner_key', 'relation', name='uq_owner_link')
    )
    with op.batch_alter_table('company_owner_links', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_company_owner_links_owner_key'), ['owner_key'], unique=False)

    op.create_table('tenders',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('dataset', sa.Enum('real', 'demo', name='dataset', native_enum=False, create_constraint=True, length=16), nullable=False),
    sa.Column('source_tender_id', sa.String(length=64), nullable=False),
    sa.Column('source_url', sa.String(length=1024), nullable=True),
    sa.Column('raw_document_id', sa.Integer(), nullable=True),
    sa.Column('title', sa.Text(), nullable=True),
    sa.Column('reference_number', sa.String(length=128), nullable=True),
    sa.Column('institution_id', sa.Integer(), nullable=True),
    sa.Column('procedure_type', sa.String(length=64), nullable=True),
    sa.Column('procedure_type_raw', sa.String(length=256), nullable=True),
    sa.Column('contract_type', sa.String(length=64), nullable=True),
    sa.Column('status', sa.String(length=128), nullable=True),
    sa.Column('ceiling_value', sa.Numeric(precision=18, scale=2), nullable=True),
    sa.Column('winning_bid', sa.Numeric(precision=18, scale=2), nullable=True),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('num_bidders', sa.Integer(), nullable=True),
    sa.Column('winner_company_id', sa.Integer(), nullable=True),
    sa.Column('announced_on', sa.Date(), nullable=True),
    sa.Column('submission_deadline', sa.DateTime(timezone=True), nullable=True),
    sa.Column('awarded_on', sa.Date(), nullable=True),
    sa.Column('contract_signed_on', sa.Date(), nullable=True),
    sa.Column('cpv_code', sa.String(length=32), nullable=True),
    sa.Column('criteria_document_url', sa.String(length=1024), nullable=True),
    sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['institution_id'], ['institutions.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['raw_document_id'], ['raw_documents.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['winner_company_id'], ['companies.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('dataset', 'source_tender_id', name='uq_tenders_dataset_source_id')
    )
    with op.batch_alter_table('tenders', schema=None) as batch_op:
        batch_op.create_index('ix_tenders_announced_on', ['announced_on'], unique=False)
        batch_op.create_index('ix_tenders_institution_id', ['institution_id'], unique=False)
        batch_op.create_index('ix_tenders_winner_company_id', ['winner_company_id'], unique=False)

    op.create_table('appeals',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('dataset', sa.Enum('real', 'demo', name='dataset', native_enum=False, create_constraint=True, length=16), nullable=False),
    sa.Column('source_ocid', sa.String(length=128), nullable=False),
    sa.Column('source_url', sa.String(length=1024), nullable=True),
    sa.Column('raw_document_id', sa.Integer(), nullable=True),
    sa.Column('tender_id', sa.Integer(), nullable=True),
    sa.Column('institution_id', sa.Integer(), nullable=True),
    sa.Column('complainant_company_id', sa.Integer(), nullable=True),
    sa.Column('tender_reference', sa.String(length=128), nullable=True),
    sa.Column('filed_on', sa.Date(), nullable=True),
    sa.Column('decided_on', sa.Date(), nullable=True),
    sa.Column('decision_raw', sa.Text(), nullable=True),
    sa.Column('upheld', sa.Boolean(), nullable=True),
    sa.ForeignKeyConstraint(['complainant_company_id'], ['companies.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['institution_id'], ['institutions.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['raw_document_id'], ['raw_documents.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tender_id'], ['tenders.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('dataset', 'source_ocid', name='uq_appeals_dataset_ocid')
    )
    with op.batch_alter_table('appeals', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_appeals_tender_id'), ['tender_id'], unique=False)

    op.create_table('bids',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tender_id', sa.Integer(), nullable=False),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('bid_value', sa.Numeric(precision=18, scale=2), nullable=True),
    sa.Column('rank', sa.Integer(), nullable=True),
    sa.Column('is_winner', sa.Boolean(), nullable=True),
    sa.Column('is_disqualified', sa.Boolean(), nullable=True),
    sa.Column('status_raw', sa.String(length=256), nullable=True),
    sa.Column('source_url', sa.String(length=1024), nullable=True),
    sa.ForeignKeyConstraint(['company_id'], ['companies.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['tender_id'], ['tenders.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tender_id', 'company_id', name='uq_bids_tender_company')
    )
    with op.batch_alter_table('bids', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_bids_company_id'), ['company_id'], unique=False)

    op.create_table('red_flags',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tender_id', sa.Integer(), nullable=False),
    sa.Column('flag_code', sa.String(length=48), nullable=False),
    sa.Column('triggered', sa.Boolean(), nullable=False),
    sa.Column('observed_value', sa.Float(), nullable=True),
    sa.Column('threshold', sa.Float(), nullable=True),
    sa.Column('evidence', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('model_version', sa.String(length=64), nullable=False),
    sa.Column('computed_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['tender_id'], ['tenders.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tender_id', 'flag_code', 'model_version', name='uq_red_flags')
    )
    with op.batch_alter_table('red_flags', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_red_flags_tender_id'), ['tender_id'], unique=False)

    op.create_table('risk_scores',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tender_id', sa.Integer(), nullable=False),
    sa.Column('subsector_code', sa.String(length=32), nullable=True),
    sa.Column('score', sa.Float(), nullable=False),
    sa.Column('rule_component', sa.Float(), nullable=True),
    sa.Column('anomaly_component', sa.Float(), nullable=True),
    sa.Column('reasons', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('model_version', sa.String(length=64), nullable=False),
    sa.Column('computed_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.CheckConstraint('score >= 0 AND score <= 100', name='ck_risk_scores_range'),
    sa.ForeignKeyConstraint(['subsector_code'], ['subsectors.code'], ),
    sa.ForeignKeyConstraint(['tender_id'], ['tenders.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tender_id', 'model_version', name='uq_risk_scores')
    )
    with op.batch_alter_table('risk_scores', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_risk_scores_tender_id'), ['tender_id'], unique=False)

    op.create_table('sandbox_values',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tender_id', sa.Integer(), nullable=False),
    sa.Column('field', sa.String(length=64), nullable=False),
    sa.Column('value_numeric', sa.Numeric(precision=24, scale=6), nullable=True),
    sa.Column('value_text', sa.Text(), nullable=True),
    sa.Column('generator', sa.String(length=64), nullable=False),
    sa.Column('seed', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['tender_id'], ['tenders.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tender_id', 'field', name='uq_sandbox_values')
    )
    op.create_table('subsector_labels',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tender_id', sa.Integer(), nullable=False),
    sa.Column('subsector_code', sa.String(length=32), nullable=False),
    sa.Column('label_source', sa.Enum('analyst', 'rule', 'model', name='label_source', native_enum=False, create_constraint=True, length=16), nullable=False),
    sa.Column('labeled_by_id', sa.Integer(), nullable=True),
    sa.Column('confidence', sa.Float(), nullable=True),
    sa.Column('model_version', sa.String(length=64), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['labeled_by_id'], ['users.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['subsector_code'], ['subsectors.code'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tender_id'], ['tenders.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('subsector_labels', schema=None) as batch_op:
        batch_op.create_index('ix_subsector_labels_tender', ['tender_id', 'label_source'], unique=False)


    subsectors = sa.table(
        "subsectors",
        sa.column("code", sa.String),
        sa.column("name_sq", sa.String),
        sa.column("sort_order", sa.Integer),
    )
    op.bulk_insert(
        subsectors,
        [
            {"code": "imazheria", "name_sq": "Imazheria", "sort_order": 1},
            {"code": "laboratori", "name_sq": "Laboratori", "sort_order": 2},
            {"code": "pediatria", "name_sq": "Pediatria", "sort_order": 3},
            {"code": "onkologjia", "name_sq": "Onkologjia", "sort_order": 4},
            {"code": "kardiologjia", "name_sq": "Kardiologjia", "sort_order": 5},
            {"code": "anestezi_reanimacion", "name_sq": "Anestezi dhe reanimacion", "sort_order": 6},
            {"code": "kirurgjia_sallat", "name_sq": "Kirurgjia dhe sallat e operacionit", "sort_order": 7},
            {"code": "ilacet_pergjithshme", "name_sq": "Ilaçet e përgjithshme", "sort_order": 8},
            {"code": "tjeter", "name_sq": "Tjetër", "sort_order": 9},
        ],
    )


def downgrade() -> None:
    with op.batch_alter_table('subsector_labels', schema=None) as batch_op:
        batch_op.drop_index('ix_subsector_labels_tender')

    op.drop_table('subsector_labels')
    op.drop_table('sandbox_values')
    with op.batch_alter_table('risk_scores', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_risk_scores_tender_id'))

    op.drop_table('risk_scores')
    with op.batch_alter_table('red_flags', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_red_flags_tender_id'))

    op.drop_table('red_flags')
    with op.batch_alter_table('bids', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_bids_company_id'))

    op.drop_table('bids')
    with op.batch_alter_table('appeals', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_appeals_tender_id'))

    op.drop_table('appeals')
    with op.batch_alter_table('tenders', schema=None) as batch_op:
        batch_op.drop_index('ix_tenders_winner_company_id')
        batch_op.drop_index('ix_tenders_institution_id')
        batch_op.drop_index('ix_tenders_announced_on')

    op.drop_table('tenders')
    with op.batch_alter_table('company_owner_links', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_company_owner_links_owner_key'))

    op.drop_table('company_owner_links')
    op.drop_table('institutions')
    with op.batch_alter_table('derived_values', schema=None) as batch_op:
        batch_op.drop_index('ix_derived_values_entity')

    op.drop_table('derived_values')
    with op.batch_alter_table('companies', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_companies_name_normalized'))

    op.drop_table('companies')
    op.drop_table('audit_events')
    op.drop_table('users')
    op.drop_table('subsectors')
    op.drop_table('sandbox_aliases')
    op.drop_table('raw_documents')
    op.drop_table('pipeline_runs')
