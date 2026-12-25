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


class OrderDottedSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.name", read_only=True)

    class Meta:
        model = Order
        fields = ["id", "customer_name"]


class OrderNestedList(generics.ListAPIView):
    queryset = Order.objects.select_related("customer")
    serializer_class = OrderNestedSerializer
    pagination_class = PageNumberPagination


class OrderDottedList(generics.ListAPIView):
    serializer_class = OrderDottedSerializer
    pagination_class = PageNumberPagination

    def get_queryset(self):
        return Order.objects.select_related("customer").order_by("id")


class FlatOrderSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = ["id", "paid"]


class FlatOrderList(generics.ListAPIView):
    queryset = Order.objects.all()
    serializer_class = FlatOrderSerializer
    pagination_class = PageNumberPagination
