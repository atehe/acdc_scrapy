import os
from scrapy import Request
from scrapy.exceptions import IgnoreRequest

from acdc_scrapy.spiders.base_spider import BaseACDCSpider


class ACDCRawResponseMiddleware:
    def process_request(self, request: Request, spider: BaseACDCSpider):
        item_filepath = request.meta.get("item_filepath")

        if not item_filepath:
            return

        #  Generate filepath for successful scraped item
        filepath = spider.generate_item_filepath(
            {"success": True, "item_filepath": item_filepath}
        )

        # Check if the file exists
        if os.path.exists(filepath) and os.path.isfile(filepath):
            spider.logger.info(f"Already scraped: {request.url}...")

            spider.crawler.stats.inc_value("raw_response/skipped")

            # Add flag to let errback know this was intentional
            request.meta["already_scraped"] = True
            raise IgnoreRequest(f"Item already scraped: {filepath}")


class ACDCRawResponseErrback:
    def process_spider_output(self, response, result, spider: BaseACDCSpider):
        def attach_errback(r):
            if isinstance(r, Request):
                if "item_filepath" in r.meta and r.errback is None:
                    r.errback = spider.handle_error
            return r

        return [attach_errback(r) for r in result]
