from shop.models import Order


def count_active():
    return Order.objects.filter(active=True).count()


def has_orders():
    return Order.objects.exists()


def plain_python(items, mapping):
    if items:
        return len(items)
    return len(mapping.values())


def iterate_after_len():
    pending = [1, 2, 3]
    if not pending:
        return 0
    return len(pending)
