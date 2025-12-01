from acdc_scrapy.items.core import ACDCRawResponseItem
from acdc_scrapy.spiders.base_spider import BaseACDCSpider
from acdc_scrapy.utils.metadata import Metadata


class MetadataPipeline:
    def process_item(self, item: ACDCRawResponseItem, spider: BaseACDCSpider):
        # Process raw response and add metadata

        raw_response = item.get("raw_response", {})
        cube_metadata = item.get("cube_metadata", {})

        metadata = Metadata(raw_response)
        metadata.add_timestamp()
        metadata.add_channel(spider.name.split("_")[0])
        metadata.add_custom_metadata(project=spider.project)
        metadata.add_custom_metadata(data_type=spider.download_type.replace("_", "-"))
        metadata.add_custom_metadata(frequency=spider.frequency)
        metadata.add_custom_metadata(provider=spider.name.split("_")[-1])
        metadata.add_custom_metadata(**cube_metadata)  # other metadata, given in item

        # Replace the raw response with enriched metadata
        item["raw_response"] = metadata.json_source

        return item
