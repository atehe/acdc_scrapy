# Scrapy settings for acdc_scrapy project
#
# For simplicity, this file contains only settings considered important or
# commonly used. You can find more settings consulting the documentation:
#
#     https://docs.scrapy.org/en/latest/topics/settings.html
#     https://docs.scrapy.org/en/latest/topics/downloader-middleware.html
#     https://docs.scrapy.org/en/latest/topics/spider-middleware.html


import os
from dotenv import load_dotenv

# Load environment variables from the .env file
load_dotenv(override=True)


BOT_NAME = "acdc_scrapy"

SPIDER_MODULES = ["acdc_scrapy.spiders"]
NEWSPIDER_MODULE = "acdc_scrapy.spiders"

# Enable and configure custom scrapy commands to the spider
COMMANDS_MODULE = "acdc_scrapy.commands"


# Crawl responsibly by identifying yourself (and your website) on the user-agent
# USER_AGENT = "acdc_scrapy (+http://www.yourdomain.com)"

# Obey robots.txt rules
ROBOTSTXT_OBEY = False

# Configure maximum concurrent requests performed by Scrapy (default: 16)
CONCURRENT_REQUESTS = 16

# Configure a delay for requests for the same website (default: 0)
# See https://docs.scrapy.org/en/latest/topics/settings.html#download-delay
# See also autothrottle settings and docs
DOWNLOAD_DELAY = 0
RANDOMIZE_DOWNLOAD_DELAY = False  # Disable random delays between requests
# The download delay setting will honor only one of:
# CONCURRENT_REQUESTS_PER_DOMAIN = 16
# CONCURRENT_REQUESTS_PER_IP = 16

# Disable cookies (enabled by default)
# COOKIES_ENABLED = False

# Disable Telnet Console (enabled by default)
TELNETCONSOLE_ENABLED = False

# Override the default request headers:
# DEFAULT_REQUEST_HEADERS = {
#    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
#    "Accept-Language": "en",
# }


# Enable or disable spider middlewares
# See https://docs.scrapy.org/en/latest/topics/spider-middleware.html
SPIDER_MIDDLEWARES = {
    "scrapy.spidermiddlewares.httperror.HttpErrorMiddleware": None,  # disables removing httperrorcode responses
    "scrapy_zyte_api.ScrapyZyteAPISpiderMiddleware": 100,
    "acdc_scrapy.middlewares.core.ACDCRawResponseErrback": 200,
}

RETRY_ENABLED = True
RETRY_TIMES = os.environ.get("NUM_REQUEST_TRIALS", 3)
RETRY_HTTP_CODES = [
    408,
    429,
    500,
    502,
    503,
    504,
    522,
    524,
]

# custom retry middleware settings - see acdc_scrapy.middlewares.ratelimit.TooManyRequestsRetryMiddleware
RETRY_AFTER_DELAY = os.environ.get("REQUEST_TRIAL_DELAY", 5)
MAX_RETRY_TIMES = os.environ.get("MAX_REQUEST_TRIALS", 5)

# See ZYTE https://scrapy-zyte-api.readthedocs.io/en/latest/setup.html#setup
ZYTE_API_KEY = os.environ.get("ZYTE_API_KEY")
ZYTE_API_EXPERIMENTAL_COOKIES_ENABLED = True
ZYTE_API_LOG_REQUESTS = True

DOWNLOAD_HANDLERS = {
    "http": "scrapy_zyte_api.ScrapyZyteAPIDownloadHandler",
    "https": "scrapy_zyte_api.ScrapyZyteAPIDownloadHandler",
}
# settings.py
# DOWNLOAD_HANDLERS = {
#     "http": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
#     "https": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
# }
# DOWNLOAD_HANDLERS_BASE = {
#     "playwright": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
# }

# PLAYWRIGHT_BROWSER_TYPE = "chromium"
# PLAYWRIGHT_LAUNCH_OPTIONS = {
#     "headless": False,
#     "timeout": 20 * 1000,  # 20 seconds
# }
#

# Enable or disable downloader middlewares
# See https://docs.scrapy.org/en/latest/topics/downloader-middleware.html
DOWNLOADER_MIDDLEWARES = {
    "scrapy.downloadermiddlewares.retry.RetryMiddleware": None,
    "acdc_scrapy.middlewares.browser.SeleniumWireMiddleware": 400,
    "acdc_scrapy.middlewares.ratelimit.TooManyRequestsRetryMiddleware": 620,
    "acdc_scrapy.middlewares.core.ACDCRawResponseMiddleware": 630,
    "scrapy_zyte_api.ScrapyZyteAPIDownloaderMiddleware": 633,
}

# Enable or disable extensions
# See https://docs.scrapy.org/en/latest/topics/extensions.html
EXTENSIONS = {
    "acdc_scrapy.extensions.multiprocessing.MultiprocessTracking": 0,
    "acdc_scrapy.extensions.core.ACDCDownloadToS3": 10,
    "acdc_scrapy.extensions.parse.ACDCZipParser": 11,
    "acdc_scrapy.extensions.core.ACDCDownloadComplete": 12,
    "acdc_scrapy.extensions.report.ACDCAvailabilityReport": 12,
}

# Configure item pipelines
# See https://docs.scrapy.org/en/latest/topics/item-pipeline.html
ITEM_PIPELINES = {
    "acdc_scrapy.pipelines.metadata.MetadataPipeline": 200,
    "acdc_scrapy.pipelines.core.ACDCRawResponsePipeline": 300,
    # "acdc_scrapy.pipelines.json_agg.S3JsonlPipeline": 400,
}

# Enable and configure the AutoThrottle extension (disabled by default)


# See https://docs.scrapy.org/en/latest/topics/autothrottle.html
# AUTOTHROTTLE_ENABLED = True
# The initial download delay
# AUTOTHROTTLE_START_DELAY = 5
# The maximum download delay to be set in case of high latencies
# AUTOTHROTTLE_MAX_DELAY = 60
# The average number of requests Scrapy should be sending in parallel to
# each remote server
# AUTOTHROTTLE_TARGET_CONCURRENCY = 1.0
# Enable showing throttling stats for every response received:
# AUTOTHROTTLE_DEBUG = False

# Enable and configure HTTP caching (disabled by default)
# See https://docs.scrapy.org/en/latest/topics/downloader-middleware.html#httpcache-middleware-settings
# HTTPCACHE_ENABLED = True
# HTTPCACHE_EXPIRATION_SECS = 0
# HTTPCACHE_DIR = "httpcache"
# HTTPCACHE_IGNORE_HTTP_CODES = []
# HTTPCACHE_STORAGE = "scrapy.extensions.httpcache.FilesystemCacheStorage"us

# Set settings whose default value is deprecated to a future-proof value
REQUEST_FINGERPRINTER_IMPLEMENTATION = "2.7"
REQUEST_FINGERPRINTER_CLASS = "scrapy_zyte_api.ScrapyZyteAPIRequestFingerprinter"
TWISTED_REACTOR = "twisted.internet.asyncioreactor.AsyncioSelectorReactor"
REACTOR_THREADPOOL_MAXSIZE = 100
FEED_EXPORT_ENCODING = "utf-8"


# Logging settings
LOG_FORMATTER = "acdc_scrapy.logging.ACDCLogFormatter"
LOG_LEVEL = "DEBUG" if int(os.environ.get("DEBUG", 1)) else "INFO"


# Dedupe filter settings
DUPEFILTER_CLASS = "scrapy.dupefilters.BaseDupeFilter"  # doesnt filter duplicates links
DUPEFILTER_DEBUG = True
