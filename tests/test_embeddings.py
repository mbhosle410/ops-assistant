import math

from ops_assistant.embeddings import HashingEmbedder


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b))


def test_same_text_same_vector_and_unit_length():
    e = HashingEmbedder()
    a, b = e.embed(["purge the CDN cache", "purge the CDN cache"])
    assert a == b
    assert len(a) == 384
    assert math.isclose(math.sqrt(sum(v * v for v in a)), 1.0)


def test_shared_words_are_closer_than_unrelated_text():
    e = HashingEmbedder()
    q, near, far = e.embed(
        ["mongodb connection timeout", "MongoDB timeouts on connection", "renew the TLS certificate"]
    )
    assert cosine(q, near) > cosine(q, far)
