"""Verifie les tools, resources et prompts du serveur MCP.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ALLOCATION_CASES = (
    {"governorate": "Kasserine", "current_metric_value": 28.4},
    {
        "governorate": "Sidi Bouzid",
        "current_metric_value": 28.4,
        "requested_units": 5000,
    },
)


async def main():
    params = StdioServerParameters(
        command=sys.executable,
        args=["mcp_server/tunisovereign_mcp.py"],
    )

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            templates = await session.list_resource_templates()
            prompts = await session.list_prompts()

            tool_names = [tool.name for tool in tools.tools]
            resource_uris = [
                resource.uriTemplate
                for resource in templates.resourceTemplates
            ]

            print("Tools     :", tool_names)
            print("Resources :", resource_uris)
            print("Prompts   :", [prompt.name for prompt in prompts.prompts])

            assert len(tool_names) == 2, "Le serveur doit exposer 2 tools."
            assert len(resource_uris) == 2, (
                "Le serveur doit exposer 2 resources."
            )

            print("\nVerification tools/resources : OK")

            for args in ALLOCATION_CASES:
                result = await session.call_tool(
                    "calculate_sovereign_quota_allocation", args
                )
                print("Allocation:", result.content[0].text)

            result = await session.call_tool(
                "get_recent_anomalies", {"limit": 3}
            )
            print("Anomalies :", result.content[0].text)

            telemetry = await session.read_resource(
                "tunisovereign://governorate/Kasserine/recent-telemetry"
            )
            print("Telemetry :", telemetry.contents[0].text)


asyncio.run(main())
