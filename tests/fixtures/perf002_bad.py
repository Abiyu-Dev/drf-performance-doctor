from rest_framework import serializers
from shop.models import Order, OrderItem


class OrderSerializer(serializers.ModelSerializer):
    item_count = serializers.SerializerMethodField()
    paid_items = serializers.SerializerMethodField()
    latest = serializers.SerializerMethodField(method_name="pick_latest")

    class Meta:
        model = Order
        fields = ["id", "item_count", "paid_items", "latest"]

    def get_item_count(self, obj):
        return obj.items.count()

    def get_paid_items(self, obj):
        return OrderItem.objects.filter(order=obj, paid=True).count()

    def pick_latest(self, obj):
        return obj.items.order_by("-id").first()
