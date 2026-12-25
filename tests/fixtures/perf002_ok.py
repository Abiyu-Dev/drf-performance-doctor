from rest_framework import serializers
from shop.models import Order


class OrderSerializer(serializers.ModelSerializer):
    item_count = serializers.SerializerMethodField()
    label = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = ["id", "item_count", "label", "status"]

    def get_item_count(self, obj):
        # The view annotates item_count, so this reads memory only.
        return obj.item_count

    def get_label(self, obj):
        return f"Order #{obj.pk}".upper()

    def get_status(self, obj):
        return "paid" if obj.paid else "open"
