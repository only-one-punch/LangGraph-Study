"""
SkillLoader 单元测试。

验证 SKILL.md 文件扫描、frontmatter 解析和全文加载的核心功能。
"""

import os
import tempfile

import pytest

from app.skills.loader import SkillLoader, SkillMetadata, _parse_frontmatter


class TestParseFrontmatter:
    """frontmatter 手动解析测试。"""

    def test_parse_valid_frontmatter(self) -> None:
        """
        功能：正确解析标准的 YAML frontmatter。

        验证 name、description、keywords 等字段被正确提取。
        """
        content = (
            "---\n"
            "name: test-skill\n"
            "description: 测试 Skill\n"
            "keywords: [test, demo]\n"
            "target_agents: [builder]\n"
            "version: \"1.0\"\n"
            "---\n"
            "# 正文标题\n"
            "\n"
            "正文内容\n"
        )
        metadata, body = _parse_frontmatter(content)

        assert metadata["name"] == "test-skill"
        assert metadata["description"] == "测试 Skill"
        assert metadata["keywords"] == ["test", "demo"]
        assert metadata["target_agents"] == ["builder"]
        assert metadata["version"] == "1.0"
        assert "# 正文标题" in body
        assert "正文内容" in body

    def test_parse_no_frontmatter(self) -> None:
        """
        功能：没有 frontmatter 标记时返回空元数据。

        验证非 --- 开头的内容被原样作为 body 返回。
        """
        content = "# 没有 frontmatter\n\n这是正文。"
        metadata, body = _parse_frontmatter(content)

        assert metadata == {}
        assert body == content

    def test_parse_unclosed_frontmatter(self) -> None:
        """
        功能：未闭合的 frontmatter 返回空元数据。

        验证只有开头 --- 没有闭合 --- 时能安全降级。
        """
        content = "---\nname: test\n这是未闭合的 frontmatter"
        metadata, body = _parse_frontmatter(content)

        assert metadata == {}
        assert body == content

    def test_parse_invalid_yaml(self) -> None:
        """
        功能：无效 YAML 内容安全降级。

        验证 YAML 解析失败时不抛异常，返回空元数据。
        """
        content = "---\nname: [invalid: yaml: {\n---\n正文"
        metadata, body = _parse_frontmatter(content)

        assert metadata == {}

    def test_parse_empty_frontmatter(self) -> None:
        """
        功能：空 frontmatter 返回空字典。

        验证 --- 之间没有内容时的安全处理。
        """
        content = "---\n---\n# 正文"
        metadata, body = _parse_frontmatter(content)

        assert metadata == {}
        assert "# 正文" in body

    def test_parse_non_dict_frontmatter(self) -> None:
        """
        功能：frontmatter 解析为非字典类型时安全降级。

        验证纯列表 YAML 返回空元数据。
        """
        content = "---\n- item1\n- item2\n---\n正文"
        metadata, body = _parse_frontmatter(content)

        assert metadata == {}


class TestSkillLoaderScan:
    """SkillLoader.scan() 测试。"""

    def test_scan_parses_3_skills(self) -> None:
        """
        功能：扫描项目 skills 目录，解析 3 个 SKILL.md。

        验证项目根目录下的 3 个 SKILL.md 文件被正确加载。
        """
        # 使用绝对路径定位项目根目录下的 skills
        # 测试文件位于 apps/api/tests/，项目根目录是 tests/ 的上 3 级
        project_root = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "..")
        )
        skills_dir = os.path.join(project_root, "skills")

        # 如果 skills 目录存在则测试
        if not os.path.exists(skills_dir):
            pytest.skip("skills 目录不存在，跳过集成测试")

        loader = SkillLoader()
        registry = loader.scan(skills_dir)

        # 验证 3 个 Skill 都被加载
        assert "langgraph-project" in registry
        assert "code-review" in registry
        assert "memory-consolidation" in registry
        assert len(registry) == 3

        # 验证元数据字段
        lg_meta = registry["langgraph-project"]
        assert isinstance(lg_meta, SkillMetadata)
        assert "langgraph" in lg_meta.keywords
        assert "builder" in lg_meta.target_agents

    def test_scan_returns_empty_for_nonexistent_dir(self) -> None:
        """
        功能：不存在的目录返回空字典。

        验证 scan 方法对不存在的目录路径安全处理。
        """
        loader = SkillLoader()
        registry = loader.scan("/nonexistent/path/skills")

        assert registry == {}

    def test_scan_skips_malformed_frontmatter(self) -> None:
        """
        功能：格式错误的 SKILL.md 被跳过，不影响其他 Skill。

        验证缺少 name 或 description 的文件被跳过并记录警告。
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建格式错误的 SKILL.md（缺少 name）
            bad_dir = os.path.join(tmpdir, "bad-skill")
            os.makedirs(bad_dir)
            with open(os.path.join(bad_dir, "SKILL.md"), "w") as f:
                f.write("---\ndescription: 缺少 name\n---\n正文")

            # 创建正常的 SKILL.md
            good_dir = os.path.join(tmpdir, "good-skill")
            os.makedirs(good_dir)
            with open(os.path.join(good_dir, "SKILL.md"), "w") as f:
                f.write("---\nname: good-skill\ndescription: 正常的 Skill\n---\n正文")

            loader = SkillLoader()
            registry = loader.scan(tmpdir)

            # 只有正常的 Skill 被加载
            assert "good-skill" in registry
            assert "bad-skill" not in registry
            assert len(registry) == 1

    def test_scan_skips_subdir_without_skill_md(self) -> None:
        """
        功能：没有 SKILL.md 的子目录被跳过。

        验证空目录不影响扫描结果。
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建没有 SKILL.md 的子目录
            empty_dir = os.path.join(tmpdir, "empty-dir")
            os.makedirs(empty_dir)

            loader = SkillLoader()
            registry = loader.scan(tmpdir)

            assert registry == {}

    def test_scan_file_path_is_absolute(self) -> None:
        """
        功能：SkillMetadata 的 file_path 是绝对路径。

        验证扫描结果中的文件路径可以被直接读取。
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            skill_dir = os.path.join(tmpdir, "test-skill")
            os.makedirs(skill_dir)
            skill_path = os.path.join(skill_dir, "SKILL.md")
            with open(skill_path, "w") as f:
                f.write("---\nname: test-skill\ndescription: 测试\n---\n正文")

            loader = SkillLoader()
            registry = loader.scan(tmpdir)

            assert os.path.isabs(registry["test-skill"].file_path)


class TestSkillLoaderLoadFull:
    """SkillLoader.load_full() 测试。"""

    def test_load_full_returns_content(self) -> None:
        """
        功能：加载已注册 Skill 的完整 SKILL.md 内容。

        验证返回值包含 frontmatter 和 body。
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            skill_dir = os.path.join(tmpdir, "test-skill")
            os.makedirs(skill_dir)
            skill_path = os.path.join(skill_dir, "SKILL.md")
            content = "---\nname: test-skill\ndescription: 测试\n---\n# 标题\n正文内容"
            with open(skill_path, "w") as f:
                f.write(content)

            loader = SkillLoader()
            loader.scan(tmpdir)
            full_content = loader.load_full("test-skill")

            assert "test-skill" in full_content
            assert "# 标题" in full_content
            assert "正文内容" in full_content

    def test_load_full_returns_empty_for_unknown_skill(self) -> None:
        """
        功能：未注册的 Skill 返回空字符串。

        验证对不存在的 Skill 名称安全处理。
        """
        loader = SkillLoader()
        result = loader.load_full("nonexistent-skill")

        assert result == ""

    def test_load_full_before_scan_returns_empty(self) -> None:
        """
        功能：在 scan 之前调用 load_full 返回空字符串。

        验证未扫描时注册表为空的安全处理。
        """
        loader = SkillLoader()
        result = loader.load_full("any-skill")

        assert result == ""


class TestSkillLoaderReadonly:
    """SkillLoader.is_readonly() 测试。"""

    def test_is_readonly_always_true(self) -> None:
        """
        功能：is_readonly 始终返回 True。

        验证 Skills 目录的只读语义。
        """
        loader = SkillLoader()
        assert loader.is_readonly() is True
