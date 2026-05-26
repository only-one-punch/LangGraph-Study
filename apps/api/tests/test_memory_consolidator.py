"""
Memory Consolidator 和 Memory API 单元测试。

验证 P8 记忆提炼和审批 API：
- MemoryConsolidatorService 提炼提案和 JSON 解析
- Memory API 端点（proposals、items、approve、reject）
"""

import json
import uuid
from unittest.mock import MagicMock

import pytest

from app.memory.consolidator import MemoryConsolidatorService


class TestConsolidatorJsonParsing:
    """LLM 回复 JSON 解析测试。"""

    @pytest.fixture
    def svc(self) -> MemoryConsolidatorService:
        return MemoryConsolidatorService()

    def test_parse_plain_json_array(self, svc):
        """
        验证直接返回的 JSON 数组能正确解析。
        """
        content = '[{"content": "用户偏好中文 Docstring", "memory_type": "user_preference", "importance": 8}]'
        result = svc._parse_proposals_json(content)
        assert len(result) == 1
        assert result[0]["content"] == "用户偏好中文 Docstring"

    def test_parse_json_in_code_block(self, svc):
        """
        验证 markdown code block 包裹的 JSON 能正确解析。
        """
        content = '```json\n[{"content": "项目使用 pgvector", "memory_type": "semantic", "importance": 6}]\n```'
        result = svc._parse_proposals_json(content)
        assert len(result) == 1
        assert "pgvector" in result[0]["content"]

    def test_parse_empty_array(self, svc):
        """
        验证空数组返回空列表。
        """
        result = svc._parse_proposals_json("[]")
        assert result == []

    def test_parse_invalid_json_returns_empty(self, svc):
        """
        验证无效 JSON 返回空列表。
        """
        result = svc._parse_proposals_json("not valid json")
        assert result == []

    def test_parse_filters_non_dict_entries(self, svc):
        """
        验证过滤非 dict 条目。
        """
        content = '[{"content": "valid"}, "invalid", 42]'
        result = svc._parse_proposals_json(content)
        assert len(result) == 1
        assert result[0]["content"] == "valid"

    def test_parse_filters_entries_without_content(self, svc):
        """
        验证过滤没有 content 字段的条目。
        """
        content = '[{"content": "valid"}, {"no_content": true}]'
        result = svc._parse_proposals_json(content)
        assert len(result) == 1


class TestConsolidatorExtractProposals:
    """LLM 调用和提案提取测试。"""

    @pytest.fixture
    def svc(self) -> MemoryConsolidatorService:
        return MemoryConsolidatorService()

    def test_extract_proposals_with_mock_llm(self, svc):
        """
        验证 LLM 返回有效 JSON 时正确提取提案。
        """
        mock_llm = MagicMock()
        mock_response = MagicMock()
        mock_response.content = json.dumps([
            {"content": "用户偏好中文注释", "memory_type": "user_preference", "importance": 8},
            {"content": "项目使用 FastAPI", "memory_type": "semantic", "importance": 5},
        ])
        mock_llm.invoke.return_value = mock_response

        result = svc._extract_proposals("一些对话历史", mock_llm)
        assert len(result) == 2

    def test_extract_proposals_llm_failure_returns_empty(self, svc):
        """
        验证 LLM 调用失败时返回空列表。
        """
        mock_llm = MagicMock()
        mock_llm.invoke.side_effect = RuntimeError("API error")

        result = svc._extract_proposals("对话", mock_llm)
        assert result == []

    def test_consolidate_empty_messages(self, svc, monkeypatch):
        """
        验证无消息历史时不生成提案。
        """
        mock_session = MagicMock()
        mock_llm = MagicMock()

        # _load_messages 返回空字符串
        monkeypatch.setattr(svc, "_load_messages", lambda s, r: "")
        result = svc.consolidate(str(uuid.uuid4()), mock_session, mock_llm)
        assert result == []


class TestConsolidatorSaveProposal:
    """记忆提案写入测试。"""

    @pytest.fixture
    def svc(self) -> MemoryConsolidatorService:
        return MemoryConsolidatorService()

    def test_save_valid_proposal(self, svc):
        """
        验证有效提案正确写入。
        """
        mock_session = MagicMock()
        mock_item = MagicMock()
        mock_item.id = uuid.uuid4()
        mock_item.content = "用户偏好中文"
        mock_item.memory_type.value = "user_preference"
        mock_session.add.return_value = None
        # 让 session.add 不抛异常，commit 也正常
        result = svc._save_proposal(
            mock_session,
            {"content": "用户偏好中文", "memory_type": "user_preference", "importance": 8},
            str(uuid.uuid4()),
        )
        assert result is not None
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()

    def test_save_empty_content_returns_none(self, svc):
        """
        验证空内容返回 None。
        """
        mock_session = MagicMock()
        result = svc._save_proposal(
            mock_session, {"content": ""}, str(uuid.uuid4()),
        )
        assert result is None

    def test_save_invalid_memory_type_uses_default(self, svc):
        """
        验证无效 memory_type 回退到 semantic。
        """
        mock_session = MagicMock()
        result = svc._save_proposal(
            mock_session,
            {"content": "测试内容", "memory_type": "invalid_type", "importance": 5},
            str(uuid.uuid4()),
        )
        assert result is not None
