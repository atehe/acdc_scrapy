import os
from datetime import date

from scrapy.exceptions import UsageError

from acdc_scrapy import signals

from acdc_scrapy.parsers.config import ALL_DOWNLOAD_PARSERS
from acdc_scrapy.spiders.base_spider import BaseACDCSpider
from acdc_scrapy.integrations.gsheet_handler import SheetHandler
from acdc_scrapy.integrations.s3_handler import S3Handler

AVAILABILITY_SHEET = os.environ.get("AVAILABILITY_SHEET")


class ACDCAvailabilityReport:
    """Extension to Log download availabilty to gsheet"""

    def __init__(self):
        self.gsheet = SheetHandler()
        self.s3 = S3Handler()

    @classmethod
    def from_crawler(cls, crawler):
        ext = cls()
        crawler.signals.connect(ext.all_spider_closed, signal=signals.all_spider_closed)
        return ext

    def log_availability(self, spider: BaseACDCSpider):
        status = None
        if spider.coverage:
            coverage_perc = round(eval(spider.coverage) * 100, 2)
            status = "Active" if coverage_perc > 50 else "Inactive"

        else:
            coverage_perc = 0
            status = "Inactive"

        availability_record = {
            "Date": str(date.today()),
            "Channel": spider.name.split("_")[0].title(),
            "Provider": spider.name.split("_")[1].title(),
            "Download Type": (" ".join(spider.download_type.split("_"))).title(),
            "Region": spider.regions.upper(),
            "Coverage Percentage": coverage_perc,
            "Status": status,
            "Input": int(spider.hermes_batch_id)
            or spider.gsheet_url
            or spider.input_s3_url,
            "Output": spider.s3_url,
        }
        record = list(availability_record.values())
        self.gsheet.add_to_gsheet(AVAILABILITY_SHEET, record)

    def all_spider_closed(self, spider: BaseACDCSpider):
        if not spider.check_abailability:
            return
        self.log_availability(spider)

        # todo:
        # parse download to df
        # record count of not na columns

        parser_obj = ALL_DOWNLOAD_PARSERS.get(spider.name)
        if not parser_obj:
            raise UsageError(f"No parser available for provider: {spider.name}")

        parser_instance = parser_obj(spider.s3_url)
        # df = parser_instance.parse(spider.download_type)
