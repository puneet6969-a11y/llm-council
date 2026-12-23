"""Remote MCP server that lets Claude consult the LLM Council.

Served at /<MCP_SECRET>/mcp. The secret path is the only access control,
so treat the full URL like a password.
"""

import os
import re

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import PlainTextResponse

from . import config, council

# Claude gives up on a tool call after 300 seconds; these add up to 280
STAGE1_TIMEOUT = 110.0
STAGE2_TIMEOUT = 100.0
CHAIRMAN_TIMEOUT = 70.0

mcp = MCPServer("LLM Council")


def _short(model: str) -> str:
    return model.split("/")[-1]


@mcp.tool()
async def ask_council(question: str, quick: bool = False, premium: bool = False,
                      free: bool = False) -> str:
    """Ask several AI models a question and get one combined answer.

    Calls cost real money on OpenRouter unless free is set, and can take a few
    minutes, so use it only when the user asks for the council or a second opinion.
    The models see only `question`, so include all the context they need.

    Args:
        question: The full, self-contained question.
        quick: Skip the peer review (cheaper and faster).
        premium: Use the stronger, more expensive models. Set only if the user asks.
        free: Use free models (daily request limit, prompts may be logged).
            Set only if the user asks. Never send confidential material.
    """
    if not config.OPENROUTER_API_KEY:
        raise ToolError("OPENROUTER_API_KEY is not set on the server.")

    if free and premium:
        raise ToolError("Choose either free or premium, not both.")
    if free:
        models, chairman = config.FREE_COUNCIL, config.FREE_CHAIRMAN
    elif premium:
        models, chairman = config.PREMIUM_COUNCIL, config.PREMIUM_CHAIRMAN
    else:
        models, chairman = config.ECONOMY_COUNCIL, config.ECONOMY_CHAIRMAN

    answers = await council.stage1_collect_responses(question, models, STAGE1_TIMEOUT)
    if not answers:
        raise ToolError(
            "No council model answered. Check the OpenRouter key, credit and model names."
        )

    rankings, labels = [], {}
    if not quick and len(answers) > 1:
        rankings, labels = await council.stage2_collect_rankings(
            question, answers, models, STAGE2_TIMEOUT
        )

    final = await council.stage3_synthesize_final(
        question, answers, rankings, chairman, CHAIRMAN_TIMEOUT
    )

    lines = [final["response"], "", "---"]
    lines.append(f"Chairman: {_short(chairman)}")
    lines.append("Answered: " + ", ".join(_short(a["model"]) for a in answers))
    missing = [m for m in models if m not in {a["model"] for a in answers}]
    if missing:
        lines.append("No answer from: " + ", ".join(map(_short, missing)))
    ranked = council.calculate_aggregate_rankings(rankings, labels)
    if ranked:
        lines.append("Peer ranking, best first (average position): " + ", ".join(
            f"{_short(r['model'])} ({r['average_rank']})" for r in ranked
        ))
    return "\n".join(lines)


@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> PlainTextResponse:
    return PlainTextResponse("ok")


def build_app(secret: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]{24,}", secret):
        raise ValueError(
            "MCP_SECRET must be at least 24 characters: letters, digits, - or _"
        )
    return mcp.streamable_http_app(
        streamable_http_path=f"/{secret}/mcp",
        stateless_http=True,
        json_response=True,
        # Host-header checks are for local servers; this one is public
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=False
        ),
    )


if __name__ == "__main__":
    app = build_app(os.getenv("MCP_SECRET", ""))
    # access_log off so the secret path never lands in the logs
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8002")), access_log=False)
