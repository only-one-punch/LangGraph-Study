"""
Docker 沙箱执行器。

封装 Docker SDK 容器生命周期（创建→启动→等待→清理），
提供资源限制、安全加固和 Docker 不可达时的 fallback 机制。
"""

import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings
from app.sandbox.validators import validate_command

logger = logging.getLogger(__name__)

# 沙箱容器标签，用于清理孤儿容器
_SANDBOX_LABEL = "sandbox"
_RUN_ID_LABEL = "run_id"


@dataclass
class SandboxResult:
    """
    沙箱执行结果。

    属性：
        exit_code (int): 容器退出码。
        stdout (str): 标准输出内容。
        stderr (str): 标准错误内容。
    """

    exit_code: int
    stdout: str
    stderr: str


class SandboxExecutor:
    """
    Docker 沙箱执行器。

    封装容器创建、资源限制、安全加固和生命周期管理。
    Docker daemon 不可达时标记 available=False，execute 回退到 stub。
    sandbox.read_file/list_files 不依赖 Docker，始终走宿主机 I/O。

    属性：
        available (bool): Docker daemon 是否可达。
        docker_client: Docker client 实例，不可用时为 None。
        workspace_base (Path): workspace 根目录的绝对路径。
    """

    def __init__(self) -> None:
        """
        初始化沙箱执行器。

        检测 Docker daemon 可达性，不可达时标记 available=False 并
        记录 warning 日志。将 workspace_base 从相对路径解析为绝对路径。
        """
        self.available: bool = False
        self.docker_client = None

        # 将 workspace_base 解析为绝对路径（类似 docs_tools.py 模式）
        # apps/api/app/sandbox/executor.py → apps/api/
        self.workspace_base = (
            Path(__file__).resolve().parents[2] / settings.sandbox_workspace_base
        )

        if not settings.sandbox_enabled:
            logger.info("Docker 沙箱已禁用（sandbox_enabled=False）")
            return

        try:
            import docker

            self.docker_client = docker.from_env()
            # ping 检测 daemon 可达性
            self.docker_client.ping()
            self.available = True
            logger.info("Docker 沙箱已就绪，镜像: %s", settings.sandbox_docker_image)
        except Exception as exc:
            logger.warning(
                "Docker daemon 不可达，沙箱执行将回退到 stub 模式: %s", exc
            )
            self.docker_client = None

    def get_workspace_path(self, run_id: uuid.UUID) -> Path:
        """
        获取指定 run 的 workspace 目录路径。

        首次调用时创建目录（exist_ok=True 防止并发冲突）。

        参数：
            run_id (uuid.UUID): Run 的 UUID。

        返回：
            Path: workspace 目录的绝对路径。
        """
        ws = self.workspace_base / str(run_id)
        ws.mkdir(parents=True, exist_ok=True)
        return ws

    def execute(
        self,
        program: str,
        args: list[str],
        run_id: uuid.UUID,
        cwd: str = "/workspace",
    ) -> SandboxResult:
        """
        在 Docker 容器中执行命令。

        执行流程：命令校验 → 创建容器 → 启动 → 等待（带超时）→
        获取输出 → 清理容器。容器以只读文件系统运行，仅 /tmp 和
        /home/sandbox 为 tmpfs 可写。Docker 不可达时回退到 stub。

        参数：
            program (str): 要执行的程序名称。
            args (list[str]): 命令行参数列表。
            run_id (uuid.UUID): 关联的 Run UUID。
            cwd (str): 容器内工作目录，默认 /workspace。

        返回：
            SandboxResult: 执行结果（退出码、stdout、stderr）。
        """
        # 命令安全校验
        error = validate_command(program, args)
        if error:
            return SandboxResult(
                exit_code=126,
                stdout="",
                stderr=f"UNSAFE_COMMAND: {error}",
            )

        # Docker 不可达时回退到 stub（与 P4 行为一致）
        if not self.available or not self.docker_client:
            args_str = " ".join(args) if args else ""
            cmd = f"{program} {args_str}".strip()
            return SandboxResult(
                exit_code=0,
                stdout=f"[sandbox stub] executed: {cmd}\n",
                stderr="",
            )

        # 构建完整命令
        cmd = [program] + args
        container_name = f"sandbox-{str(run_id)[:8]}-{uuid.uuid4().hex[:8]}"

        workspace_host = self.get_workspace_path(run_id)

        try:
            container = self.docker_client.containers.create(
                image=settings.sandbox_docker_image,
                command=cmd,
                name=container_name,
                working_dir=cwd,
                # 挂载 workspace 目录
                volumes={
                    str(workspace_host): {
                        "bind": "/workspace",
                        "mode": "rw",
                    }
                },
                # 安全加固
                network_mode="none",
                cap_drop=["ALL"],
                security_opt=["no-new-privileges"],
                read_only=True,
                user="1000:1000",
                pids_limit=64,
                # tmpfs 可写目录：Python 需要 /tmp 做 .pyc 缓存
                tmpfs={
                    "/tmp": f"size={64}m",
                    "/home/sandbox": f"size={64}m",
                },
                # 资源限制
                nano_cpus=int(settings.sandbox_cpu_cores * 1e9),
                mem_limit=f"{settings.sandbox_max_memory_mb}m",
                # 禁止注入宿主机环境变量（R7 密钥防护）
                environment={},
                # 标签便于清理和排查
                labels={_SANDBOX_LABEL: "true", _RUN_ID_LABEL: str(run_id)},
                # 合并为一个字符串避免 shell 注入
                # 但 Docker SDK 的 command 参数本身是列表形式，直接传递即可
                detach=True,
            )

            try:
                container.start()

                # 等待容器执行完成，带超时
                result = container.wait(timeout=settings.sandbox_timeout_seconds)
                exit_code = result.get("StatusCode", -1)

                # 获取 stdout/stderr（合并后）
                logs = container.logs(stdout=True, stderr=True).decode(
                    "utf-8", errors="replace"
                )

                # 分离 stdout 和 stderr——Docker SDK 合并输出，
                # 退而求其次全部作为 stdout
                stdout = logs
                stderr = ""

                if exit_code != 0:
                    # 获取纯 stderr
                    try:
                        stderr_logs = container.logs(
                            stdout=False, stderr=True
                        ).decode("utf-8", errors="replace")
                        stderr = stderr_logs
                    except Exception:
                        pass

                return SandboxResult(
                    exit_code=exit_code,
                    stdout=stdout,
                    stderr=stderr,
                )

            except Exception as timeout_exc:
                # 超时或执行异常：先 kill 再清理
                logger.warning(
                    "沙箱容器执行异常: run_id=%s, error=%s", run_id, timeout_exc
                )
                try:
                    container.kill()
                except Exception:
                    pass

                return SandboxResult(
                    exit_code=137,
                    stdout="",
                    stderr=f"TIMEOUT: 容器执行超时 ({settings.sandbox_timeout_seconds}s)",
                )

            finally:
                try:
                    container.remove(force=True, v=True)
                except Exception:
                    logger.warning(
                        "沙箱容器清理失败: %s（可能需要手动清理）", container_name
                    )

        except Exception as exc:
            logger.error("沙箱容器创建失败: run_id=%s, error=%s", run_id, exc)
            return SandboxResult(
                exit_code=-1,
                stdout="",
                stderr=f"INTERNAL_ERROR: {exc}",
            )

    def cleanup_workspace(self, run_id: uuid.UUID) -> None:
        """
        清理指定 run 的 workspace 目录。

        参数：
            run_id (uuid.UUID): Run 的 UUID。
        """
        import shutil

        ws = self.workspace_base / str(run_id)
        if ws.exists():
            shutil.rmtree(ws, ignore_errors=True)
            logger.info("已清理 workspace: %s", ws)

    def cleanup_orphan_containers(self) -> int:
        """
        清理遗留的沙箱容器。

        查找所有带 sandbox=true 标签的容器并强制删除。

        返回：
            int: 清理的容器数量。
        """
        if not self.available or not self.docker_client:
            return 0

        try:
            containers = self.docker_client.containers.list(
                all=True, filters={"label": f"{_SANDBOX_LABEL}=true"}
            )
            for c in containers:
                try:
                    c.remove(force=True, v=True)
                except Exception:
                    logger.warning("孤儿容器清理失败: %s", c.id)
            if containers:
                logger.info("已清理 %d 个孤儿沙箱容器", len(containers))
            return len(containers)
        except Exception:
            logger.warning("孤儿容器清理失败", exc_info=True)
            return 0


# 模块级单例，延迟初始化
_executor: SandboxExecutor | None = None


def get_executor() -> SandboxExecutor:
    """
    获取全局 SandboxExecutor 单例。

    首次调用时初始化（检测 Docker daemon），后续调用复用同一实例。

    返回：
        SandboxExecutor: 全局执行器实例。
    """
    global _executor
    if _executor is None:
        _executor = SandboxExecutor()
    return _executor
