"""Real inference through the HTTP handler. Never execute the model output."""
import json
import resource

from engine import Engine
from server import create_app

if __name__ == "__main__":
    client = create_app(Engine()).test_client()
    response = client.post("/complete", json={
        "prefix": "def area(width, height):\n    return ",
        "suffix": "\n\nassert area(3, 4) == 12",
        "limit": 16,
    })
    print(response.status_code, json.dumps(response.json))
    if response.status_code != 200 or response.json["text"].strip() not in {
        "width * height", "height * width", "width*height", "height*width"
    }:
        raise SystemExit("Check the base model, revision and FIM markers.")
    print("Peak RSS (bytes on macOS, KiB on Linux)", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
