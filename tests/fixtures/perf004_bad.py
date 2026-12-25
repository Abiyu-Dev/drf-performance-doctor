from shop.models import Order


def count_active():
    active = Order.objects.filter(active=True)
    return len(active)


def has_orders():
    orders = Order.objects.all()
    if orders:
        return True
    if not Order.objects.filter(paid=False):
        return False
    return len(Order.objects.all())
