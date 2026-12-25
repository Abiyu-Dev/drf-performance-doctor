from rest_framework import generics, serializers
from rest_framework.pagination import PageNumberPagination
from shop.models import Customer, Order


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["id", "name"]


class OrderNestedSerializer(serializers.ModelSerializer):
    customer = CustomerSerializer(read_only=True)

    class Meta:
        model = Order
        fields = ["id", "customer"]


class OrderDepthSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = "__all__"
        depth = 1


class OrderDottedSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.name", read_only=True)

    class Meta:
        model = Order
        fields = ["id", "customer_name"]


class OrderNestedList(generics.ListAPIView):
    queryset = Order.objects.all()
    serializer_class = OrderNestedSerializer
    pagination_class = PageNumberPagination


class OrderDepthList(generics.ListAPIView):
    queryset = Order.objects.filter(paid=True)
    serializer_class = OrderDepthSerializer
    pagination_class = PageNumberPagination


class OrderDottedList(generics.ListAPIView):
    serializer_class = OrderDottedSerializer
    pagination_class = PageNumberPagination

    def get_queryset(self):
        return Order.objects.order_by("id")
