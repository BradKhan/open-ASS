# MCP protocol support

The built-in read-only stdio MCP server supports the **2025-06-18 handshake protocol**, including initialize, notifications/initialized, tools/list and JSON-RPC 2.0. Read-only annotations, request limits, invalid request IDs, lifecycle ordering and escaped file paths are tested.

The upstream MCP specification now also includes a **2026-07-28 stateless lifecycle**. Open ASS does not yet support that new lifecycle or remote HTTP transport. Use hosts that negotiate the older handshake; do not advertise modern-protocol compatibility without SDK tests.

See [harness integration](harnesses.md) for setup. This server never grants shell, arbitrary filesystem, GitHub write, or network tools.

## Optional filesystem projection

OpenAI mcpfs is an experimental Linux FUSE/virtio-fs projection of MCP, not a replacement for native MCP or a sandbox. The pinned adapter plan is available with `python3 scripts/mcpfs_adapter.py plan --mountpoint /path/to/private/empty/directory --binary /path/to/mcpfs-fusefs`. It targets only the local read-only Open ASS stdio server. No installation, mount, network request or external tool execution occurs during planning. Actual mount compatibility remains unverified; see [portable execution](portable-execution.md).
