def parse_config(text):
    """Parse key=value lines; ignore blank and # comment lines."""
    result = {}
    for line in text.splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        key, value = line.split("=")
        result[key.strip()] = value.strip()
    return result
