import json
import base64
import os
import logging

import pandas as pd
import gspread
from google.oauth2 import service_account
from gspread_dataframe import set_with_dataframe, get_as_dataframe
from datetime import datetime

SERVICE_ACCOUNT_B64 = os.environ.get("SERVICE_ACCOUNT_B64")


# Create a logger object
logger = logging.getLogger(__name__)


class SheetHandler:
    def __init__(self):
        logger.info("Authenticating Google Sheet...")
        self.client = self._authenticate()

    def _authenticate(self):
        decoded_service_account = base64.b64decode(SERVICE_ACCOUNT_B64).decode("utf-8")
        service_account_dict = json.loads(decoded_service_account)
        credentials = service_account.Credentials.from_service_account_info(
            service_account_dict
        )

        scope = [
            "https://spreadsheets.google.com/feeds",
            "https://www.googleapis.com/auth/drive",
            "https://www.googleapis.com/auth/drive.file",
            "https://www.googleapis.com/auth/drive",
            "https://www.googleapis.com/auth/spreadsheets",
        ]
        creds_with_scope = credentials.with_scopes(scope)
        client = gspread.authorize(creds_with_scope)

        return client

    def resize_sheet(self, sheet, df):
        # Get the shape of the DataFrame
        y, x = df.shape

        # Resize the worksheet to fit the DataFrame's size
        sheet.resize(rows=y + 1, cols=x)

    def create_gsheet(self, df, sheet_name=None, sheet_url=None, public=True) -> str:
        if sheet_url:
            sheet = self.client.open_by_url(sheet_url)
            logger.info(f"Sheet already exists: {sheet.url}")

            current_time = datetime.now().strftime("%Y-%m-%d %H-%M-%S")

            if sheet_name:
                sheet_name = sheet_name[
                    :100
                ]  # The sheet name cannot be greater than 100 characters.
            worksheet_title = (
                sheet_name or f"Sheet | {current_time}"
            )  # Combine sheet_name with date and time

            # Create the new worksheet
            worksheet = sheet.add_worksheet(
                title=worksheet_title,
                rows=str(df.shape[0] + 1),
                cols=str(df.shape[1]),
            )
            logger.info(f"Created new worksheet: {worksheet.title} in {sheet.url}")

            self.resize_sheet(worksheet, df)
            set_with_dataframe(worksheet, df)

        elif sheet_name:
            sheet = self.client.create(sheet_name)
            worksheet = sheet.get_worksheet(0)  # Get the first worksheet
            self.resize_sheet(worksheet, df)
            set_with_dataframe(worksheet, df)

            # Optionally, make the sheet public
            if public:
                sheet.share(None, "anyone", "writer")

        else:
            raise ValueError("Either sheet_name or sheet_url must be provided")

        gsheet_url = sheet.url
        logger.info(f"Loaded {len(df)} into {gsheet_url}")
        return gsheet_url

    def read_gsheet(self, sheet_url: str, sheet_name: str = "Sheet1") -> pd.DataFrame:
        logger.info(f"Fetching data from {sheet_url}...")
        sheet = self.client.open_by_url(sheet_url).worksheet(sheet_name)
        data = sheet.get_all_values()
        df = pd.DataFrame(data[1:], columns=data[0], dtype=str)
        return df

    def add_to_gsheet(
        self,
        sheet_url,
        row_data,
        sheet_name="Sheet1",
    ):
        logger.info(f"Adding record to Google Sheet: {sheet_name} - {sheet_url}...")

        sheet = self.client.open_by_url(sheet_url).worksheet(sheet_name)
        sheet.append_row(row_data)

    def update_gsheet(
        self,
        sheet_url: str,
        sheet_name: str,
        df: pd.DataFrame,
        key_columns: list,
        merge_columns: list,
    ) -> None:
        logger.info(f"Updating {sheet_url}...")
        gsheet = self.client.open_by_url(sheet_url)

        try:
            sheet = gsheet.worksheet(sheet_name)
        except gspread.exceptions.WorksheetNotFound:
            logger.warning(f"Worksheet '{sheet_name}' not found, creating it")
            sheet = gsheet.add_worksheet(title=sheet_name, rows="1000", cols="26")

        # Get the existing data as a DataFrame
        sheet_df = get_as_dataframe(sheet, dtype=str)

        # Ensure key columns exist
        for column in key_columns:
            if column not in sheet_df.columns:
                logger.info(f"Key column '{column}' not found. Adding it.")
                sheet_df[column] = pd.Series(dtype=str)

        # Merge the new data with the existing data, updating where necessary
        merge_df = pd.merge(
            sheet_df, df, on=merge_columns, how="outer", suffixes=("", "_new")
        )
        for col in merge_df.columns:
            if col.endswith("_new"):
                main_col_name = col.replace("_new", "")
                merge_df[main_col_name] = merge_df[main_col_name].fillna(merge_df[col])
                merge_df.drop(columns=[col], inplace=True)

        merge_df.drop_duplicates(inplace=True)

        # Get the shape of the DataFrame
        y, x = merge_df.shape

        # Resize the worksheet to fit the DataFrame's size
        sheet.resize(rows=y + 1, cols=x)

        # Write the updated DataFrame back to the Google Sheet
        set_with_dataframe(sheet, merge_df)
