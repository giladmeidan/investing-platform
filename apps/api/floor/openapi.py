"""Prints the API's description, from which the web app's types are made."""

import json

from floor.app import app

print(json.dumps(app.openapi(), indent=2))
