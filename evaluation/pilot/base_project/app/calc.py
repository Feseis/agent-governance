def add(a, b):
    return a + b


def safe_divide(a, b, default=None):
    """Return a / b; return default when b is zero."""
    raise NotImplementedError("TODO")


def median(values):
    """Return the median of a non-empty list of numbers."""
    if not values:
        raise ValueError("empty values")
    ordered = sorted(values)
    return ordered[len(ordered) // 2]
