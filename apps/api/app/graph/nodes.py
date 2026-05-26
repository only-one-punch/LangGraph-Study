"""
ReAct 图节点函数。

定义 LangGraph StateGraph 的三个核心节点：
- call_model: 调用 LLM 生成回复（可能包含 tool_calls）
- should_continue: 条件路由，决定继续工具调用还是结束
- call_tools: 自定义工具执行节点，集成 ACL、DB 持久化和事件发布
"""

import json
import logging
import time
import uuid
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END
from sqlalchemy.orm import Session

from app.core.event_bus import event_bus
from app.graph.state import ReActState
from app.tools.base import ToolError
from app.tools.registry import registry

logger = logging.getLogger(__name__)

# ReAct 循环最大迭代次数，防止 LLM 陷入无限工具调用循环
MAX_ITERATIONS = 10


def call_model(state: ReActState, config: RunnableConfig) -> dict[str, Any]:
    """
    调用 LLM 生成回复。

    从 RunnableConfig 获取 ChatOpenAI 实例，绑定全部注册工具后
    调用 LLM。LLM 可能返回纯文本回复或带 tool_calls 的 AIMessage。
    调用完成后发布 agent.step 事件，让前端能看到 LLM 的输出。

    参数：
        state: 当前图状态，包含 messages 列表。
        config: LangGraph RunnableConfig，通过 configurable 传入 llm 实例。

    返回：
        dict: 包含新 messages 和递增后的 iteration_count。

    异常：
        无，LLM 调用异常由调用方处理。

    示例：
        >>> result = call_model(state, config)
        >>> isinstance(result["messages"][0], AIMessage)
        True
    """
    # 从 config 获取 LLM 实例，由调用方注入（便于测试 mock）
    configurable = config.get("configurable", {})
    llm = configurable.get("llm")
    session: Session | None = configurable.get("session")
    run_id_str: str = configurable.get("run_id", "")
    bus = configurable.get("event_bus")

    # 优先使用 config 中注入的过滤工具集（子 Agent 模式），否则回退到全部工具（P3 模式）
    tools = configurable.get("tools") or registry.all_langchain_tools()
    bound_llm = llm.bind_tools(tools)

    # 使用完整消息历史调用 LLM，保持上下文连续性
    response = bound_llm.invoke(state["messages"])

    # 发布 agent.step 事件，展示 LLM 回复或工具调用意图
    iteration = state["iteration_count"] + 1
    seq = state.get("sequence_counter", 0) + 1
    agent_name = configurable.get("caller", "react_agent")
    task_id = configurable.get("task_id")
    _publish_agent_step(
        session, run_id_str, bus, iteration, response, seq,
        agent_name=agent_name, task_id=task_id,
    )

    return {
        "messages": [response],
        "iteration_count": iteration,
        "sequence_counter": seq,
    }


def should_continue(state: ReActState) -> str:
    """
    条件路由：决定 ReAct 循环是否继续。

    检查迭代计数是否超过限制，以及 LLM 最后一条消息是否包含
    tool_calls。超限或无 tool_calls 时终止循环。

    参数：
        state: 当前图状态。

    返回：
        str: "tools" 表示继续执行工具，END 表示终止循环。

    示例：
        >>> should_continue(state_with_tool_calls)
        'tools'
        >>> should_continue(state_without_tool_calls)
        '__end__'
    """
    # 超过最大迭代次数时强制结束，防止无限循环
    if state["iteration_count"] >= MAX_ITERATIONS:
        logger.warning(
            "ReAct 循环达到最大迭代次数 %d，强制终止",
            MAX_ITERATIONS,
        )
        return END

    # 获取 LLM 最后一条消息，检查是否包含工具调用请求
    last_message = state["messages"][-1]

    if not isinstance(last_message, AIMessage):
        return END

    if last_message.tool_calls:
        return "tools"

    return END


def call_tools(state: ReActState, config: RunnableConfig) -> dict[str, Any]:
    """
    自定义工具执行节点。

    遍历 LLM 返回的 tool_calls，依次执行 ACL 权限检查、
    工具调用、DB 持久化（tool_calls 表 + agent_events 表）
    和 event_bus 发布。每个工具调用独立 commit，保证审计记录
    即使图中途失败也能保留。

    参数：
        state: 当前图状态，包含 messages 和 sequence_counter。
        config: LangGraph RunnableConfig，通过 configurable 传入：
            - session: SQLAlchemy 数据库会话
            - run_id: 当前 AgentRun 的 UUID 字符串
            - caller: 调用方标识（如 "react_agent"）

    返回：
        dict: 包含 ToolMessage 列表和更新后的 sequence_counter。

    示例：
        >>> result = call_tools(state, config)
        >>> isinstance(result["messages"][0], ToolMessage)
        True
    """
    configurable = config.get("configurable", {})
    session: Session = configurable.get("session")
    run_id_str: str = configurable.get("run_id", "")
    caller: str = configurable.get("caller", "react_agent")
    task_id_str: str | None = configurable.get("task_id")

    run_id = uuid.UUID(run_id_str) if run_id_str else uuid.uuid4()
    task_id: uuid.UUID | None = None
    if task_id_str:
        try:
            task_id = uuid.UUID(task_id_str)
        except (ValueError, AttributeError):
            logger.warning("task_id 格式无效: %s，忽略", task_id_str)

    # 从 state 获取当前序列号，用于事件排序
    sequence_counter = state.get("sequence_counter", 0)

    # 获取最后一条消息中的工具调用列表
    last_message = state["messages"][-1]
    tool_calls = last_message.tool_calls

    tool_messages: list[ToolMessage] = []

    for tool_call in tool_calls:
        tool_name = tool_call["name"]
        tool_args = tool_call["args"]
        tool_call_id = tool_call["id"]

        # 记录工具调用开始时间，用于计算 duration_ms
        start_time = time.monotonic()

        # 执行工具：内部已包含 ACL → schema 校验 → 超时 → 异常捕获
        result = registry.execute_tool(tool_name, caller, tool_args)

        # 计算执行耗时
        duration_ms = int((time.monotonic() - start_time) * 1000)

        # 根据结果类型确定状态和内容
        if isinstance(result, ToolError):
            status = _error_code_to_status(result.error_code)
            error_code = result.error_code
            content = json.dumps({
                "error_code": result.error_code,
                "message": result.message,
                "tool_name": result.tool_name,
            }, ensure_ascii=False)
            output_json = {
                "error_code": result.error_code,
                "message": result.message,
            }
        else:
            status = "success"
            error_code = None
            content = str(result)
            output_json = {"result": content}

        # 构建 ToolMessage 返回给 LLM
        tool_message = ToolMessage(
            content=content,
            tool_call_id=tool_call_id,
        )
        tool_messages.append(tool_message)

        # ---- DB 持久化：tool_calls 表 + agent_events 表 ----
        # 每个工具调用独立 commit，与 mock_agent 的每步 commit 模式一致
        # 审计记录是 best-effort，失败不阻断推理循环
        try:
            # 导入放在函数内部避免模块级循环依赖
            from app.models.tool_call import ToolCall, ToolCallStatus
            from app.models.agent_event import AgentEvent

            # 写入 tool_calls 审计记录
            tool_call_record = ToolCall(
                run_id=run_id,
                task_id=task_id,
                caller=caller,
                tool_name=tool_name,
                input_json=tool_args,
                output_json=output_json,
                status=ToolCallStatus(status),
                duration_ms=duration_ms,
                error_code=error_code,
            )
            session.add(tool_call_record)

            # 写入 tool.call 事件
            sequence_counter += 1
            tool_call_event = AgentEvent(
                id=uuid.uuid4(),
                run_id=run_id,
                event_type="tool.call",
                agent_name=caller,
                data={
                    "tool_name": tool_name,
                    "args": tool_args,
                    "tool_call_id": tool_call_id,
                },
                sequence=sequence_counter,
            )
            session.add(tool_call_event)

            # 写入 tool.result 事件
            sequence_counter += 1
            tool_result_event = AgentEvent(
                id=uuid.uuid4(),
                run_id=run_id,
                event_type="tool.result",
                agent_name=caller,
                data={
                    "tool_name": tool_name,
                    "status": status,
                    "result": content,
                    "duration_ms": duration_ms,
                    "tool_call_id": tool_call_id,
                },
                sequence=sequence_counter,
            )
            session.add(tool_result_event)

            # 每个工具调用独立提交，确保已执行的工具有审计记录
            session.commit()

            # ---- SandboxArtifact 写入（sandbox.write_file 成功后） ----
            if tool_name == "sandbox.write_file" and status == "success":
                _write_sandbox_artifact(
                    session, run_id, task_id, tool_args, content
                )

            logger.info(
                "工具执行完成: tool=%s, status=%s, duration=%dms",
                tool_name, status, duration_ms,
            )

        except Exception:
            # DB 写入失败不阻断推理，仅记录警告
            logger.warning(
                "工具审计记录写入失败（不影响推理）: tool=%s",
                tool_name,
                exc_info=True,
            )
            # 回滚当前未提交的事务，避免后续 commit 受影响
            if session:
                session.rollback()

        # ---- event_bus 发布 ----
        # 实时推送事件到 Redis，供前端 SSE 订阅
        # 事件 ID 独立生成，不依赖 DB 持久化块中的变量
        try:
            tool_call_evt_id = str(uuid.uuid4())
            tool_result_evt_id = str(uuid.uuid4())

            event_bus.publish(run_id, {
                "id": tool_call_evt_id,
                "run_id": str(run_id),
                "event_type": "tool.call",
                "agent_name": caller,
                "data": {
                    "tool_name": tool_name,
                    "args": tool_args,
                    "tool_call_id": tool_call_id,
                },
                "sequence": sequence_counter - 1,
            })

            event_bus.publish(run_id, {
                "id": tool_result_evt_id,
                "run_id": str(run_id),
                "event_type": "tool.result",
                "agent_name": caller,
                "data": {
                    "tool_name": tool_name,
                    "status": status,
                    "result": content,
                    "duration_ms": duration_ms,
                    "tool_call_id": tool_call_id,
                },
                "sequence": sequence_counter,
            })

        except Exception:
            # Redis 发布失败不影响主流程，与 mock_agent 的容错模式一致
            logger.warning("Redis publish 失败，不影响数据库写入")

    return {
        "messages": tool_messages,
        "sequence_counter": sequence_counter,
    }


def _error_code_to_status(error_code: str) -> str:
    """
    将 ToolError.error_code 映射为 ToolCallStatus 枚举值。

    参数：
        error_code: ToolError 中的错误码。

    返回：
        str: 对应的 ToolCallStatus 枚举值字符串。

    示例：
        >>> _error_code_to_status("PERMISSION_DENIED")
        'permission_denied'
        >>> _error_code_to_status("TIMEOUT")
        'timeout'
    """
    mapping = {
        "PERMISSION_DENIED": "permission_denied",
        "TOOL_VALIDATION_ERROR": "error",
        "TIMEOUT": "timeout",
        "INTERNAL_ERROR": "error",
    }
    return mapping.get(error_code, "error")


def _write_sandbox_artifact(
    session: Session,
    run_id: uuid.UUID,
    task_id: uuid.UUID | None,
    tool_args: dict[str, Any],
    content: str,
) -> None:
    """
    sandbox.write_file 成功后写入 SandboxArtifact 记录。

    记录写入的文件路径、内容、语言（从扩展名推断）和安全级别。
    best-effort 写入，失败不阻断推理。

    参数：
        session: SQLAlchemy 数据库会话。
        run_id: Run UUID。
        task_id: 子任务 UUID，可能为 None。
        tool_args: 工具调用参数（包含 file_path 和 content）。
        content: 工具返回的内容字符串。
    """
    try:
        from app.models.sandbox_artifact import SandboxArtifact

        file_path = tool_args.get("file_path", "")
        file_content = tool_args.get("content", "")

        # 从扩展名推断语言
        ext = Path(file_path).suffix.lower()
        language_map = {
            ".py": "python", ".js": "javascript", ".ts": "typescript",
            ".html": "html", ".css": "css", ".json": "json",
            ".md": "markdown", ".txt": "text", ".yml": "yaml",
            ".yaml": "yaml", ".sh": "shell",
        }
        language = language_map.get(ext)

        # 大文件截断（100KB 上限）
        max_content_length = 100 * 1024
        if len(file_content) > max_content_length:
            file_content = file_content[:max_content_length] + "\n...（已截断）"

        artifact = SandboxArtifact(
            run_id=run_id,
            task_id=task_id,
            file_path=file_path,
            file_name=Path(file_path).name,
            content=file_content,
            language=language,
        )
        session.add(artifact)
        session.commit()
    except Exception:
        logger.warning("SandboxArtifact 写入失败（不影响推理）", exc_info=True)
        if session:
            session.rollback()


def _publish_agent_step(
    session: Session | None,
    run_id_str: str,
    bus,
    iteration: int,
    response: AIMessage,
    sequence: int,
    agent_name: str = "react_agent",
    task_id: uuid.UUID | None = None,
) -> None:
    """
    发布 agent.step 事件，展示 LLM 当前轮次的回复。

    LLM 回复可能包含纯文本或 tool_calls 请求。
    事件负载包含回复摘要，前端据此展示 Agent 推理过程。
    DB 写入和 Redis 发布互不影响，失败不阻断推理。

    参数：
        session: SQLAlchemy 数据库会话，可能为 None（测试场景）。
        run_id_str: Run UUID 字符串。
        bus: event_bus 实例，可能为 None（测试场景）。
        iteration: 当前迭代次数。
        response: LLM 返回的 AIMessage。
        sequence: 事件序列号，必须唯一以避免前端去重误删。
        agent_name: 产生事件的 Agent 名称，默认 "react_agent"（P3 兼容）。
        task_id: 关联的子任务 UUID，P4 子 Agent 模式使用。
    """
    if not session or not run_id_str:
        return

    run_id = uuid.UUID(run_id_str)

    # 构建事件数据：区分纯文本回复和工具调用请求
    data: dict[str, Any] = {"iteration": iteration}
    if response.tool_calls:
        data["tool_calls"] = [
            {"name": tc["name"], "args": tc["args"]}
            for tc in response.tool_calls
        ]
    elif response.content:
        # 截取前 200 字符作为摘要，避免大段文本塞入事件
        data["content_preview"] = response.content[:200]

    evt_id = uuid.uuid4()

    try:
        from app.models.agent_event import AgentEvent

        event = AgentEvent(
            id=evt_id,
            run_id=run_id,
            event_type="agent.step",
            agent_name=agent_name,
            data=data,
            sequence=sequence,
        )
        session.add(event)
        session.commit()

        if bus:
            try:
                bus.publish(run_id, {
                    "id": str(evt_id),
                    "run_id": run_id_str,
                    "event_type": "agent.step",
                    "agent_name": agent_name,
                    "data": data,
                    "sequence": sequence,
                    "created_at": event.created_at.isoformat() if event.created_at else None,
                })
            except Exception:
                logger.warning("Redis publish 失败，不影响数据库写入")

    except Exception:
        logger.warning("agent.step 事件写入失败（不影响推理）", exc_info=True)
        if session:
            session.rollback()
