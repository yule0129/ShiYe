#!/usr/bin/env bash
# Local-only launcher; never installs dependencies or changes sealed weights.
set -euo pipefail
shiye_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$shiye_root"
shiye_python="$shiye_root/.venv/bin/python"
shiye_port="${SHIYE_PORT:-8000}"
export SHIYE_HOST="${SHIYE_HOST:-127.0.0.1}"
if [[ ! "$shiye_port" =~ ^[0-9]{1,5}$ ]]; then
  echo '错误：SHIYE_PORT 必须是 1–65535 的端口号。' >&2; exit 1
fi
shiye_port=$((10#$shiye_port))
if (( shiye_port < 1 || shiye_port > 65535 )); then
  echo '错误：SHIYE_PORT 必须是 1–65535 的端口号。' >&2; exit 1
fi
if [[ ! -x "$shiye_python" ]]; then
  echo '缺少 .venv/bin/python。请按 README.md 准备 Python 虚拟环境。' >&2; exit 1
fi
if ! command -v node >/dev/null || ! command -v npm >/dev/null || [[ ! -d node_modules ]]; then
  echo '缺少 Node.js/npm 或 node_modules。请先按 README.md 执行 npm ci。' >&2; exit 1
fi
"$shiye_python" -c 'import torch, torchvision, PIL, numpy, cv2, scipy, onnxruntime' || {
  echo 'Python 依赖不完整，请查看 requirements.txt。' >&2; exit 1;
}
node --input-type=module -e "await Promise.all(['playwright','roughjs','rough-notation','perfect-arrows'].map(name=>import(name)))" || {
  echo 'Node 依赖不完整，请先执行 npm ci。' >&2; exit 1;
}
# Detect an occupied port without stopping or attaching to another local service.
"$shiye_python" - "$shiye_port" <<'PY'
import socket,sys
try:
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        sock.bind(('127.0.0.1',int(sys.argv[1])))
except OSError:
    print(f'端口 {sys.argv[1]} 已被占用。请关闭已有服务，或使用 SHIYE_PORT=8001 ./start.sh。',file=sys.stderr)
    sys.exit(1)
PY
if [[ ! -f dist/index.html ]] || [[ ! -d dist/assets ]]; then
  echo '未找到前端构建，执行 npm run build…'
  npm run build
fi
shiye_log_dir="$shiye_root/results/local_runtime"
mkdir -p "$shiye_log_dir"
shiye_log="$shiye_log_dir/server-$(date +%Y%m%d-%H%M%S)-$$.log"
shiye_scheme=http
if [[ -n "${SHIYE_TLS_CERT:-}" || -n "${SHIYE_TLS_KEY:-}" ]]; then
  if [[ ! -r "${SHIYE_TLS_CERT:-}" || ! -r "${SHIYE_TLS_KEY:-}" ]]; then echo 'HTTPS 证书或私钥不可读。' >&2; exit 1; fi
  shiye_scheme=https
fi
shiye_url="$shiye_scheme://127.0.0.1:$shiye_port"
shiye_pid=''
cleanup() {
  trap - EXIT INT TERM
  if [[ -n "$shiye_pid" ]]; then
    # The child owns its process session, including the renderer and Chromium.
    kill -TERM "$shiye_pid" 2>/dev/null || true
    for ((shiye_i=0;shiye_i<100;shiye_i++)); do
      if ! kill -0 -- "-$shiye_pid" 2>/dev/null; then break; fi
      sleep .1
    done
    if kill -0 -- "-$shiye_pid" 2>/dev/null; then
      kill -KILL -- "-$shiye_pid" 2>/dev/null || true
    fi
    wait "$shiye_pid" 2>/dev/null || true
  fi
  echo '拾页服务已退出。'
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
export SHIYE_PORT="$shiye_port"
# setsid keeps cleanup scoped to processes created by this launcher.
"$shiye_python" -u - <<'PY' >"$shiye_log" 2>&1 &
import os,signal,subprocess
os.setsid()
from backend import server

def stop(signum, frame):
    raise KeyboardInterrupt

signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)
try:
    server.main()
except KeyboardInterrupt:
    pass
finally:
    worker=server.V4.worker
    if worker is not None and worker.poll() is None:
        worker.stdin.close()
        try:worker.wait(timeout=8)
        except subprocess.TimeoutExpired:worker.terminate()
    if server.V4.log is not None:server.V4.log.close()
PY
shiye_pid=$!
echo '拾页 ShiYe · 正在加载本地密封模型…'
echo "运行日志：$shiye_log"
if ! "$shiye_python" - "$shiye_url/api/health" "$shiye_pid" <<'PY'
import json,os,sys,time,urllib.request,ssl
for attempt in range(120):
    try:
        context=ssl.create_default_context(cafile=os.environ.get('SHIYE_TLS_CA') or os.environ.get('SHIYE_TLS_CERT')) if sys.argv[1].startswith('https:') else None
        with urllib.request.urlopen(sys.argv[1],timeout=2,context=context) as response:health=json.load(response)
        print('健康检查：'+health.get('status','unknown'),flush=True)
        required=['E2ECAEventNet','PersonEdgeGAT','ScrapbookAestheticLayoutNet','ShiYeV4AestheticCritic','YuNet']
        models=health.get('models',{})
        missing=[name for name in required if not models.get(name,{}).get('loaded')]
        if missing:
            print('核心模型未就绪：'+', '.join(missing),flush=True)
            sys.exit(1)
        optional=[name for name,entry in health.get('optionalModels',{}).items() if not entry.get('loaded')]
        if optional:print('核心模型已加载；未初始化的辅助组件：'+', '.join(optional),flush=True)
        sys.exit(0)
    except (OSError,ValueError):
        try:os.kill(int(sys.argv[2]),0)
        except ProcessLookupError:break
        time.sleep(.5)
print('健康检查未就绪，请查看运行日志。',file=sys.stderr)
sys.exit(1)
PY
then
  tail -n 25 "$shiye_log"; exit 1
fi
echo "本地访问：$shiye_url"
echo "健康接口：$shiye_url/api/health"
if [[ "$SHIYE_HOST" == "0.0.0.0" ]]; then echo "局域网协作已开启，请在邀请好友卡片中查看手机链接。"; fi
echo '按 Ctrl+C 退出服务。'
wait "$shiye_pid"
