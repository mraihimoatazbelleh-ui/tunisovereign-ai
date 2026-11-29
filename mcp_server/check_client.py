"""Verifie que le serveur MCP repond : liste les tools, resources et prompts,
puis appelle les tools. Lancer depuis la racine : python mcp_server/check_client.py"""
import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ALLOCATION_CASES = (
    {"governorate": "Kasserine", "current_metric_value": 28.4},
    {"governorate": "Sidi Bouzid", "current_metric_value": 28.4,
     "requested_units": 5000},
)


async def main():
    params = StdioServerParameters(
        command=sys.executable, args=["mcp_server/tunisovereign_mcp.py"]
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            templates = await session.list_resource_templates()
            prompts = await session.list_prompts()
            print("Tools     :", [t.name for t in tools.tools])
            print("Resources :", [t.uriTemplate for t in templates.resourceTemplates])
            print("Prompts   :", [p.name for p in prompts.prompts])
            for args in ALLOCATION_CASES:
                result = await session.call_tool(
                    "calculate_sovereign_quota_allocation", args)
                print("Allocation:", result.content[0].text)
            result = await session.call_tool("get_recent_anomalies", {"limit": 3})
            print("Anomalies :", result.content[0].text)


asyncio.run(main())