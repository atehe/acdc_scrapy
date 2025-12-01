import requests
import json


def send_message_to_google_chat(message, webhook_url):
    headers = {"Content-Type": "application/json; charset=UTF-8"}
    data = {"text": message}

    response = requests.post(webhook_url, headers=headers, data=json.dumps(data))
    return response.status_code
