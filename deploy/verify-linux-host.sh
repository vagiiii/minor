#!/usr/bin/env bash
# Run on the target Linux host after provisioning tracedf and worker.env.
set -Eeuo pipefail
UNIT="tracedf-worker.service"
fail() { echo "FAIL: $*" >&2; exit 1; }
[[ "$(uname -s)" == "Linux" ]] || fail "this acceptance script must run on Linux"
command -v systemctl >/dev/null || fail "systemd is required"
command -v systemd-analyze >/dev/null || fail "systemd-analyze is required"
systemd-analyze verify "/etc/systemd/system/$UNIT" || fail "systemd unit validation failed"
id tracedf >/dev/null 2>&1 || fail "dedicated tracedf account is missing"
[[ -r /etc/trace-df/worker.env ]] || fail "worker environment file is missing"
for path in /var/lib/trace-df/db /var/lib/trace-df/evidence /var/lib/trace-df/tmp; do
  [[ -d "$path" && -w "$path" ]] || fail "required writable service directory missing or not writable: $path"
done
systemctl daemon-reload
systemctl restart "$UNIT"
systemctl is-active --quiet "$UNIT" || fail "isolated worker service did not start"
pid="$(systemctl show "$UNIT" --property=MainPID --value)"
[[ "$pid" =~ ^[1-9][0-9]*$ && -r "/proc/$pid/status" ]] || fail "worker MainPID is unavailable"
uid="$(awk '/^Uid:/ {print $2}' "/proc/$pid/status")"
[[ "$uid" != "0" ]] || fail "worker is running as root"
grep -q '^NoNewPrivs:[[:space:]]*1$' "/proc/$pid/status" || fail "NoNewPrivileges is not active"
grep -q '^Seccomp:[[:space:]]*2$' "/proc/$pid/status" || fail "kernel seccomp filter is not active"
worker_net="$(readlink "/proc/$pid/ns/net")"
init_net="$(readlink /proc/1/ns/net)"
[[ "$worker_net" != "$init_net" ]] || fail "worker does not have a private network namespace"
worker_mnt="$(readlink "/proc/$pid/ns/mnt")"
init_mnt="$(readlink /proc/1/ns/mnt)"
[[ "$worker_mnt" != "$init_mnt" ]] || fail "worker does not have a private mount namespace"
echo "PASS: worker service is active under UID $uid"
echo "PASS: NoNewPrivs=1 and Seccomp=2 are enforced by the running kernel"
echo "PASS: worker network and mount namespaces are private"
echo "PASS: required worker data directories are writable"
echo "Worker PID: $pid"
echo "Network namespace: $worker_net"
echo "Mount namespace: $worker_mnt"
echo "Record this output with the deployment's parser-isolation test results."
