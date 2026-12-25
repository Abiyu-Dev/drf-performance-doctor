"""Fill the demo database with reproducible data."""

import random
from decimal import Decimal
from typing import Any

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandParser

from library.models import Author, Book, Publisher, Review, Tag

ADJECTIVES = ["Quiet", "Hidden", "Broken", "Golden", "Distant", "Silent", "Burning", "Hollow"]
NOUNS = ["River", "Garden", "Engine", "Harbor", "Mirror", "Orchard", "Signal", "Window"]
GIVEN = ["Almaz", "Selam", "Dawit", "Hana", "Kebede", "Mulu", "Tigist", "Yonas", "Lily", "Omar"]
FAMILY = ["Bekele", "Tadesse", "Alemu", "Girma", "Haile", "Mengistu", "Assefa", "Wolde"]


class Command(BaseCommand):
    help = "Create reproducible demo data (authors, publishers, tags, books, users, reviews)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--authors", type=int, default=200)
        parser.add_argument("--publishers", type=int, default=20)
        parser.add_argument("--tags", type=int, default=30)
        parser.add_argument("--books", type=int, default=2000)
        parser.add_argument("--users", type=int, default=20)
        parser.add_argument("--reviews", type=int, default=10000)
        parser.add_argument("--seed", type=int, default=42, help="Random seed for repeatable data.")
        parser.add_argument("--force", action="store_true", help="Delete existing demo data first.")

    def handle(self, *args: Any, **options: Any) -> None:
        user_model = get_user_model()

        if Book.objects.exists():
            if not options["force"]:
                self.stdout.write("Demo data already present. Use --force to recreate it.")
                return
            Review.objects.all().delete()
            Book.objects.all().delete()
            Author.objects.all().delete()
            Publisher.objects.all().delete()
            Tag.objects.all().delete()

        rng = random.Random(options["seed"])

        Author.objects.bulk_create(
            [
                Author(name=f"{rng.choice(GIVEN)} {rng.choice(FAMILY)}")
                for _ in range(options["authors"])
            ]
        )
        Publisher.objects.bulk_create(
            [Publisher(name=f"Publisher {n}") for n in range(1, options["publishers"] + 1)]
        )
        Tag.objects.bulk_create([Tag(name=f"tag-{n}") for n in range(1, options["tags"] + 1)])

        unusable = make_password(None)
        user_model.objects.get_or_create(username="demo", defaults={"password": unusable})
        user_model.objects.bulk_create(
            [
                user_model(username=f"reader{n}", password=unusable)
                for n in range(1, options["users"] + 1)
            ],
            ignore_conflicts=True,
        )

        author_ids = list(Author.objects.values_list("id", flat=True))
        publisher_ids = list(Publisher.objects.values_list("id", flat=True))
        tag_ids = list(Tag.objects.values_list("id", flat=True))
        user_ids = list(user_model.objects.values_list("id", flat=True))

        Book.objects.bulk_create(
            [
                Book(
                    title=f"{rng.choice(ADJECTIVES)} {rng.choice(NOUNS)} {n}",
                    author_id=rng.choice(author_ids),
                    publisher_id=rng.choice(publisher_ids),
                    published_year=rng.randint(1950, 2024),
                    price=Decimal(rng.randint(500, 9000)) / 100,
                    isbn=f"978{n:010d}",
                    catalog_number=f"CAT-{n:06d}",
                )
                for n in range(1, options["books"] + 1)
            ],
            batch_size=500,
        )
        book_ids = list(Book.objects.values_list("id", flat=True))

        through = Book.tags.through
        through.objects.bulk_create(
            [
                through(book_id=book_id, tag_id=tag_id)
                for book_id in book_ids
                for tag_id in rng.sample(tag_ids, k=min(len(tag_ids), rng.randint(1, 3)))
            ],
            batch_size=500,
        )

        Review.objects.bulk_create(
            [
                Review(
                    book_id=rng.choice(book_ids),
                    user_id=rng.choice(user_ids),
                    rating=rng.randint(1, 5),
                    text=f"Review {n}",
                )
                for n in range(1, options["reviews"] + 1)
            ],
            batch_size=1000,
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(author_ids)} authors, {len(book_ids)} books, "
                f"{options['reviews']} reviews."
            )
        )
