"""Shared pytest fixtures."""

import pytest
from django.core.management import call_command


@pytest.fixture
def seeded(db):
    """A small, reproducible data set: 120 books so that page 1 has 50 of them."""
    call_command(
        "seed_demo",
        authors=20,
        publishers=5,
        tags=8,
        books=120,
        users=5,
        reviews=300,
        seed=1,
        verbosity=0,
    )
