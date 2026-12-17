class Inventory:
    def __init__(self):
        self._items = {}

    def add(self, name, qty):
        if qty <= 0:
            raise ValueError("qty must be positive")
        self._items[name] = self._items.get(name, 0) + qty

    def stock(self, name):
        return self._items.get(name, 0)

    def remove(self, name, qty):
        """Remove qty of name; raise ValueError if invalid or insufficient."""
        raise NotImplementedError("TODO")
