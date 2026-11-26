"""Product cache key and wire serialization shared by read/write use cases."""

from __future__ import annotations

import json

from app.domain.product.product import Product, product_to_dict

PRODUCT_CACHE_TTL_SECONDS = 60


def product_cache_key(product_id: str) -> str:
    return f"product:v1:{product_id}"


def serialize_product(product: Product) -> str:
    return json.dumps(product_to_dict(product), separators=(",", ":"))
