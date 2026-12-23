"""Chat with Genie in the terminal.

Run from the project root:  python backend/try_genie.py https://your-server.vercel.app
"""

import json
import sys

import httpx2

PROFILE = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}


def main(server: str) -> None:
    http = httpx2.Client(timeout=120)
    token = http.post(f"{server}/api/eval/token", json=PROFILE).raise_for_status().json()["token"]
    http.headers["Authorization"] = f"Bearer {token}"
    print(f"You are a new test user: {PROFILE}")
    print("Type a message and press Enter. Type 'quit' to stop.")
    conversation_id = None
    while (message := input("\nYou: ").strip()) not in ("quit", "exit"):
        if not message:
            continue
        body = {"message": message, "conversation_id": conversation_id}
        print("Genie: ", end="")
        with http.stream("POST", f"{server}/api/chat", json=body) as response:
            if response.status_code != 200:
                print(response.read().decode())
                continue
            for line in response.iter_lines():
                if not line.startswith("data: "):
                    continue
                event = json.loads(line[6:])
                if event["type"] == "start":
                    conversation_id = event["conversation_id"]
                elif event["type"] == "text":
                    print(event["text"], end="", flush=True)
                elif event["type"] == "step":
                    print(f"\n   [{'ok' if event['ok'] else 'refused'}] {event['text']}")
                elif event["type"] == "error":
                    print(event["message"])
                elif event["type"] == "done":
                    used = event["usage"]
                    print(f"\n   ({used['model_calls']} AI calls, models: {set(used['models'])})")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python backend/try_genie.py https://your-server.vercel.app")
    main(sys.argv[1].rstrip("/"))
