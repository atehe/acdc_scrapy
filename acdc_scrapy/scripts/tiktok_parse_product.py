import zipfile
import json
import pandas as pd

filepath = input("Input the xip filepath to parse: ")
OUTPUT = "tikok_products.csv"


records = []
with zipfile.ZipFile(filepath, "r") as zip_ref:
    for member in zip_ref.infolist():
        if not member.filename.endswith(".json") or "fail" in member.filename:
            continue

        with zip_ref.open(member) as file:
            data = json.load(file)

            seller_id = data.get("seller_id")
            product_id = data.get("product_id")
            region = member.filename.split("/")[-1].split("_")[-1].strip(".json")

            products = data.get("data", {}).get("products", [])
            product_details = products[0] if products else {}

            if not product_details:
                product_details = data.get("product_details")
                product_details = product_details[0] if product_details else {}

            product_id = product_details.get("product_id", product_id)
            seller_id = product_details.get("seller").get("seller_id")
            product_base = product_details.get("product_base")
            title = product_base.get("title")
            sold_count = product_base.get("sold_count")
            price = product_base.get("price", {})

            original_price = price.get("original_price")
            real_price = price.get("real_price")
            discount = price.get("discount")
            currency = price.get("currency")
            min_sku_price = price.get("min_sku_price")
            min_sku_original_price = price.get("min_sku_original_price")
            currency_symbol = price.get("currency_symbol")

            skus = product_details.get("skus")
            sku_count = len(skus)

            sales_prop = product_details.get("sale_props")
            sales_prop_count = len(sales_prop)

            product_detail_review = product_details.get("product_detail_review", {})
            review_count = product_detail_review.get("review_count")
            product_rating = product_detail_review.get("product_rating")

            for sku in skus:
                sku_id = sku.get("sku_id")
                sku_specs = []
                sku_sale_props = sku.get("sku_sale_props")
                for sku_prop in sku_sale_props:
                    prop_name = sku_prop.get("prop_name")
                    prop_value = sku_prop.get("prop_value")

                    sku_spec = f"{prop_name}: {prop_value}"
                    sku_specs.append(sku_spec)

                sku_specs_str = "; ".join(sku_specs)

                price = sku.get("price", {})
                if price:
                    original_price = price.get("original_price")
                    real_price = price.get("real_price", {}).get("price_str")
                    discount = price.get("discount")

                records.append(
                    {
                        "seller_id": seller_id,
                        "region": region,
                        "product_id": product_id,
                        "title": title,
                        "sku_id": sku_id,
                        "sku_specs": sku_specs_str,
                        "sold_count": sold_count,
                        "original_price": original_price,
                        "real_price": real_price,
                        "path": member.filename,
                        "discount": discount,
                        "currency": currency,
                        "min_sku_price": min_sku_price,
                        "min_sku_original_price": min_sku_original_price,
                        "currency_symbol": currency_symbol,
                        "sku_count": sku_count,
                        "sales_prop_count": sales_prop_count,
                        "review_count": review_count,
                        "product_rating": product_rating,
                    }
                )

df = pd.DataFrame(records)
df.drop_duplicates(subset=["product_id", "seller_id", "sku_id"], inplace=True)

df.to_csv(OUTPUT, index=None)
