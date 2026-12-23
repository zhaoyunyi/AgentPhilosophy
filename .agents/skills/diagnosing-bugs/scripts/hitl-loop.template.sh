#!/usr/bin/env bash
set -euo pipefail

artifact_dir="${TMPDIR:-/tmp}/diagnosing-bugs-hitl"
mkdir -p "$artifact_dir"

echo "1. 执行触发问题所需的人工步骤。"
echo "2. 完成后按回车，让脚本采集项目指定的日志或截图。"
read -r

echo "证据目录：$artifact_dir"
