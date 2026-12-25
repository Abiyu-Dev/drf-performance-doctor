from django.urls import path

from . import views

urlpatterns = [
    path("books/", views.BookListSlow.as_view()),
    path("books-fast/", views.BookListFast.as_view()),
    path("authors/", views.AuthorListSlow.as_view()),
    path("authors-fast/", views.AuthorListFast.as_view()),
    path("books-counts/", views.BookReviewCountSlow.as_view()),
    path("books-counts-fast/", views.BookReviewCountFast.as_view()),
    path("reviews/", views.ReviewListUnpaginated.as_view()),
    path("reviews-paged/", views.ReviewListPaginated.as_view()),
    path("books-search/", views.BookSearchByCatalogNumber.as_view()),
    path("books-search-indexed/", views.BookSearchByIsbn.as_view()),
]
