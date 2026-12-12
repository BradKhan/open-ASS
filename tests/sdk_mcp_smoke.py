"""External SDK handshake against an actual Open ASS MCP subprocess.

Requires mcp==2.3.0 and installed framework dependencies.
"""
import asyncio
import sys
from pathlib import Path
from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parents[1]

async def main():
    server = StdioServerParameters(command=sys.executable,
        args=[str(ROOT/"scripts/mcp_server.py")], cwd=str(ROOT))
    async with Client(server) as client:
        tools = await client.list_tools()
        expected={"openass_agent_plan","openass_context_plan","openass_skill_profiles","openass_efficiency_plan"}
        names = {tool.name for tool in tools.tools}
        assert names == expected, (names, expected)
        result=await client.call_tool("openass_agent_plan", {"role":"reviewer"})
        assert not result.is_error, result
        assert "reviewer" in str(result.content)
        plan=await client.call_tool("openass_efficiency_plan", {"role":"engineer","budget_tokens":100000})
        assert not plan.is_error, plan
        import json
        payload=json.loads("".join(getattr(item,"text","") for item in plan.content))
        assert payload["budget"]["within_budget"], payload
        print("OFFICIAL MCP SDK: subprocess handshake, discovery and tool call PASS")

if __name__ == "__main__":
    asyncio.run(main())
