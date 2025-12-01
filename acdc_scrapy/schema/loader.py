import os
import json

from acdc_scrapy.schema.registry import SCHEMA_REGISTRY

SCHEMA_DIR = os.path.dirname(__file__)


def load_schema(channel: str, download_type: str, provider: str = None) -> dict:
    channel = channel.lower()
    provider = provider.lower()
    download_type = download_type.lower()

    key = (channel, provider, download_type)

    schema_path = SCHEMA_REGISTRY.get(key)

    if not schema_path:
        raise ValueError(f"No schema registered for {key}")

    full_path = os.path.join(SCHEMA_DIR, schema_path)

    if not os.path.exists(full_path):
        raise FileNotFoundError(f"Schema file not found: {full_path}")

    with open(full_path, "r") as f:
        return json.load(f)
