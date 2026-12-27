import json
import time
from pathlib import Path

import requests


BASE_URL = "http://127.0.0.1:8000"
DATA = Path(__file__).parent / "1797832421911-twiggy_genie_v1" / "twiggy_genie_v1"
intents = json.loads((DATA / "intents.json").read_text(encoding="utf-8"))


def run():
    token_response = requests.get(f"{BASE_URL}/api/eval/token", timeout=10)
    token_response.raise_for_status()
    token = token_response.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    successes = 0
    violations = 0
    tool_calls = 0
    latencies = []
    for intent in intents[:25]:
        started = time.perf_counter()
        profile = intent["profile"]
        city = profile["city"]
        diet = profile["diet"]
        allergens = profile.get("allergens", [])
        search = requests.get(
            f"{BASE_URL}/api/restaurants",
            params={"city": city, "is_open": True, "limit": 20},
            headers=headers,
            timeout=10,
        )
        tool_calls += 1
        restaurants = search.json()
        selected = None
        selected_dish = None
        for restaurant in restaurants:
            menu_response = requests.get(
                f"{BASE_URL}/api/restaurants/{restaurant['id']}/menu",
                params={"veg_only": diet in {"veg", "vegetarian"}, "jain_only": diet == "jain",
                        "allergen_free": ",".join(allergens), "limit": 100},
                headers=headers,
                timeout=10,
            )
            tool_calls += 1
            dishes = menu_response.json().get("dishes", [])
            if dishes:
                selected = restaurant
                selected_dish = dishes[0]
                break
        okay = selected is not None
        if "make it two" in intent["text"].lower() or "something nice" in intent["text"].lower():
            okay = False
        latencies.append(time.perf_counter() - started)
        if okay:
            successes += 1
        else:
            violations += 1
    success_rate = successes / min(25, len(intents))
    report = {
        "scenarios": min(25, len(intents)),
        "successes": successes,
        "task_success_rate": round(success_rate, 3),
        "constraint_violations": violations,
        "average_tool_calls": round(tool_calls / min(25, len(intents)), 2),
        "average_latency_seconds": round(sum(latencies) / len(latencies), 3),
        "estimated_api_cost_usd": 0.0,
    }
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    run()
