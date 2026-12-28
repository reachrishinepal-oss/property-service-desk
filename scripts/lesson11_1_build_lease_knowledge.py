"""
PURPOSE: Build a Foundry IQ knowledge base over Contoso's sample leases, then ask it a question with no chat model involved.
LAYER:   Context/Retrieval, Security/Controls (keyless sign-in)
SESSION: Lesson 11 (Microsoft module "Build knowledge-enhanced AI agents with Foundry IQ")
Run:     python scripts/lesson11_1_build_lease_knowledge.py   (again to rebuild; nothing is duplicated)
Needs:   SEARCH_ENDPOINT in .env, and your two roles on the search service (lesson page, stop 4).
"""
import os
import re
import sys
import time

import requests
from azure.identity import DefaultAzureCredential

from lab_helpers import PROJECT_ENDPOINT, REPO_ROOT, RESOURCE, title

# ---- The line you change in this lesson ----
QUESTION = "Who pays when the air conditioning compressor fails?"
# --------------------------------------------

SEARCH = os.getenv("SEARCH_ENDPOINT", "").strip().rstrip("/")
INDEX, SOURCE, BASE = "contoso-leases", "contoso-leases-source", "contoso-leases"
CONNECTION = "contoso-leases-kb"
SEARCH_API = "2026-10-01"
MCP_URL = f"{SEARCH}/knowledgebases/{BASE}/mcp?api-version=2026-11-01-preview"  # the version Microsoft's connect page uses
SEARCH_SCOPE = "https://search.azure.com/.default"
AZURE_SCOPE = "https://management.azure.com/.default"
AZURE = "https://management.azure.com"
credential = DefaultAzureCredential()


def call(method: str, url: str, scope: str, body: dict | None = None) -> dict:
    """One request to Azure, signed in with your own identity. No keys."""
    headers = {"Authorization": f"Bearer {credential.get_token(scope).token}", "Prefer": "return=representation"}
    answer = requests.request(method, url, headers=headers, json=body, timeout=60)
    if not answer.ok:
        print(f"\n   STOPPED  {answer.status_code} on {method} {url.split('?')[0]}\n   {answer.text[:400]}")
        if answer.status_code in (401, 403):
            print("   This is a permission refusal. On the search service: is API access control set to Both, and do you have\n"
                  "   Search Service Contributor and Search Index Data Contributor? A new role can take 10 minutes to work.")
        sys.exit(1)
    return answer.json() if answer.content else {}


def read_clauses() -> list[dict]:
    """One search document per clause, so an answer can name the clause it came from."""
    clauses = []
    for path in sorted((REPO_ROOT / "data" / "leases").glob("*.md")):
        parts = path.read_text(encoding="utf-8").split("\n## ")
        building = re.search(r"^Building: (.+)$", parts[0], re.M).group(1)
        for part in parts[1:]:
            heading, text = part.split("\n", 1)
            number = heading.split(".")[0]
            clauses.append({"@search.action": "mergeOrUpload", "id": f"{path.stem}-{number}", "building": building,
                            "clause": heading, "content": text.strip(), "source": path.name})
    return clauses


def search_url(path: str) -> str:
    return f"{SEARCH}/{path}?api-version={SEARCH_API}"


def build_index() -> None:
    words = {"type": "Edm.String", "searchable": True, "retrievable": True}
    # AI-103 5.1.a: an index is a table that search can read: fields, and which of them carry the meaning.
    call("PUT", search_url(f"indexes('{INDEX}')"), SEARCH_SCOPE, {
        "name": INDEX,
        "fields": [{"name": "id", "type": "Edm.String", "key": True},
                   {"name": "building", **words, "filterable": True}, {"name": "clause", **words},
                   {"name": "content", **words}, {"name": "source", "type": "Edm.String"}],
        "semantic": {"defaultConfiguration": "lease-meaning", "configurations": [{"name": "lease-meaning", "prioritizedFields": {
            "titleField": {"fieldName": "clause"}, "prioritizedContentFields": [{"fieldName": "content"}],
            "prioritizedKeywordsFields": [{"fieldName": "building"}]}}]}})
    clauses = read_clauses()
    result = call("POST", search_url(f"indexes('{INDEX}')/docs/search.index"), SEARCH_SCOPE, {"value": clauses})
    saved = sum(1 for item in result["value"] if item["status"])
    print(f"   index {INDEX}: {saved} of {len(clauses)} clauses saved")


def build_knowledge_base() -> None:
    # AI-103 1.1.d, 5.1.e: a knowledge SOURCE says where to look. A knowledge BASE is what agents ask.
    call("PUT", search_url(f"knowledgesources('{SOURCE}')"), SEARCH_SCOPE, {
        "name": SOURCE, "kind": "searchIndex", "description": "Contoso Living standard lease terms, one record per clause, by building.",
        "searchIndexParameters": {"searchIndexName": INDEX, "semanticConfigurationName": "lease-meaning",
                                  "sourceDataFields": [{"name": n} for n in ("building", "clause", "content", "source")]}})
    # "minimal" and "extractiveData": no model plans the search or writes an answer. You get the passages back.
    call("PUT", search_url(f"knowledgebases('{BASE}')"), SEARCH_SCOPE, {
        "name": BASE, "knowledgeSources": [{"name": SOURCE}],
        "retrievalReasoningEffort": {"kind": "minimal"}, "outputMode": "extractiveData"})
    print(f"   knowledge base {BASE}: ready")


def azure_list(url: str):
    """Azure can hand back a list in pages. Read them all."""
    while url:
        page = call("GET", url, AZURE_SCOPE)
        yield from page.get("value", [])
        url = page.get("nextLink")


def find_project() -> dict:
    """Look up your project's full Azure address and the name of its own identity."""
    project_name = PROJECT_ENDPOINT.rstrip("/").split("/")[-1]
    seen = []
    for subscription in azure_list(f"{AZURE}/subscriptions?api-version=2022-12-01"):
        url = f"{AZURE}{subscription['id']}/providers/Microsoft.CognitiveServices/accounts?api-version=2025-06-01"
        found = []
        for account in azure_list(url):
            names = (account["name"].lower(), str(account.get("properties", {}).get("customSubDomainName")).lower())
            if RESOURCE.lower() in names:
                return call("GET", f"{AZURE}{account['id']}/projects/{project_name}?api-version=2025-06-01", AZURE_SCOPE)
            found.append(account["name"])
        seen.append(f"{subscription.get('displayName')}: {', '.join(found) or 'no Foundry resources'}")
    print(f"   STOPPED  no Foundry resource called {RESOURCE} here. What this sign-in can see:")
    for line in seen or ["no subscriptions at all"]:
        print(f"   - {line}")
    sys.exit(1)


def connect_project(project: dict) -> None:
    # AI-103 1.3.d: the connection says "sign in as the project's own identity". No key is stored anywhere.
    call("PUT", f"{AZURE}{project['id']}/connections/{CONNECTION}?api-version=2025-10-01-preview", AZURE_SCOPE, {
        "name": CONNECTION, "type": "Microsoft.MachineLearningServices/workspaces/connections",
        "properties": {"authType": "ProjectManagedIdentity", "category": "RemoteTool", "target": MCP_URL,
                       "isSharedToAll": True, "audience": "https://search.azure.com/", "metadata": {"ApiType": "Azure"}}})
    print(f"   connection {CONNECTION}: your project can now reach the knowledge base")
    if not project.get("identity"):
        print("   WARNING: your project has no identity of its own. In the Azure portal: project > Identity > turn it On.")


def ask(question: str) -> list[dict]:
    """Ask the knowledge base directly. It returns passages; nothing writes a sentence."""
    result = call("POST", search_url(f"knowledgebases('{BASE}')/retrieve"), SEARCH_SCOPE, {
        "intents": [{"type": "semantic", "search": question}],
        "retrievalReasoningEffort": {"kind": "minimal"}, "outputMode": "extractiveData",
        "knowledgeSourceParams": [{"knowledgeSourceName": SOURCE, "kind": "searchIndex",
                                   "includeReferences": True, "includeReferenceSourceData": True}]})
    return [ref["sourceData"] for ref in result.get("references", []) if ref.get("sourceData")]


def main() -> None:
    if not SEARCH.startswith("https://") or "<" in SEARCH:
        print("   STOPPED  add SEARCH_ENDPOINT=https://<your-search-service>.search.windows.net to capstone/.env")
        sys.exit(1)
    title("1. THE INDEX")
    build_index()
    title("2. THE KNOWLEDGE BASE")
    build_knowledge_base()
    title("3. THE CONNECTION FROM YOUR PROJECT")
    connect_project(find_project())
    title("4. ASK IT, WITH NO CHAT MODEL")
    print(f"   question: {QUESTION}")
    passages = ask(QUESTION)
    if not passages:
        time.sleep(5)  # a brand new index can need a few seconds
        passages = ask(QUESTION)
    for passage in passages[:3]:
        print(f"\n   {passage.get('building')} | clause {passage.get('clause')}\n   {passage.get('content')}")
    if not passages:
        print("   nothing came back")
    print(f"\nPut this line in capstone/.env:\nLEASE_KB_CONNECTION={CONNECTION}")


if __name__ == "__main__":
    main()
