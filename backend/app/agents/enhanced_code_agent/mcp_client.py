import asyncio
import json
import os
import logging
from typing import Dict, Any, List, Optional
from contextlib import asynccontextmanager

# Try to import MCP SDK
try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    MCP_AVAILABLE = True
except ImportError:
    MCP_AVAILABLE = False
    print("⚠️ MCP package not installed. Run: pip install mcp")
    
logger = logging.getLogger(__name__)


class MCPToolClient:
    """
    MCP Client for connecting to various MCP servers via stdio
    """
    
    def __init__(self):
        self.servers = {}
        self.active_sessions = {}
    
    @asynccontextmanager
    async def connect_server(self, name: str, command: str, args: List[str], env: Dict = None):
        """
        Connect to an MCP server via stdio
        
        Example:
            async with mcp_client.connect_server(
                "terraform",
                "uvx",
                ["terraform-mcp-server"],
                env={"AWS_REGION": "us-east-1"}
            ) as tools:
                # Use tools
        """
        if not MCP_AVAILABLE:
            logger.warning(f"MCP not available, skipping connection to {name}")
            yield {'session': None, 'tools': [], 'call_tool': lambda *args, **kwargs: {'error': 'MCP not available'}}
            return
        
        server_params = StdioServerParameters(
            command=command,
            args=args,
            env=env or {}
        )
        
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                
                # List available tools
                tools_result = await session.list_tools()
                tools = [tool.model_dump() for tool in tools_result.tools]
                
                logger.info(f"Connected to MCP server '{name}' with {len(tools)} tools")
                
                # Store session
                self.active_sessions[name] = session
                
                yield {
                    'session': session,
                    'tools': tools,
                    'call_tool': lambda tool_name, args: self._call_tool(name, tool_name, args)
                }
                
                # Cleanup
                self.active_sessions.pop(name, None)
    
    async def _call_tool(self, server_name: str, tool_name: str, arguments: Dict) -> Dict:
        """Call a tool on a specific server"""
        session = self.active_sessions.get(server_name)
        if not session:
            return {'error': f'Server {server_name} not connected'}
        
        try:
            result = await session.call_tool(tool_name, arguments)
            return result.model_dump()
        except Exception as e:
            return {'error': str(e)}


class TerraformMCPClient:
    """Specialized client for Terraform MCP server"""
    
    def __init__(self):
        self.mcp_client = MCPToolClient()
        self._tools = None
        self._session = None
    
    @asynccontextmanager
    async def connect(self):
        """Connect to Terraform MCP server"""
        if not MCP_AVAILABLE:
            logger.warning("Terraform MCP not available")
            yield self
            return
            
        async with self.mcp_client.connect_server(
            name="terraform",
            command="npx",
            args=["-y", "@modelcontextprotocol/server-terraform"],
            env={
                "TF_REGISTRY_TOKEN": os.getenv("TF_REGISTRY_TOKEN", ""),
                "AWS_REGION": os.getenv("AWS_DEFAULT_REGION", "us-east-1")
            }
        ) as connection:
            self._tools = connection['tools']
            self._session = connection['session']
            self._call_tool = connection['call_tool']
            yield self
    
    async def generate_code(self, requirements: str, provider: str = "aws") -> Dict:
        """Generate Terraform code using MCP"""
        if not hasattr(self, '_session') or not self._session:
            return {'success': False, 'error': 'Not connected', 'fallback': True}
        
        available_tools = [t['name'] for t in self._tools] if self._tools else []
        
        if 'generate_code' in available_tools:
            result = await self._call_tool('generate_code', {
                'requirements': requirements,
                'provider': provider
            })
            return self._parse_result(result)
        else:
            return {
                'success': False,
                'error': f'No generate_code tool available. Available: {available_tools}',
                'fallback': True
            }
    
    async def validate_code(self, code: str) -> Dict:
        """Validate Terraform code"""
        if not hasattr(self, '_session') or not self._session:
            return {'valid': True, 'warning': 'MCP not available'}
        
        available_tools = [t['name'] for t in self._tools] if self._tools else []
        
        if 'validate' in available_tools:
            result = await self._call_tool('validate', {'code': code})
            return self._parse_result(result)
        
        return {'valid': True, 'warning': 'Validation not available'}
    
    def _parse_result(self, result: Dict) -> Dict:
        """Parse MCP result"""
        if 'error' in result:
            return {'success': False, 'error': result['error']}
        
        if 'content' in result:
            for content in result['content']:
                if content['type'] == 'text':
                    try:
                        return json.loads(content['text'])
                    except:
                        return {'success': True, 'output': content['text']}
        
        return {'success': True, 'result': result}


class FetchMCPClient:
    """Client for web fetching MCP server"""
    
    def __init__(self):
        self.mcp_client = MCPToolClient()
    
    @asynccontextmanager
    async def connect(self):
        """Connect to fetch MCP server"""
        if not MCP_AVAILABLE:
            yield self
            return
            
        async with self.mcp_client.connect_server(
            name="fetch",
            command="uvx",
            args=["mcp-server-fetch"],
            env={}
        ) as connection:
            self._tools = connection['tools']
            self._call_tool = connection['call_tool']
            yield self
    
    async def fetch_url(self, url: str) -> Dict:
        """Fetch content from a URL"""
        if not hasattr(self, '_call_tool'):
            return {'success': False, 'error': 'Not connected'}
        
        result = await self._call_tool('fetch', {'url': url})
        return self._parse_result(result)
    
    def _parse_result(self, result: Dict) -> Dict:
        """Parse fetch result"""
        if 'error' in result:
            return {'success': False, 'error': result['error']}
        
        if 'content' in result:
            for content in result['content']:
                if content['type'] == 'text':
                    return {'success': True, 'content': content['text']}
        return {'success': False, 'error': 'No content returned'}