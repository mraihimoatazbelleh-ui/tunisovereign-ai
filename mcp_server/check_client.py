"""Verifie que le serveur MCP repond : liste les tools, resources et prompts,
puis appelle un tool. Lancer depuis la racine : python mcp_server/check_client.py"""
import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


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
            result = await session.call_tool(
                "calculate_sovereign_quota_allocation",
                {"governorate": "Kasserine", "current_metric_value": 28.4},
            )
            print("Appel tool:", result.content[0].text)


asyncio.run(main())