from rest_framework import generics, serializers
from rest_framework.pagination import PageNumberPagination
from shop.models import Author


class AuthorSerializer(serializers.ModelSerializer):
    books = serializers.StringRelatedField(many=True, read_only=True)

    class Meta:
        model = Author
        fields = ["id", "name", "books"]


class AuthorList(generics.ListAPIView):
    queryset = Author.objects.prefetch_related("books")
    serializer_class = AuthorSerializer
    pagination_class = PageNumberPagination


class ActiveAuthorList(generics.ListAPIView):
    serializer_class = AuthorSerializer
    pagination_class = PageNumberPagination

    def get_queryset(self):
        return Author.objects.filter(active=True).prefetch_related("books")
