"""
Sandbox Artifact API 请求/响应 DTO。

定义 SandboxArtifact 相关的 Pydantic schema，
包含产物列表响应和单个文件内容响应。
"""

import datetime
import uuid

from pydantic import BaseModel

from app.models.sandbox_artifact import SecurityLevel


class ArtifactResponse(BaseModel):
    """
    单个沙箱产物的响应体。

    属性：
        id: 产物 UUID 主键。
        file_path: 沙箱内相对路径。
        file_name: 文件名称。
        language: 编程语言标识，用于前端语法高亮。
        security_level: 文件安全等级。
        created_at: 创建时间。
    """

    id: uuid.UUID
    file_path: str
    file_name: str
    language: str | None = None
    security_level: SecurityLevel
    created_at: datetime.datetime

    model_config = {"from_attributes": True}


class ArtifactListResponse(BaseModel):
    """
    沙箱产物列表的响应体。

    属性：
        items: 产物响应列表。
        total: 符合条件的产物总数。
    """

    items: list[ArtifactResponse]
    total: int


class ArtifactContentResponse(BaseModel):
    """
    沙箱产物文件内容的响应体。

    属性：
        id: 产物 UUID 主键。
        file_name: 文件名称。
        language: 编程语言标识。
        content: 文件内容文本。
    """

    id: uuid.UUID
    file_name: str
    language: str | None = None
    content: str | None = None

    model_config = {"from_attributes": True}
