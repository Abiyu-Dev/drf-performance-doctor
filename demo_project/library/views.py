"""Endpoints for the demo project.

Each slow view has a fast twin so the difference can be measured:

    /api/books/                 slow: N+1 on author and publisher (nested serializer)
    /api/books-fast/            fast: select_related
    /api/authors/               slow: N+1 on the reverse relation "books"
    /api/authors-fast/          fast: prefetch_related
    /api/books-counts/          slow: one COUNT query per book (SerializerMethodField)
    /api/books-counts-fast/     fast: one annotated query
    /api/reviews/               slow: no pagination, every row is serialized
    /api/reviews-paged/         fast: paginated
    /api/books-search/          slow: filters on a column without an index
    /api/books-search-indexed/  fast: filters on an indexed column
"""

from django.db.models import Count, QuerySet
from rest_framework import generics

from .models import Author, Book, Review
from .pagination import StandardPagination
from .serializers import (
    AuthorWithBooksSerializer,
    BookNestedSerializer,
    BookReviewCountFastSerializer,
    BookReviewCountSlowSerializer,
    BookSearchSerializer,
    ReviewSerializer,
)


class BookListSlow(generics.ListAPIView):
    queryset = Book.objects.all()
    serializer_class = BookNestedSerializer
    pagination_class = StandardPagination


class BookListFast(generics.ListAPIView):
    queryset = Book.objects.select_related("author", "publisher")
    serializer_class = BookNestedSerializer
    pagination_class = StandardPagination


class AuthorListSlow(generics.ListAPIView):
    queryset = Author.objects.all()
    serializer_class = AuthorWithBooksSerializer
    pagination_class = StandardPagination


class AuthorListFast(generics.ListAPIView):
    queryset = Author.objects.prefetch_related("books")
    serializer_class = AuthorWithBooksSerializer
    pagination_class = StandardPagination


class BookReviewCountSlow(generics.ListAPIView):
    queryset = Book.objects.all()
    serializer_class = BookReviewCountSlowSerializer
    pagination_class = StandardPagination


class BookReviewCountFast(generics.ListAPIView):
    queryset = Book.objects.annotate(review_count=Count("reviews")).order_by("id")
    serializer_class = BookReviewCountFastSerializer
    pagination_class = StandardPagination


class ReviewListUnpaginated(generics.ListAPIView):
    queryset = Review.objects.all()
    serializer_class = ReviewSerializer


class ReviewListPaginated(generics.ListAPIView):
    queryset = Review.objects.all()
    serializer_class = ReviewSerializer
    pagination_class = StandardPagination


class BookSearchByCatalogNumber(generics.ListAPIView):
    """Filters on catalog_number, which has no database index."""

    serializer_class = BookSearchSerializer
    pagination_class = StandardPagination

    def get_queryset(self) -> QuerySet[Book]:
        value = self.request.query_params.get("q", "")
        return Book.objects.filter(catalog_number=value)


class BookSearchByIsbn(generics.ListAPIView):
    """Filters on isbn, which has db_index=True."""

    serializer_class = BookSearchSerializer
    pagination_class = StandardPagination

    def get_queryset(self) -> QuerySet[Book]:
        value = self.request.query_params.get("q", "")
        return Book.objects.filter(isbn=value)
