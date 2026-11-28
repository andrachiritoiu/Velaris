"""Export the API's generated OpenAPI contract."""

import json
from pathlib import Path


def generate_openapi(destination: Path = Path("api/openapi.json")) -> None:
    from main import app

    document = json.dumps(app.openapi(), indent=2, sort_keys=True, allow_nan=False)
    destination.write_text(document + "\n", encoding="utf-8")


if __name__ == "__main__":
    generate_openapi()
