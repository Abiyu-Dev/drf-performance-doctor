from shop.models import Customer, Item


def totals(orders):
    result = []
    for order in orders:
        result.append(Item.objects.filter(order=order).count())
    return result


def names(orders):
    return [Customer.objects.get(pk=o.customer_id).name for o in orders]


def lines(order_list):
    for order in order_list:
        for item in order.item_set.all():
            print(item)
