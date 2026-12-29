"""
PURPOSE: Microsoft's search client for the travel brochures (exercise 04), signed in as you instead of with a key.
LAYER:   Context/Retrieval, Security/Controls (keyless sign-in)
SESSION: Lesson 12 (Microsoft module "Create a knowledge mining solution with Azure AI Search")
Run:     python scripts/lesson12_1_search_brochures.py
Needs:   pip install azure-search-documents==12.1.0, SEARCH_ENDPOINT in .env, and the index "margies-index".
"""
import os

from azure.identity import DefaultAzureCredential
from azure.search.documents import SearchClient

import lab_helpers  # noqa: F401  (loads your .env)

# ---- The line you change in this lesson ----
FILTER = None   # then try: "metadata_storage_size lt 380000"
# --------------------------------------------

INDEX = "margies-index"   # if you gave the wizard another prefix, put that name here


def main() -> None:
    endpoint = os.getenv("SEARCH_ENDPOINT", "").strip()
    if not endpoint:
        print("   STOPPED  .env needs SEARCH_ENDPOINT (lesson 11, step A).")
        return
    # Microsoft uses AzureKeyCredential(query_key) here. This is the only change.
    search_client = SearchClient(endpoint, INDEX, DefaultAzureCredential())

    while True:
        query_text = input("\nEnter a query (or type 'quit' to exit): ").strip()
        if query_text.lower() == "quit":
            break
        if not query_text:
            continue
        try:
            # AI-103 5.1.b: words to find, a filter to cut the list down, the fields to bring back.
            found = search_client.search(
                search_text=query_text,
                filter=FILTER,
                select=["title", "locations", "persons", "keyPhrases"],
                include_total_count=True,
            )
            documents = list(found)
            print(f"\nSearch returned {found.get_count()} documents   (filter: {FILTER})")
            for document in documents:
                print(f"\nDocument: {document['title']}")
                print(f"   places:  {', '.join((document.get('locations') or [])[:6])}")
                print(f"   people:  {', '.join((document.get('persons') or [])[:6])}")
                print(f"   phrases: {', '.join((document.get('keyPhrases') or [])[:6])}")
        except Exception as error:  # show the reason and keep the loop alive
            print(f"   ERROR  {type(error).__name__}: {str(error)[:400]}")


if __name__ == "__main__":
    main()
