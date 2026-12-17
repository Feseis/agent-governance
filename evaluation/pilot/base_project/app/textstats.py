def words(text):
    """Split text into lowercase words."""
    return text.lower().split()


def word_count(text):
    return len(words(text))
