"""A best-effort, versioned Redis cache of query vectors. Evidence is always loaded locally."""

import json

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from .rag_corpus import canonical, sha_bytes
from .rag_index import embedding_vector

PREFIX = "acceptance-p5:query-vector:v1:"
TTL_SECONDS = 300


class RedisQueryCache:
    def __init__(self, port):
        self.client = Redis(host="127.0.0.1", port=port, db=1, socket_connect_timeout=0.25,
                            socket_timeout=0.25, retry=Retry(NoBackoff(), 0))

    def close(self):
        self.client.close()

    @staticmethod
    def key(identity):
        return PREFIX + sha_bytes(canonical(identity))

    def get(self, identity, dimension):
        key = self.key(identity)
        try:
            value = self.client.get(key)
        except RedisError:
            return None, "unavailable"
        if value is None:
            return None, "miss"
        try:
            if len(value) > dimension * 32:
                raise ValueError("Oversized cached vector")
            payload = json.loads(value)
            if payload["key"] != key:
                raise ValueError("Wrong cache identity")
            values = payload["vector"]
            if not isinstance(values, list) or any(type(value) not in (float, int) for value in values):
                raise ValueError("Non-numeric vector")
            vector = embedding_vector(values, dimension)
        except (KeyError, ValueError, TypeError, OverflowError, RecursionError):
            return None, "invalid"
        return vector, "hit"

    def put(self, identity, vector):
        key = self.key(identity)
        try:
            self.client.set(key, json.dumps({"key": key, "vector": vector}, allow_nan=False), ex=TTL_SECONDS)
        except RedisError:
            pass
