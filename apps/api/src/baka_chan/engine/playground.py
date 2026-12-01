"""Offline JSON-lines playground. Enter one tool proposal per line."""

import argparse
import json
import sys
from datetime import UTC, datetime
from uuid import uuid4

from pydantic import ValidationError

from baka_chan.agents.schemas import AgentDefinition, StructuredField, VersionRead
from baka_chan.engine.session import CollectionPolicy, Event, Rejected, Session
from baka_chan.policies.lap import LapPolicy, lap_definition
from baka_chan.policies.prompt import lap_turn, prompt_context


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent", choices=("lap", "support"), default="lap")
    parser.add_argument("--language", choices=("en", "hi"), default="en")
    parser.add_argument("--prompt", action="store_true")
    options = parser.parse_args()
    definition = (
        lap_definition(options.language)
        if options.agent == "lap"
        else AgentDefinition(
            name="Support",
            instructions="Collect a support topic.",
            allowed_tools=list(CollectionPolicy.tools),
            structured_fields=[
                StructuredField(key="topic", description="Support topic", type="string")
            ],
        )
    )
    now = datetime.now(UTC)
    session = Session(
        "local-demo",
        VersionRead(agent_id=uuid4(), version=1, created_at=now, definition=definition),
        frozenset(definition.allowed_tools),
        {"collection": CollectionPolicy, "aangan-lap-v1": LapPolicy},
    )
    if options.prompt and options.agent == "lap":
        print(
            *prompt_context(definition, session.state, "Demo Customer", now), sep="\n"
        )
    print("Stage:", session.state.stage, flush=True)
    if options.agent == "lap":
        print(lap_turn(session.state, options.language, "Demo Customer"), flush=True)
    for line in sys.stdin:
        try:
            event = Event.model_validate_json(line)
            state = session.apply(event)
            if options.agent == "lap":
                print(
                    lap_turn(session.state, options.language, "Demo Customer"),
                    flush=True,
                )
            print(
                json.dumps(
                    dict(
                        revision=state.revision,
                        stage=state.stage,
                        outcome=state.outcome,
                    )
                ),
                flush=True,
            )
        except (ValidationError, Rejected):
            print(
                "Rejected. Check the tool, arguments, permissions and revision.",
                flush=True,
            )
        if session.state.outcome:
            break
    session.close("disconnect")


if __name__ == "__main__":
    main()
