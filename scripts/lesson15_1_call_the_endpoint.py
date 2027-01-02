"""
PURPOSE: Call your saved agent at its own address, as any other application would.
LAYER:   Integration/Experience
SESSION: Lesson 15 (publishing channels)
Run:     python scripts/lesson15_1_call_the_endpoint.py   (change QUESTION and run it again)
Touches: one call to contoso-concierge. Nothing is created, published or saved.
"""
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from openai import OpenAI

from lab_helpers import ENTRA_SCOPE, PROJECT_ENDPOINT, title
from src.core.config import CONCIERGE_NAME

# ---- The line you change in this lesson ----
QUESTION = "What are the quiet hours? I live in Contoso Gardens."
# then: "Please raise a ticket: my kitchen tap is leaking. Contoso Gardens, unit 12."
# --------------------------------------------

# THE BLOCK OF THIS LESSON. AI-103 2.2.a: the agent has its own address. No model, instructions or tools are sent.
ADDRESS = f"{PROJECT_ENDPOINT.rstrip('/')}/agents/{CONCIERGE_NAME}/endpoint/protocols/openai"
client = OpenAI(
    base_url=ADDRESS,
    api_key=get_bearer_token_provider(DefaultAzureCredential(), ENTRA_SCOPE),  # a sign-in token, not a key
    default_query={"api-version": "v1"},
)


def main() -> None:
    title("Address")
    print(ADDRESS + "/responses")
    title("You ask")
    print(QUESTION)
    response = client.responses.create(input=QUESTION)
    title("The agent answers")
    print(response.output_text.strip() or "(no text yet)")
    asked = [item for item in response.output if item.type == "function_call"]
    if asked:
        title("It wants the caller to run")
        for call in asked:
            print(f"{call.name}  {call.arguments}")
        print("This script has no such function, so nothing ran and nothing was written.")


if __name__ == "__main__":
    main()
