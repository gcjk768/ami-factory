#!/usr/bin/env bash
# nginx from the Amazon Linux repository. The service is enabled, so an
# instance from this image serves the default page.
set -euo pipefail

dnf install -y nginx
systemctl enable nginx
nginx -v
