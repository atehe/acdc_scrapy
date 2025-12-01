import json
import scrapy
from pandas import DataFrame

from acdc_scrapy.spiders.base_spider import BaseACDCSpider

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36"
}


class TiktokFastmossSpider(BaseACDCSpider):
    name = "tiktok_fastmoss"

    def fetch_seller_details(self, input_df: DataFrame):
        for _, row in input_df.iterrows():
            seller_id = str(row.seller_id).lower().strip("a")
            region = row.region
            seller_url = f"https://www.fastmoss.com/api/shop/v3/base?id={seller_id}"

            yield scrapy.Request(
                url=seller_url,
                method="GET",
                callback=self.parse_seller_details,
                headers=HEADERS,
                meta={
                    "seller_id": seller_id,
                    "region": region,
                    "zyte_api_automap": {
                        "httpResponseBody": True,
                        "httpResponseHeaders": True,
                        "geolocation": region.upper(),
                        "tags": {
                            "platform": self.name.split("_")[0],
                            "download_type": self.download_type,
                            "provider": self.name.split("_")[-1],
                        },
                    },
                    "item_filepath": f"{region}/{seller_id}_{region}.json",
                },
            )

    def parse_seller_details(self, response):
        resp_json = json.loads(response.text)
        region = response.meta.get("region")
        seller_id = response.meta.get("seller_id")

        if resp_json.get("data"):
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region},
                "success": True,
            }
            self.add_to_scraped(seller_id)

        else:
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region},
                "success": False,
            }
