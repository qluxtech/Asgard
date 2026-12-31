import json
import os
import time
import urllib.request

BASE_URL = os.getenv("ASGARD_PUBLIC_URL", "http://127.0.0.1:8000")
THRESHOLD = int(os.getenv("ASGARD_APPROVAL_THRESHOLD_MINOR", "50000"))


def poll_high_value_orders() -> None:
    seen = set()
    while True:
        with urllib.request.urlopen(f"{BASE_URL}/v1/orders?limit=50", timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for row in data.get("items", []):
            if row["status"] == "PENDING" and row["amount_minor"] >= THRESHOLD and row["id"] not in seen:
                seen.add(row["id"])
                print(f"[ALERT] {row['id']} agent={row['agent_id']} rail={row['rail']} amount={row['amount_minor']} {row['currency']}")
        time.sleep(5)


if __name__ == "__main__":
    poll_high_value_orders()
