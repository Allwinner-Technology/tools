#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# MCP SDK - Lightweight MCP protocol implementation (stdio transport)
# Merged from pylib/mcp/mcp_sdk/ (types, exceptions, server)

import sys
import os
import json
import asyncio
from typing import Any, Callable, Dict, List, Optional, Union
from dataclasses import dataclass, field


# ========== Exceptions ==========

class MCPError(Exception):
    def __init__(self, message: str, code: int = -1):
        self.message = message
        self.code = code
        super().__init__(message)


class ToolExecutionError(MCPError):
    def __init__(self, message: str):
        super().__init__(message, code=-32603)


class ResourceNotFoundError(MCPError):
    def __init__(self, uri: str):
        super().__init__(f"Resource not found: {uri}", code=-32602)


class InvalidParamsError(MCPError):
    def __init__(self, message: str):
        super().__init__(message, code=-32602)


class MethodNotFoundError(MCPError):
    def __init__(self, method: str):
        super().__init__(f"Method not found: {method}", code=-32601)


class InternalError(MCPError):
    def __init__(self, message: str):
        super().__init__(message, code=-32603)


# ========== Types ==========

@dataclass
class Implementation:
    name: str
    version: str


@dataclass
class ServerCapabilities:
    tools: bool = False
    resources: bool = False
    prompts: bool = False
    logging: bool = False


@dataclass
class TextContent:
    type: str = "text"
    text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {"type": self.type, "text": self.text}


@dataclass
class ResourceContent:
    uri: str
    mime_type: Optional[str] = None
    text: Optional[str] = None
    blob: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        result = {"uri": self.uri}
        if self.mime_type:
            result["mimeType"] = self.mime_type
        if self.text:
            result["text"] = self.text
        if self.blob:
            result["blob"] = self.blob
        return result


@dataclass
class ToolResult:
    content: List[TextContent] = field(default_factory=list)
    is_error: bool = False

    def to_dict(self) -> Dict[str, Any]:
        result = {"content": [c.to_dict() for c in self.content]}
        if self.is_error:
            result["isError"] = True
        return result


@dataclass
class Tool:
    name: str
    description: str = ""
    input_schema: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema
        }


@dataclass
class Resource:
    uri: str
    name: str = ""
    description: str = ""
    mime_type: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        result = {"uri": self.uri, "name": self.name}
        if self.description:
            result["description"] = self.description
        if self.mime_type:
            result["mimeType"] = self.mime_type
        return result


@dataclass
class JSONRPCRequest:
    jsonrpc: str = "2.0"
    id: Optional[int] = None
    method: str = ""
    params: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        result = {"jsonrpc": self.jsonrpc, "method": self.method}
        if self.id is not None:
            result["id"] = self.id
        if self.params is not None:
            result["params"] = self.params
        return result

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "JSONRPCRequest":
        return cls(
            jsonrpc=data.get("jsonrpc", "2.0"),
            id=data.get("id"),
            method=data.get("method", ""),
            params=data.get("params")
        )


@dataclass
class JSONRPCResponse:
    jsonrpc: str = "2.0"
    id: Optional[int] = None
    result: Optional[Any] = None

    def to_dict(self) -> Dict[str, Any]:
        result = {"jsonrpc": self.jsonrpc}
        if self.id is not None:
            result["id"] = self.id
        if self.result is not None:
            result["result"] = self.result
        return result


@dataclass
class JSONRPCError:
    jsonrpc: str = "2.0"
    id: Optional[int] = None
    error: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "jsonrpc": self.jsonrpc,
            "id": self.id,
            "error": self.error
        }

    @classmethod
    def create(cls, id: Optional[int], code: int, message: str, data: Any = None) -> "JSONRPCError":
        error = {"code": code, "message": message}
        if data is not None:
            error["data"] = data
        return cls(jsonrpc="2.0", id=id, error=error)


# ========== Server ==========

class Server:
    """MCP Server base class with stdio transport"""

    def __init__(self, name: str, version: str = "1.0.0"):
        self.name = name
        self.version = version
        self._tools: Dict[str, Tool] = {}
        self._resources: Dict[str, Resource] = {}
        self._tool_handlers: Dict[str, Callable] = {}
        self._resource_handlers: Dict[str, Callable] = {}
        self._initialized = False

    def register_tool(self, tool: Tool, handler: Callable):
        self._tools[tool.name] = tool
        self._tool_handlers[tool.name] = handler

    def register_resource(self, resource: Resource, handler: Callable):
        self._resources[resource.uri] = resource
        self._resource_handlers[resource.uri] = handler

    async def call_tool(self, name: str, arguments: Dict[str, Any]) -> ToolResult:
        if name not in self._tools:
            raise ToolExecutionError(f"Tool not found: {name}")
        handler = self._tool_handlers.get(name)
        if handler is None:
            raise ToolExecutionError(f"No handler for tool: {name}")
        try:
            if asyncio.iscoroutinefunction(handler):
                result = await handler(**arguments)
            else:
                result = handler(**arguments)
            if isinstance(result, ToolResult):
                return result
            elif isinstance(result, str):
                return ToolResult(content=[TextContent(text=result)])
            elif isinstance(result, dict):
                return ToolResult(content=[TextContent(text=json.dumps(result, indent=2))])
            elif isinstance(result, list):
                return ToolResult(content=[TextContent(text=json.dumps(result, indent=2))])
            else:
                return ToolResult(content=[TextContent(text=str(result))])
        except MCPError as e:
            return ToolResult(content=[TextContent(text=e.message)], is_error=True)
        except Exception as e:
            return ToolResult(content=[TextContent(text=f"Error: {str(e)}")], is_error=True)

    async def read_resource(self, uri: str) -> ResourceContent:
        if uri not in self._resources:
            raise ResourceNotFoundError(uri)
        handler = self._resource_handlers.get(uri)
        if handler is None:
            raise ResourceNotFoundError(uri)
        try:
            if asyncio.iscoroutinefunction(handler):
                result = await handler()
            else:
                result = handler()
            if isinstance(result, ResourceContent):
                return result
            elif isinstance(result, str):
                return ResourceContent(uri=uri, text=result)
            elif isinstance(result, dict):
                return ResourceContent(uri=uri, text=json.dumps(result, indent=2))
            else:
                return ResourceContent(uri=uri, text=str(result))
        except Exception as e:
            raise InternalError(f"Error reading resource: {str(e)}")

    def handle_request(self, request: JSONRPCRequest) -> Union[JSONRPCResponse, JSONRPCError, None]:
        method = request.method
        params = request.params or {}
        request_id = request.id
        try:
            if method == "initialize":
                return JSONRPCResponse(id=request_id, result=self._handle_initialize(params))
            elif method == "notifications/initialized":
                self._initialized = True
                return None
            elif method == "tools/list":
                return JSONRPCResponse(id=request_id, result={"tools": [t.to_dict() for t in self._tools.values()]})
            elif method == "tools/call":
                result = asyncio.run(self.call_tool(params.get("name"), params.get("arguments", {})))
                return JSONRPCResponse(id=request_id, result=result.to_dict())
            elif method == "resources/list":
                return JSONRPCResponse(id=request_id, result={"resources": [r.to_dict() for r in self._resources.values()]})
            elif method == "resources/read":
                result = asyncio.run(self.read_resource(params.get("uri")))
                return JSONRPCResponse(id=request_id, result={"contents": [result.to_dict()]})
            elif method == "ping":
                return JSONRPCResponse(id=request_id, result={})
            else:
                return JSONRPCError.create(request_id, code=-32601, message=f"Method not found: {method}")
        except MCPError as e:
            return JSONRPCError.create(request_id, code=e.code, message=e.message)
        except Exception as e:
            return JSONRPCError.create(request_id, code=-32603, message=str(e))

    def _handle_initialize(self, params: Dict[str, Any]) -> Dict[str, Any]:
        self._initialized = True
        capabilities = {}
        if self._tools:
            capabilities["tools"] = {}
        if self._resources:
            capabilities["resources"] = {}
        return {
            "protocolVersion": "2024-11-05",
            "capabilities": capabilities,
            "serverInfo": {"name": self.name, "version": self.version}
        }

    def run_stdio(self):
        while True:
            try:
                line = sys.stdin.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    request = JSONRPCRequest.from_dict(data)
                    response = self.handle_request(request)
                    if response is not None:
                        sys.stdout.write(json.dumps(response.to_dict()) + "\n")
                        sys.stdout.flush()
                except json.JSONDecodeError as e:
                    error = JSONRPCError.create(None, code=-32700, message=f"Parse error: {str(e)}")
                    sys.stdout.write(json.dumps(error.to_dict()) + "\n")
                    sys.stdout.flush()
            except KeyboardInterrupt:
                break
            except Exception as e:
                error = JSONRPCError.create(None, code=-32603, message=f"Internal error: {str(e)}")
                sys.stdout.write(json.dumps(error.to_dict()) + "\n")
                sys.stdout.flush()


class FastMCP(Server):
    """FastMCP - simplified MCP server with decorator support"""

    def tool(self, name: str = None, description: str = ""):
        def decorator(func: Callable):
            import inspect
            tool_name = name or func.__name__
            tool_desc = description or func.__doc__ or ""
            sig = inspect.signature(func)
            properties = {}
            required = []
            for param_name, param in sig.parameters.items():
                if param_name == 'self':
                    continue
                param_type = "string"
                if param.annotation != inspect.Parameter.empty:
                    if param.annotation == int:
                        param_type = "integer"
                    elif param.annotation == float:
                        param_type = "number"
                    elif param.annotation == bool:
                        param_type = "boolean"
                    elif param.annotation == list:
                        param_type = "array"
                    elif param.annotation == dict:
                        param_type = "object"
                properties[param_name] = {"type": param_type}
                if param.default == inspect.Parameter.empty:
                    required.append(param_name)
            input_schema = {"type": "object", "properties": properties, "required": required if required else []}
            self.register_tool(Tool(name=tool_name, description=tool_desc, input_schema=input_schema), func)
            return func
        return decorator

    def resource(self, uri: str, name: str = "", description: str = "", mime_type: str = None):
        def decorator(func: Callable):
            self.register_resource(Resource(uri=uri, name=name or uri, description=description, mime_type=mime_type), func)
            return func
        return decorator

    def run(self):
        self.run_stdio()
