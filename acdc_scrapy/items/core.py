from scrapy import Item, Field
from typing import Dict, Any


class ACDCRawResponseItem(Item):
    raw_response: Dict[str, Any] = (
        Field()
    )  # A dictionary representing the raw response (JSON-like)
    item_filepath: str = Field()  # A string representing the file path
    cube_metadata: Dict[str, Any] = (
        Field()
    )  # A dictionary representing anny additional cube metadata to be added
    success: bool = Field()  # A boolean representing the success status
