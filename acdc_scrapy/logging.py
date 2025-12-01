import logging

from typing import Any, Union
from twisted.python.failure import Failure

from scrapy import Spider, Request
from scrapy.http import Response
from scrapy.logformatter import LogFormatter
from scrapy.utils.request import referer_str


SCRAPEDMSG = "Scraped data from %(spider_name)s - %(src)s"
CRAWLEDMSG = "Crawled (%(status)s) %(request)s%(request_flags)s (referer: %(referer)s)%(response_flags)s"


class ACDCLogFilter(logging.Filter):
    def filter(self, record):
        pass


class ACDCLogFormatter(LogFormatter):
    def scraped(
        self, item: Any, response: Union[Response, Failure], spider: Spider
    ) -> dict:
        """
        Logs a message when an item is scraped by a spider.
        Overides the default scrapy log that logs scraped item to std
        Gives it a log level of INFO
        """
        src: Any
        if isinstance(response, Failure):
            src = response.getErrorMessage()
        else:
            src = response

        spider_name = spider.name
        return {
            "level": logging.INFO,
            "msg": SCRAPEDMSG,
            "args": {
                "src": src,
                "spider_name": spider_name,
            },
        }

    def crawled(self, request: Request, response: Response, spider: Spider) -> dict:
        """
        Logs a message when the crawler finds a webpage.
        Gives it a log level of INFO
        """
        request_flags = f" {str(request.flags)}" if request.flags else ""
        response_flags = f" {str(response.flags)}" if response.flags else ""
        return {
            "level": logging.INFO,
            "msg": CRAWLEDMSG,
            "args": {
                "status": response.status,
                "request": request,
                "request_flags": request_flags,
                "referer": referer_str(request),
                "response_flags": response_flags,
                # backward compatibility with Scrapy logformatter below 1.4 version
                "flags": response_flags,
            },
        }
