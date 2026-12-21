"""
PURPOSE: Show that saving an agent again under the same name makes a new version, and which version answers.
LAYER:   Orchestration/Action
SESSION: S05
Concept:   agent versions in the project (what "save" does when the agent name stays the same).
Watch for: two version numbers under one agent name, and which version answers a call that names only the agent.
Run:       python scripts/try_agent_versions.py
"""
from agent_helpers import ask_agent
from azure.ai.projects.models import PromptAgentDefinition
from lab_helpers import DEPLOYMENT, title
from src.core.foundry import get_project_client

# Try changing:
NAME = "s05-version-agent"
QUESTION = "Greet me in one short sentence."
V1 = "You are a formal concierge for Contoso Living. Greet people formally."
V2 = "You are a relaxed concierge for Contoso Living. Greet people casually, in Arabic first and then English."


def main() -> None:
    project = get_project_client()
    created = []
    try:
        for label, instructions in (("version 1", V1), ("version 2", V2)):
            title(f"Create {label}")
            # AI-103 2.2.a: the same agent name with new instructions is stored as a new version, not an overwrite.
            agent = project.agents.create_version(
                agent_name=NAME, definition=PromptAgentDefinition(model=DEPLOYMENT, instructions=instructions))
            created.append(agent)
            print(f"   stored: {agent.name}, version {agent.version}")
            print(f"   answer: {ask_agent(agent, QUESTION, {})['text']}")
        title("List the versions the project holds under this name")
        print("   versions:", [version.version for version in project.agents.list_versions(agent_name=NAME)])
    finally:
        for agent in created:
            project.agents.delete_version(agent_name=agent.name, agent_version=agent.version)
        print("\n   deleted the versions this script created.")


if __name__ == "__main__":
    main()
