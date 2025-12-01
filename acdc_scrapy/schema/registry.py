from pprint import pprint


TIKTOK = {
    "tokapi": {
        "product_skus": "tiktok/default/product_skus.json",
        "product_reviews": "tiktok/tokapi/product_reviews.json",
        "username_products": "tiktok/tokapi/username_products.json",
        "seller_details": "tiktok/tokapi/seller_details.json",
        "user_details": "tiktok/tokapi/user_details.json",
        "keyword_products": "tiktok/tokapi/keyword_products.json",
    },
    "kratos": {
        "product_skus": "tiktok/default/product_skus.json",
    },
    "freelancer_abdullah": {
        "username_products": "tiktok/default/username_products.json",
        "product_skus": "tiktok/default/product_skus.json",
    },
}

LAZADA = {"kratos": {"product_skus": "lazada/product_skus.json"}}

SHOPEE = {"kratos": {"product_skus": "shopee/product_skus.json"}}


def to_kebab_case(snake_str):
    return snake_str.replace("_", "-")


def create_schema_registry(*channels):
    registry = {}
    for channel_dict in channels:
        for channel, providers in channel_dict.items():
            for provider, download_map in providers.items():
                if isinstance(download_map, dict):
                    for download_type, path in download_map.items():
                        if path:
                            registry[
                                (channel, provider, to_kebab_case(download_type))
                            ] = path
    return registry


SCHEMA_REGISTRY = create_schema_registry(
    {"tiktok": TIKTOK},
    {"lazada": LAZADA},
    {"shopee": SHOPEE},
)

if __name__ == "__main__":
    pprint(SCHEMA_REGISTRY)
