"""현재 실행 중인 Python 서버 목록을 보여주고, 각 서버가 어떤 프로젝트인지 옆에 주석으로 표시한다.

Windows 전용이다. 표준 라이브러리만 사용하며, 프로세스 정보는 PowerShell(CIM)로 가져온다.

사용법:
    python list_python_servers.py
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

PS_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
$procs = Get-CimInstance Win32_Process -Filter "Name like 'python%'"
$listen = Get-NetTCPConnection -State Listen
$result = foreach ($p in $procs) {
    $ports = @($listen | Where-Object OwningProcess -eq $p.ProcessId |
               ForEach-Object { "$($_.LocalAddress):$($_.LocalPort)" })
    [pscustomobject]@{
        Pid = $p.ProcessId
        ParentPid = $p.ParentProcessId
        Exe = $p.ExecutablePath
        Cmd = $p.CommandLine
        Ports = $ports
    }
}
@($result) | ConvertTo-Json -Depth 3
"""


def get_python_processes() -> list[dict]:
    """PowerShell로 python 프로세스와 LISTEN 중인 포트를 가져온다."""
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + PS_SCRIPT],
        capture_output=True, text=True, encoding="utf-8",
    ).stdout.strip()
    if not out:
        return []
    data = json.loads(out)
    procs = data if isinstance(data, list) else [data]
    for p in procs:
        ports = p.get("Ports") or []
        p["Ports"] = [ports] if isinstance(ports, str) else list(ports)
        p["Cmd"] = p.get("Cmd") or ""
    return procs


def find_project_dir(proc: dict) -> Path | None:
    """실행 파일 경로(.venv) 또는 명령줄의 스크립트 경로로 프로젝트 폴더를 추정한다."""
    exe = Path(proc.get("Exe") or "")
    for parent in exe.parents:
        if parent.name in (".venv", "venv", "env"):
            return parent.parent
    # .venv가 아니면 명령줄에 있는 .py 파일 경로로 추정
    for m in re.finditer(r'"([^"]+\.py)"|(\S+\.py)\b', proc["Cmd"]):
        script = Path(m.group(1) or m.group(2))
        if script.is_absolute() and script.exists():
            return script.parent
    return None


def describe_project(project_dir: Path, cmd: str) -> str:
    """앱 파일의 docstring 첫 줄 → README 제목 순으로 프로젝트 설명을 찾는다."""
    candidates = []
    m = re.search(r"uvicorn\s+([\w.]+):\w+", cmd)  # 예: uvicorn main:app
    if m:
        candidates.append(project_dir / (m.group(1).replace(".", "/") + ".py"))
    candidates += [project_dir / "main.py", project_dir / "app.py", project_dir / "manage.py"]

    for path in candidates:
        if path.exists():
            try:
                doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8")))
            except (SyntaxError, UnicodeDecodeError):
                doc = None
            if doc:
                return doc.strip().splitlines()[0].rstrip(".")

    readme = project_dir / "README.md"
    if readme.exists():
        for line in readme.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("#"):
                return line.lstrip("#").strip()
    return "설명 없음"


def detect_framework(cmd: str) -> str:
    for name in ("uvicorn", "gunicorn", "flask", "django", "streamlit", "http.server"):
        if name in cmd:
            return name
    if "manage.py runserver" in cmd:
        return "django"
    return ""


def role_of(proc: dict, by_pid: dict[int, dict]) -> str:
    cmd = proc["Cmd"]
    if "multiprocessing" in cmd and "spawn_main" in cmd:
        return "서버가 띄운 보조 프로세스"
    if "--reload" in cmd:
        has_server_child = any(
            c["ParentPid"] == proc["Pid"] and "--reload" in c["Cmd"] for c in by_pid.values()
        )
        return "리로더(파일 변경 감시)" if has_server_child else "실제 서버"
    return "서버" if proc["Ports"] else "프로세스"


def main() -> None:
    if sys.platform != "win32":
        sys.exit("이 스크립트는 Windows 전용입니다.")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    procs = get_python_processes()
    me = __import__("os").getpid()
    procs = [p for p in procs if p["Pid"] != me and "list_python_servers" not in p["Cmd"]]
    if not procs:
        print("실행 중인 Python 프로세스가 없습니다.")
        return

    by_pid = {p["Pid"]: p for p in procs}

    # 프로젝트 정보 결정 (보조 프로세스는 부모의 프로젝트를 물려받음)
    def project_of(p: dict, depth: int = 0) -> tuple[Path | None, str]:
        d = find_project_dir(p)
        if d is None and p["ParentPid"] in by_pid and depth < 5:
            return project_of(by_pid[p["ParentPid"]], depth + 1)
        if d is None:
            return None, "알 수 없음"
        source = p["Cmd"]
        return d, describe_project(d, source)

    print(f"{'PID':<7}{'부모PID':<9}{'포트':<20}명령")
    print("-" * 100)
    for p in sorted(procs, key=lambda x: x["Pid"]):
        d, desc = project_of(p)
        ports = ",".join(p["Ports"]) or "-"
        cmd = re.sub(r"^\S*python(?:\.exe)?\"?\s*", "python ", p["Cmd"])
        if len(cmd) > 45:
            cmd = cmd[:42] + "..."
        fw = detect_framework(p["Cmd"])
        project = f"{d.name} 「{desc}」" if d else desc
        comment = f"# {project}{f'({fw})' if fw else ''} - {role_of(p, by_pid)}"
        print(f"{p['Pid']:<7}{p['ParentPid']:<9}{ports:<20}{cmd:<46}{comment}")

    servers = [p for p in procs if p["Ports"]]
    if servers:
        print("\n접속 주소:")
        for p in servers:
            for addr in p["Ports"]:
                host, port = addr.rsplit(":", 1)
                host = "127.0.0.1" if host in ("0.0.0.0", "::", "127.0.0.1") else host
                print(f"  PID {p['Pid']}: http://{host}:{port}")


if __name__ == "__main__":
    main()
