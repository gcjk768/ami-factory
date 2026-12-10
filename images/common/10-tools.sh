#!/usr/bin/env bash
# Tools that every image contains. Each version is pinned: the CVE gate reads
# the NAME_VERSION lines of this file.
set -euo pipefail

JQ_VERSION="1.8.2"
YQ_VERSION="4.54.3"

curl -fsSL -o /usr/local/bin/jq "https://github.com/jqlang/jq/releases/download/jq-${JQ_VERSION}/jq-linux-amd64"
curl -fsSL -o /usr/local/bin/yq "https://github.com/mikefarah/yq/releases/download/v${YQ_VERSION}/yq_linux_amd64"
chmod 0755 /usr/local/bin/jq /usr/local/bin/yq

jq --version
yq --version
