class PlaywrightRouterMiddleware:
    def process_request(self, request, spider):
        """
        Route requests with meta['use_playwright'] = True to Playwright
        while the rest go to Zyte API (default handler).
        """
        if request.meta.get("use_playwright"):
            # override handler for this request only
            request.meta["zyte_api"] = False
            request.meta["download_handler"] = "playwright"

        return None
