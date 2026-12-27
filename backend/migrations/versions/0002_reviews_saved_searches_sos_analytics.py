"""reviews, saved searches, favourite routes, sos events, cancellation details

Revision ID: 0002_reviews_saved_searches_sos
Revises: 0001_baseline
Create Date: 2026-12-27 10:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0002_reviews_saved_searches_sos'
down_revision: Union[str, None] = '0001_baseline'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'ride_reviews',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('booking_id', sa.Integer(), nullable=False),
        sa.Column('ride_id', sa.Integer(), nullable=False),
        sa.Column('reviewer_id', sa.Integer(), nullable=False),
        sa.Column('reviewee_id', sa.Integer(), nullable=False),
        sa.Column('rating', sa.Integer(), nullable=False),
        sa.Column('comment', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint('rating >= 1 AND rating <= 5', name='ck_ride_reviews_rating_range'),
        sa.ForeignKeyConstraint(['booking_id'], ['bookings.id']),
        sa.ForeignKeyConstraint(['ride_id'], ['rides.id']),
        sa.ForeignKeyConstraint(['reviewer_id'], ['users.id']),
        sa.ForeignKeyConstraint(['reviewee_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('booking_id', 'reviewer_id', name='uq_ride_review_booking_reviewer'),
    )
    with op.batch_alter_table('ride_reviews', schema=None) as batch_op:
        batch_op.create_index('ix_ride_reviews_booking_id', ['booking_id'], unique=False)
        batch_op.create_index('ix_ride_reviews_ride_id', ['ride_id'], unique=False)
        batch_op.create_index('ix_ride_reviews_reviewer_id', ['reviewer_id'], unique=False)
        batch_op.create_index('ix_ride_reviews_reviewee_id', ['reviewee_id'], unique=False)
        batch_op.create_index('ix_ride_reviews_reviewee_created', ['reviewee_id', 'created_at'], unique=False)

    op.create_table(
        'saved_searches',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('origin', sa.String(length=255), nullable=True),
        sa.Column('destination', sa.String(length=255), nullable=True),
        sa.Column('departure_time', sa.String(length=5), nullable=True),
        sa.Column('max_price', sa.Integer(), nullable=True),
        sa.Column('min_seats', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('saved_searches', schema=None) as batch_op:
        batch_op.create_index('ix_saved_searches_user_id', ['user_id'], unique=False)
        batch_op.create_index('ix_saved_searches_user_created', ['user_id', 'created_at'], unique=False)

    op.create_table(
        'favourite_routes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('origin', sa.String(length=255), nullable=False),
        sa.Column('destination', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'origin', 'destination', name='uq_favourite_route_user_pair'),
    )
    with op.batch_alter_table('favourite_routes', schema=None) as batch_op:
        batch_op.create_index('ix_favourite_routes_user_id', ['user_id'], unique=False)
        batch_op.create_index('ix_favourite_routes_user_created', ['user_id', 'created_at'], unique=False)

    op.create_table(
        'emergency_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('ride_id', sa.Integer(), nullable=True),
        sa.Column('booking_id', sa.Integer(), nullable=True),
        sa.Column('message', sa.String(length=500), nullable=True),
        sa.Column('latitude', sa.Float(), nullable=True),
        sa.Column('longitude', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('emergency_events', schema=None) as batch_op:
        batch_op.create_index('ix_emergency_events_user_id', ['user_id'], unique=False)
        batch_op.create_index('ix_emergency_events_created', ['created_at'], unique=False)

    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('created_at', sa.DateTime(), nullable=True))

    with op.batch_alter_table('rides', schema=None) as batch_op:
        batch_op.add_column(sa.Column('created_at', sa.DateTime(), nullable=True))

    with op.batch_alter_table('bookings', schema=None) as batch_op:
        batch_op.add_column(sa.Column('cancelled_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('cancelled_by_id', sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('bookings', schema=None) as batch_op:
        batch_op.drop_column('cancelled_by_id')
        batch_op.drop_column('cancelled_at')
    with op.batch_alter_table('rides', schema=None) as batch_op:
        batch_op.drop_column('created_at')
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('created_at')
    op.drop_table('emergency_events')
    op.drop_table('favourite_routes')
    op.drop_table('saved_searches')
    op.drop_table('ride_reviews')
