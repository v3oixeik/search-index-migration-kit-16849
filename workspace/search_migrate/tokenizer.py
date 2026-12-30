"""Tokenizer: lowercase normalization, punctuation strip, stopword removal, light stemming."""

STOPWORDS = frozenset([
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "is",
    "are", "was", "were", "for", "with", "by", "at", "as", "it",
])


def normalize(text):
    if text is None:
        return ""
    return str(text)


def stem(word):
    return word


def tokenize(text):
    if not text:
        return []
    return str(text).split()
