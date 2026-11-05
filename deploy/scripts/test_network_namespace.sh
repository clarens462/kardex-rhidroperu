#!/usr/bin/env bash
# OS boundary for local tests on a prepared Linux machine. No veth, DNS or Internet route.
set -euo pipefail
[ "$(uname -s)" = Linux ] || { echo 'requires Linux network namespaces'; exit 2; }
for binary in unshare ip; do command -v "$binary" >/dev/null || { echo "missing $binary"; exit 2; }; done
[ "$#" -gt 0 ] || { echo 'supply the local test command'; exit 2; }
exec unshare --user --map-root-user --net -- bash -euo pipefail -c '
  ip link set lo up
  [ -z "$(ip route show default)" ] || { echo "unexpected external route"; exit 3; }
  [ "$(ls /sys/class/net | wc -l)" -eq 1 ] || { echo "unexpected network interface"; exit 3; }
  unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
  exec "$@"
' -- "$@"
