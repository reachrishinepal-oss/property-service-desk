"""
PURPOSE: Make scanned lease pages searchable: an indexer reads them from Blob Storage, with or without OCR,
         into the same index your lease knowledge base already uses.
LAYER:   Context/Retrieval, Security/Controls (keyless sign-in)
SESSION: Lesson 12 (Microsoft module "Create a knowledge mining solution with Azure AI Search")
Run:     python scripts/lesson12_2_index_scanned_leases.py
Needs:   lesson 11's index, the two scans uploaded to the container "scanned-leases",
         STORAGE_ACCOUNT in .env, and the search service's role on the storage account (lesson page, stop 4).
"""
import os
import sys
import time

import requests

import lab_helpers  # noqa: F401  (loads your .env)
from lab_helpers import title
from lesson11_1_build_lease_knowledge import (AZURE, AZURE_SCOPE, INDEX, SEARCH, SEARCH_SCOPE, call, credential,
                                              search_url)

# ---- The lines you change in this lesson ----
USE_OCR = True                # False = only read the text layer. True = also read the picture of the page.
WORDS = "extension lead"       # words that appear only inside a scanned page
BUILDING = "Contoso Gardens"   # "" = every building
# ---------------------------------------------

STORAGE = os.getenv("STORAGE_ACCOUNT", "").strip()
CONTAINER = "scanned-leases"
NAME = "contoso-scanned-leases"          # data source and indexer
SKILLSET = "contoso-scanned-leases-ocr"


def find_storage() -> str:
    """The storage account's full Azure address. An address is not a key."""
    for subscription in call("GET", f"{AZURE}/subscriptions?api-version=2022-12-01", AZURE_SCOPE)["value"]:
        url = f"{AZURE}{subscription['id']}/providers/Microsoft.Storage/storageAccounts?api-version=2024-01-01"
        for account in call("GET", url, AZURE_SCOPE)["value"]:
            if account["name"] == STORAGE:
                return account["id"]
    print(f"   STOPPED  no storage account called {STORAGE!r} in the subscriptions you are signed in to.")
    sys.exit(1)


def query(body: dict) -> list[dict]:
    return call("POST", search_url(f"indexes('{INDEX}')/docs/search.post.search"), SEARCH_SCOPE, body)["value"]


def scanned_documents() -> list[dict]:
    everything = query({"search": "*", "top": 200, "select": "id,building,clause,content,source"})
    return [d for d in everything if (d.get("source") or "").endswith("_scan.pdf")]


def clear_last_run() -> None:
    """Start each run clean, so the two settings can be compared."""
    token = credential.get_token(SEARCH_SCOPE).token
    requests.delete(search_url(f"indexers('{NAME}')"), headers={"Authorization": f"Bearer {token}"}, timeout=60)
    old = [{"@search.action": "delete", "id": d["id"]} for d in scanned_documents()]
    if old:
        call("POST", search_url(f"indexes('{INDEX}')/docs/search.index"), SEARCH_SCOPE, {"value": old})
        time.sleep(3)


def build_data_source(storage_id: str) -> None:
    # AI-103 1.3.d, 5.1.a: where to read. "ResourceId=" means: sign in as the search service itself. No key.
    call("PUT", search_url(f"datasources('{NAME}')"), SEARCH_SCOPE, {
        "name": NAME, "type": "azureblob",
        "credentials": {"connectionString": f"ResourceId={storage_id};"}, "container": {"name": CONTAINER}})


def build_skillset() -> None:
    # BLOCK 2, THE SKILLS. AI-103 5.1.c, 5.1.d: OCR reads each picture, merge puts the words back with the text.
    call("PUT", search_url(f"skillsets('{SKILLSET}')"), SEARCH_SCOPE, {
        "name": SKILLSET, "description": "Read the words in scanned lease pages.",
        "skills": [
            {"@odata.type": "#Microsoft.Skills.Vision.OcrSkill", "context": "/document/normalized_images/*",
             "defaultLanguageCode": "en", "detectOrientation": True,
             "inputs": [{"name": "image", "source": "/document/normalized_images/*"}],
             "outputs": [{"name": "text", "targetName": "text"}]},
            {"@odata.type": "#Microsoft.Skills.Text.MergeSkill", "context": "/document",
             "insertPreTag": " ", "insertPostTag": " ",
             "inputs": [{"name": "text", "source": "/document/content"},
                        {"name": "itemsToInsert", "source": "/document/normalized_images/*/text"},
                        {"name": "offsets", "source": "/document/normalized_images/*/contentOffset"}],
             "outputs": [{"name": "mergedText", "targetName": "merged_content"}]}]})


def run_indexer() -> None:
    # BLOCK 1, THE INDEXER: read from here, run these skills, write into that index. Creating it starts it.
    indexer = {
        "name": NAME, "dataSourceName": NAME, "targetIndexName": INDEX,
        "parameters": {"configuration": {"dataToExtract": "contentAndMetadata",
                                         "imageAction": "generateNormalizedImages" if USE_OCR else "none"}},
        # Field mappings: from the FILE (its path and name) into the index.
        "fieldMappings": [
            {"sourceFieldName": "metadata_storage_path", "targetFieldName": "id",
             "mappingFunction": {"name": "base64Encode"}},
            {"sourceFieldName": "metadata_storage_name", "targetFieldName": "building",
             "mappingFunction": {"name": "extractTokenAtPosition", "parameters": {"delimiter": "_", "position": 0}}},
            {"sourceFieldName": "metadata_storage_name", "targetFieldName": "clause",
             "mappingFunction": {"name": "extractTokenAtPosition", "parameters": {"delimiter": "_", "position": 1}}},
            {"sourceFieldName": "metadata_storage_name", "targetFieldName": "source"}],
    }
    if USE_OCR:
        indexer["skillsetName"] = SKILLSET
        # Output field mappings: from a SKILL's result into the index.
        indexer["outputFieldMappings"] = [{"sourceFieldName": "/document/merged_content",
                                           "targetFieldName": "content"}]
    call("PUT", search_url(f"indexers('{NAME}')"), SEARCH_SCOPE, indexer)

    for _ in range(48):  # up to four minutes
        time.sleep(5)
        last = call("GET", search_url(f"indexers('{NAME}')/search.status"), SEARCH_SCOPE).get("lastResult") or {}
        if last.get("status") not in (None, "inProgress", "reset"):
            break
        print("   still reading ...")
    else:
        print("   STOPPED  still running after 4 minutes. Azure portal > search service > Indexers shows why.")
        sys.exit(1)
    print(f"   result: {last['status']} | files read: {last.get('itemsProcessed')} | failed: {last.get('itemsFailed')}")
    problems = [last.get("errorMessage")] + [e.get("errorMessage") for e in last.get("errors") or []]
    problems += [w.get("message") for w in last.get("warnings") or []]
    for problem in [p for p in problems if p][:3]:
        print(f"   note: {problem[:300]}")


def show_stored() -> None:
    documents = scanned_documents()
    for _ in range(4):
        if len(documents) >= 2:
            break
        time.sleep(3)  # new documents take a few seconds to show
        documents = scanned_documents()
    for document in documents:
        words = " ".join((document.get("content") or "").split())
        print(f"\n   {document['building']} | {document['clause']}")
        print(f"   characters of text stored: {len(words)}")
        print(f"   starts: {words[:110] or '(nothing)'}")
    if not documents:
        print("   no scanned document is in the index. Are both PDFs in the container?")


def show_search() -> None:
    # BLOCK 3, THE QUERY: words to find, and a filter that cuts the list to one building.
    body = {"search": WORDS, "searchMode": "all", "top": 3, "select": "building,clause,source"}
    if BUILDING:
        body["filter"] = f"building eq '{BUILDING}'"
    found = query(body)
    print(f"   words: {WORDS!r}   filter: {body.get('filter', 'none')}")
    for document in found:
        print(f"   found: {document['building']} | {document['clause']}   ({document['source']})")
    if not found:
        print("   found: nothing")


def main() -> None:
    if not SEARCH or not STORAGE:
        print("   STOPPED  .env needs SEARCH_ENDPOINT and STORAGE_ACCOUNT=<your storage account's name>.")
        sys.exit(1)
    storage_id = find_storage()
    title(f"1. READ THE SCANS   (OCR: {USE_OCR})")
    clear_last_run()
    build_data_source(storage_id)
    if USE_OCR:
        build_skillset()
    run_indexer()
    title("2. WHAT THE INDEX NOW HOLDS")
    show_stored()
    title("3. SEARCH IT")
    show_search()


if __name__ == "__main__":
    main()
