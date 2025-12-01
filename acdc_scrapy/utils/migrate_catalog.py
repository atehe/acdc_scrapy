import base64
import json
import logging
import os
import io

from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from google.oauth2 import service_account

from acdc_scrapy.integrations.s3_handler import S3Handler

# --- CONFIG ---
SERVICE_ACCOUNT_B64 = os.environ.get("SERVICE_ACCOUNT_B64")
S3_PREFIX = "file_type=json/channel=tiktok/request_type=catalog-products"
BUCKET_NAME = "cube-srd"

logger = logging.getLogger(__name__)


class CatalogMigrate:
    def __init__(self):
        decoded_service_account = base64.b64decode(SERVICE_ACCOUNT_B64).decode("utf-8")
        service_account_dict = json.loads(decoded_service_account)

        credentials = service_account.Credentials.from_service_account_info(
            service_account_dict
        )

        scope = ["https://www.googleapis.com/auth/drive"]
        creds_with_scope = credentials.with_scopes(scope)

        self.s3 = S3Handler()
        self.s3_client = self.s3.s3_client
        self.drive_service = build("drive", "v3", credentials=creds_with_scope)

    def download_and_upload_file(self, file_id, s3_key):
        if self.s3.file_exists(BUCKET_NAME, s3_key):
            logger.info(f"⏩ Skipping {s3_key}, already exists in S3")
            return

        logger.info(f"⬇️ Downloading file ID {file_id} to S3 key {s3_key}...")
        request = self.drive_service.files().get_media(fileId=file_id)
        fh = io.BytesIO()
        downloader = MediaIoBaseDownload(fh, request)

        done = False
        while not done:
            _, done = downloader.next_chunk()

        fh.seek(0)
        self.s3_client.upload_fileobj(fh, BUCKET_NAME, s3_key)
        logger.info(f"✅ Uploaded {s3_key}")

    def safe_list_files(self, query, retries=5):
        """List files/folders with retries on 500/503 errors."""
        for i in range(retries):
            results = (
                self.drive_service.files()
                .list(q=query, fields="files(id,name,mimeType)", pageSize=1000)
                .execute()
            )
            return results.get("files", [])

        return []

    def process_folder_recursively(self, folder_id):
        # List children

        logger.info(f"Migrating files in folder id: {folder_id}")

        query = f"'{folder_id}' in parents and trashed=false"
        children = self.safe_list_files(query)

        logger.info(f"Found {len(children)} files to migrate")

        for child in children:
            child_id = child["id"]
            child_name = child["name"]

            s3_prefix = S3_PREFIX.rstrip("/")
            s3_key = f"{s3_prefix}/{child_name}"

            self.download_and_upload_file(child_id, s3_key)
