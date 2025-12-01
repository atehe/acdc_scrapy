import argparse
from typing import List
import logging


from scrapy.commands import ScrapyCommand

from acdc_scrapy.utils.migrate_catalog import CatalogMigrate

logger = logging.getLogger(__name__)

CATALOG_FOLDER = "1M7j_j2VKmkcA6RBP7A0Y_EXxuWfpOP4G"


class Command(ScrapyCommand):
    requires_project = True

    def short_desc(self):
        return "Migrate calaog download to s3 from gdrive"

    def run(self, args: List[str], opts: argparse.Namespace):
        catalog_migrate = CatalogMigrate()

        catalog_migrate.process_folder_recursively(CATALOG_FOLDER)
