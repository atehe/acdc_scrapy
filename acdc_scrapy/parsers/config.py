from acdc_scrapy.parsers.tiktok.tokapi import TokAPIParser
from acdc_scrapy.parsers.tiktok.echotik import EchotikParser
from acdc_scrapy.parsers.tiktok.fastmoss import FastMossParser

ALL_DOWNLOAD_PARSERS = {
    "abdullah_daily": TokAPIParser,
    "tiktok_tokapi": TokAPIParser,
    "tiktok_kratos": TokAPIParser,
    "tiktok_echotik": EchotikParser,
    "tiktok_fastmoss": FastMossParser,
}
