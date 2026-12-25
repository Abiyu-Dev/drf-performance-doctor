from rest_framework import serializers

from .models import Author, Book, Publisher, Review


class AuthorBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Author
        fields = ["id", "name"]


class PublisherBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Publisher
        fields = ["id", "name"]


class BookNestedSerializer(serializers.ModelSerializer):
    """Nested author and publisher. Needs select_related to be cheap."""

    author = AuthorBriefSerializer(read_only=True)
    publisher = PublisherBriefSerializer(read_only=True)

    class Meta:
        model = Book
        fields = ["id", "title", "author", "publisher", "published_year", "price"]


class AuthorWithBooksSerializer(serializers.ModelSerializer):
    """Lists the titles of an author's books. Needs prefetch_related to be cheap."""

    books = serializers.StringRelatedField(many=True, read_only=True)

    class Meta:
        model = Author
        fields = ["id", "name", "books"]


class BookReviewCountSlowSerializer(serializers.ModelSerializer):
    """Counts reviews with one query per book."""

    review_count = serializers.SerializerMethodField()

    class Meta:
        model = Book
        fields = ["id", "title", "review_count"]

    def get_review_count(self, obj: Book) -> int:
        return obj.reviews.count()


class BookReviewCountFastSerializer(serializers.ModelSerializer):
    """Reads review_count from an annotation added by the view."""

    review_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Book
        fields = ["id", "title", "review_count"]


class ReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = Review
        fields = ["id", "book", "user", "rating", "text"]


class BookSearchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Book
        fields = ["id", "title", "isbn", "catalog_number"]
