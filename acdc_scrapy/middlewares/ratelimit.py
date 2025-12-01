from scrapy.downloadermiddlewares.retry import RetryMiddleware
from scrapy.utils.response import response_status_message


import time
import logging

logger = logging.getLogger(__name__)


class TooManyRequestsRetryMiddleware(RetryMiddleware):
    def __init__(self, crawler):
        super(TooManyRequestsRetryMiddleware, self).__init__(crawler.settings)
        self.crawler = crawler
        self.retry_after_delay = self.crawler.settings.getint("RETRY_AFTER_DELAY", 5)
        self.max_retry_times = crawler.settings.getint("MAX_RETRY_TIMES", 5)

    @classmethod
    def from_crawler(cls, crawler):
        return cls(crawler)

    def process_response(self, request, response, spider):
        if request.meta.get("dont_retry", False):
            return response

        # Handling 429 Too Many Requests
        if response.status == 429:
            retry_after = response.headers.get("retry-after") or response.headers.get(
                "Retry-After"
            )

            # Get or initialize the retry count for this request
            retry_count = request.meta.get("retry_count", 0)

            # Check if maximum retries have been exceeded
            if retry_count >= self.max_retry_times:
                logger.error(
                    f"Max retries ({self.max_retry_times}) exceeded for {request.url}"
                )
                return response  # Stop retrying and return the response as is

            try:
                delay = int(retry_after)
            except (ValueError, TypeError):
                delay = self.crawler.settings.getint(
                    "RETRY_AFTER_DEFAULT", 5
                )  # Default to 5 seconds

            logger.warning(
                f"Rate limit exceeded for {request.url}. Retrying after {delay} seconds... "
                f"Retry {retry_count + 1}/{self.max_retry_times}"
            )

            # Pause the entire Scrapy engine to block all requests
            self.crawler.engine.pause()

            # Block execution with time.sleep for the specified delay
            time.sleep(delay)

            # Unpause the Scrapy engine after the sleep duration
            self.crawler.engine.unpause()

            # Increment the retry count in request's metadata
            request.meta["retry_count"] = retry_count + 1

            # Retry the same request again by returning it for reprocessing
            return request.replace(
                dont_filter=True
            )  # Don't filter the request out, retry

        elif response.status in self.retry_http_codes:
            reason = response_status_message(response.status)
            return self._retry(request, reason, spider) or response

        return response
