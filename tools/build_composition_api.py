"""Export the exact request and OpenAPI schemas that the local MCP server publishes."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
# Repository snapshots must be identical on every developer's machine.
if __name__ == "__main__":
    os.environ["CUELODY_LANG"] = "en"
import composition_contract as contract

if __name__ == "__main__":
    for topic, name in (("request", "request.schema.json"), ("openapi", "openapi.json")):
        data = json.dumps(contract.schema(topic), ensure_ascii=False, indent=2, allow_nan=False)
        (contract.DOCS / name).write_text(data + "\n", encoding="utf8", newline="\n")
