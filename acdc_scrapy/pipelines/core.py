# Define your item pipelines here
#
# Don't forget to add your pipeline to the ITEM_PIPELINES setting
# See: https://docs.scrapy.org/en/latest/topics/item-pipeline.html


# useful for handling different item types with a single interface
import os
import json

from acdc_scrapy.spiders.base_spider import BaseACDCSpider
from acdc_scrapy.items.core import ACDCRawResponseItem


class ACDCRawResponsePipeline:
    def process_item(self, item: ACDCRawResponseItem, spider: BaseACDCSpider):
        filepath = spider.generate_item_filepath(item)
        os.makedirs(os.path.dirname(filepath), exist_ok=True)

        # todo: handle various raw response type (current default JSON)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(item.get("raw_response", {}), f, ensure_ascii=False, indent=4)

        return item
