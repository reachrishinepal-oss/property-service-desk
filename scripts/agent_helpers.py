"""
PURPOSE: Shared helpers for the S05 agent experiments: a short-lived agent in your project and the function-call loop for one question.
LAYER:   Orchestration/Action
SESSION: S05
"""
from __future__ import annotations

import json
from contextlib import contextmanager

from azure.ai.projects.models import FunctionTool, PromptAgentDefinition
from openai.types.responses.response_input_param import FunctionCallOutput

from lab_helpers import DEPLOYMENT, get_openai_client
from src.core.foundry import get_project_client


def function_tool(name: str, description: str, properties: dict) -> FunctionTool:
    """A strict function tool: every property is required and no extras are allowed (the same rule as S03)."""
    return FunctionTool(
        name=name,
        description=description,
        parameters={"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False},
        strict=True,
    )


@contextmanager
def temporary_agent(name: str, instructions: str, tools: list):
    """Create an agent version in your project, hand it over, and delete that version afterwards, even if the code in between fails."""
    # AI-103 2.2.a: create_version stores the model, instructions and tools in the project as a new version of the named agent.
    project = get_project_client()
    agent = project.agents.create_version(
        agent_name=name,
        definition=PromptAgentDefinition(model=DEPLOYMENT, instructions=instructions, tools=tools),
    )
    try:
        yield agent
    finally:
        project.agents.delete_version(agent_name=agent.name, agent_version=agent.version)


def ask_agent(agent, question: str, functions: dict) -> dict:
    """Ask the agent one question in a new conversation. If it asks for a function, run it HERE and send the output back on the same conversation."""
    client = get_openai_client()
    # AI-103 2.2.a: the conversation holds the history; the agent is named in extra_body, so the call carries no instructions or tools.
    conversation = client.conversations.create()
    client.conversations.items.create(
        conversation_id=conversation.id,
        items=[{"type": "message", "role": "user", "content": question}],
    )
    reference = {"agent_reference": {"name": agent.name, "type": "agent_reference"}}
    response = client.responses.create(conversation=conversation.id, extra_body=reference, input=[])
    tokens = response.usage.input_tokens if getattr(response, "usage", None) else 0
    calls, outputs = [], []
    for item in response.output:
        if item.type == "function_call":
            # AI-103 2.2.c: the model never runs the function. This app does, and answers with the same call_id.
            arguments = json.loads(item.arguments)
            runner = functions.get(item.name)
            result = runner(**arguments) if runner else json.dumps({"error": f"no function named {item.name}"})
            calls.append({"name": item.name, "arguments": arguments, "call_id": item.call_id, "result": result})
            outputs.append(FunctionCallOutput(type="function_call_output", call_id=item.call_id, output=result))
    if outputs:
        response = client.responses.create(conversation=conversation.id, extra_body=reference, input=outputs)
        tokens += response.usage.input_tokens if getattr(response, "usage", None) else 0
    try:
        client.conversations.delete(conversation.id)
    except Exception:  # a leftover conversation is harmless; do not hide the experiment's result for it
        pass
    return {"text": response.output_text, "calls": calls, "input_tokens": tokens, "conversation_id": conversation.id}
