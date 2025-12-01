import json
import time


class Metadata:
    def __init__(self, json_source):
        if isinstance(json_source, str):
            self.json_source = json.loads(json_source)
        else:
            self.json_source = json_source

    def wrapper(self):
        if "cube_metadata" not in self.json_source:
            json_dict = {}
            json_dict["cube_metadata"] = {}
            json_dict["data"] = self.json_source
        else:
            json_dict = self.json_source
        return json_dict

    def add_custom_metadata(self, **kwargs):
        self.json_source = self.wrapper()
        override = kwargs.get("override", False)
        for key, value in kwargs.items():
            if not self.json_source["cube_metadata"].get(key):
                self.json_source["cube_metadata"][key] = value

            if override:
                self.json_source["cube_metadata"][key] = value

    def add_timestamp(self):
        ts = time.time()
        self.add_custom_metadata(snapshot_timestamp=float(ts))

    def add_channel(self, channel):
        self.add_custom_metadata(channel=channel)
