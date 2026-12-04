#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_DIR"

ENV_FILE="$ROOT_DIR/.env.deploy"
if [[ ! -f "$ENV_FILE" ]]; then
  echo "❌ 未找到 .env.deploy，请先复制 .env.deploy.example 为 .env.deploy 并填写服务器密码。"
  exit 1
fi

# 加载部署配置（不回显密码）
set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

: "${DEPLOY_HOST:?请在 .env.deploy 中设置 DEPLOY_HOST}"
: "${DEPLOY_USER:?请在 .env.deploy 中设置 DEPLOY_USER}"
: "${DEPLOY_PASS:?请在 .env.deploy 中设置 DEPLOY_PASS}"
: "${DEPLOY_DIR:?请在 .env.deploy 中设置 DEPLOY_DIR}"
SITE_URL="${SITE_URL:-https://learnboy.cn/}"

ARCHIVE_LOCAL="/tmp/learnpark-dist.tar.gz"
ARCHIVE_REMOTE="/tmp/learnpark-dist.tar.gz"
SERVER_PY_LOCAL="$ROOT_DIR/server/server.py"
SERVER_PY_REMOTE="/opt/learnpark-api/server.py"
SCHEMA_LOCAL="$ROOT_DIR/server/schema.sql"

echo "🔨 [1/3] 正在构建生产包 (npm run build)..."
npm run build

echo "📦 [2/3] 正在打包 dist/ ..."
COPYFILE_DISABLE=1 tar -czf "$ARCHIVE_LOCAL" -C dist .

echo "🚀 [3/3] 正在上传前后端并部署到 ${DEPLOY_USER}@${DEPLOY_HOST} ..."
export DEPLOY_HOST DEPLOY_USER DEPLOY_PASS DEPLOY_DIR ARCHIVE_LOCAL ARCHIVE_REMOTE SERVER_PY_LOCAL SERVER_PY_REMOTE SCHEMA_LOCAL

expect <<'EOF'
set timeout 120
set host $env(DEPLOY_HOST)
set user $env(DEPLOY_USER)
set pass $env(DEPLOY_PASS)
set dir  $env(DEPLOY_DIR)
set loc  $env(ARCHIVE_LOCAL)
set rem  $env(ARCHIVE_REMOTE)
set srv_loc $env(SERVER_PY_LOCAL)
set srv_rem $env(SERVER_PY_REMOTE)
set schema_loc $env(SCHEMA_LOCAL)

spawn scp -o StrictHostKeyChecking=no $loc ${user}@${host}:${rem}
expect {
  "password:" { send -- "${pass}\r"; exp_continue }
  eof
}
catch wait result
if {[lindex $result 3] != 0} {
  puts "❌ 前端包上传失败"
  exit 1
}

if {[file exists $srv_loc]} {
  spawn scp -o StrictHostKeyChecking=no $srv_loc ${user}@${host}:${srv_rem}.new
  expect {
    "password:" { send -- "${pass}\r"; exp_continue }
    eof
  }
  catch wait result
  if {[lindex $result 3] != 0} {
    puts "❌ 后端脚本上传失败"
    exit 1
  }
}

if {[file exists $schema_loc]} {
  spawn scp -o StrictHostKeyChecking=no $schema_loc ${user}@${host}:/tmp/lp_schema.sql
  expect {
    "password:" { send -- "${pass}\r"; exp_continue }
    eof
  }
}

set cmd "mkdir -p ${dir} && rm -rf ${dir}/* && tar -xzf ${rem} -C ${dir} && chmod -R a+rX ${dir} && rm -f ${rem} && if \[ -f ${srv_rem}.new \]; then mv ${srv_rem}.new ${srv_rem} && chmod +x ${srv_rem} && mysql -uroot < /tmp/lp_schema.sql; rm -f /tmp/lp_schema.sql; systemctl restart learnpark-api; fi"
spawn ssh -o StrictHostKeyChecking=no ${user}@${host} $cmd
expect {
  "password:" { send -- "${pass}\r"; exp_continue }
  eof
}
catch wait result
if {[lindex $result 3] != 0} {
  puts "❌ 远端解压或服务重启失败"
  exit 1
}
EOF

rm -f "$ARCHIVE_LOCAL"
echo ""
echo "✅ 部署完成！线上地址：${SITE_URL}"
