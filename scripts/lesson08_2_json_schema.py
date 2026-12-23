"""
PURPOSE: Ask for the same ticket as json_object and as json_schema, and let a program decide which replies it can use.
LAYER:   Intelligence
SESSION: Lesson 8 (Microsoft module "Integrate custom tools into your agent"; json_schema comes from the course extras)
Run:     python scripts/lesson08_2_json_schema.py
"""
import json

from lab_helpers import DEPLOYMENT, get_openai_client, title

# ---- The line you change in this lesson ----
ALLOWED = ["plumbing", "electrical"]   # delete "hvac" and run again
# --------------------------------------------

MESSAGE = "The AC in unit 102, Contoso Heights A, is blowing warm air and it is 44 degrees outside."
RUNS = 3
ASK = f"Turn this message into JSON with three fields: category, urgency and unit_number.\n\nMessage: {MESSAGE}"

SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": ALLOWED},
        "urgency": {"type": "string", "enum": ["emergency", "urgent", "routine"]},
        "unit_number": {"type": "string"},
    },
    "required": ["category", "urgency", "unit_number"],
    "additionalProperties": False,
}

# AI-103 4.1.a: json_object promises valid JSON. json_schema with strict promises these fields and these words.
WAYS = {
    "json_object": {"type": "json_object"},
    "json_schema": {"type": "json_schema", "name": "ticket", "schema": SCHEMA, "strict": True},
}


def main() -> None:
    client = get_openai_client()
    for name, text_format in WAYS.items():
        title(name)
        for run in range(1, RUNS + 1):
            reply = client.responses.create(model=DEPLOYMENT, input=ASK, text={"format": text_format}).output_text
            card = json.loads(reply)
            usable = card.get("category") in ALLOWED and card.get("urgency") in SCHEMA["properties"]["urgency"]["enum"]
            print(f"   run {run}: category={card.get('category')!r}  urgency={card.get('urgency')!r}"
                  f"  ->  {'my program can use it' if usable else 'MY PROGRAM CANNOT USE IT'}")


if __name__ == "__main__":
    main()
