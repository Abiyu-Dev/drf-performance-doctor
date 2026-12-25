from shop.models import Customer, Order


def names(orders):
    customers = Customer.objects.in_bulk([o.customer_id for o in orders])
    return [customers[o.customer_id].name for o in orders]


def show_orders():
    for order in Order.objects.all():
        print(order)


def read_dict(data):
    found = []
    for key in data:
        found.append(data.get(key))
    return found
