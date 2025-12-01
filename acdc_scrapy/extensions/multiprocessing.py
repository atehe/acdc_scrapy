# extensions.py
import os
import logging

from scrapy import signals


from acdc_scrapy.spiders.base_spider import BaseACDCSpider

logger = logging.getLogger(__name__)


class MultiprocessTracking:
    """
    - Writes spider pid to a file as it is closed
    - Checks if all spider has been run completely and
    - Triggers other extension with custom signal event
    """

    @classmethod
    def from_crawler(cls, crawler):
        ext = cls()
        crawler.signals.connect(ext.spider_closed, signal=signals.spider_closed)
        return ext

    def spider_closed(self, spider: BaseACDCSpider):
        logger.info(f"Spider of PID {os.getpid()} completed")
        with open(spider.multiprocessing_task_file, "a") as f:
            f.write(f"{os.getpid()}\n")

        pids = set(open(spider.multiprocessing_task_file).read().split("\n"))
        pids.discard("")

        if len(pids) >= spider.multiprocessing_pool_size:
            spider.all_spider_closed()
