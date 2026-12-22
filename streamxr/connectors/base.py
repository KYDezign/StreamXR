"""Заготовка коннекторов. StreamXR выступает MCP-клиентом: запускает или
подключается к MCP-серверу приложения и вызывает его инструменты.

Порядок внедрения: Blender, Unreal Engine, Figma, PowerPoint (затем Word, Excel).
"""
from dataclasses import dataclass, field


@dataclass
class ConnectorSpec:
    id: str
    title: str
    # Как запускать MCP-сервер приложения: команда или адрес
    command: list = field(default_factory=list)
    url: str = ""
    enabled: bool = False


class Connector:
    spec: ConnectorSpec

    def status(self) -> dict:
        return {"id": self.spec.id, "connected": False, "detail": "не реализован"}

    def list_tools(self) -> list:
        return []

    def call(self, tool: str, arguments: dict) -> dict:
        raise NotImplementedError


PLANNED = [
    ConnectorSpec("blender", "Blender"),
    ConnectorSpec("unreal", "Unreal Engine"),
    ConnectorSpec("figma", "Figma"),
    ConnectorSpec("powerpoint", "PowerPoint"),
]
