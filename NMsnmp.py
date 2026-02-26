import argparse
import ipaddress
import json
import time
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pysnmp.hlapi import SnmpEngine, CommunityData, UdpTransportTarget, ContextData, ObjectType, ObjectIdentity, getCmd, nextCmd

OID_IFDESCR = (1, 3, 6, 1, 2, 1, 2, 2, 1, 2)
OID_IFOPERSTATUS = (1, 3, 6, 1, 2, 1, 2, 2, 1, 8)
OID_IPADDRESSIFINDEX = (1, 3, 6, 1, 2, 1, 4, 34, 1, 3)

CPU_OLD_GET = [
    (1, 3, 6, 1, 4, 1, 9, 2, 1, 57, 0),
    (1, 3, 6, 1, 4, 1, 9, 2, 1, 58, 0),
    (1, 3, 6, 1, 4, 1, 9, 2, 1, 56, 0),
]

CPM_5SEC_BASE = (1, 3, 6, 1, 4, 1, 9, 9, 109, 1, 1, 1, 1, 6)
CPM_1MIN_BASE = (1, 3, 6, 1, 4, 1, 9, 9, 109, 1, 1, 1, 1, 7)
CPM_5MIN_BASE = (1, 3, 6, 1, 4, 1, 9, 9, 109, 1, 1, 1, 1, 8)

HR_PROCESSOR_LOAD_BASE = (1, 3, 6, 1, 2, 1, 25, 3, 3, 1, 2)

def snmp_get(host, community, oid_tuple, port, timeout, retries):
    it = getCmd(
        SnmpEngine(),
        CommunityData(community, mpModel=1),
        UdpTransportTarget((host, port), timeout=timeout, retries=retries),
        ContextData(),
        ObjectType(ObjectIdentity(oid_tuple)),
    )
    errInd, errStat, errIdx, varBinds = next(it)
    if errInd:
        raise RuntimeError(str(errInd))
    if errStat:
        raise RuntimeError(f"{errStat.prettyPrint()} at {errIdx}")
    return varBinds[0][1]

def snmp_walk(host, community, base_oid_tuple, port, timeout, retries):
    out = []
    for (errInd, errStat, errIdx, varBinds) in nextCmd(
        SnmpEngine(),
        CommunityData(community, mpModel=1),
        UdpTransportTarget((host, port), timeout=timeout, retries=retries),
        ContextData(),
        ObjectType(ObjectIdentity(base_oid_tuple)),
        lexicographicMode=False,
    ):
        if errInd:
            raise RuntimeError(str(errInd))
        if errStat:
            raise RuntimeError(f"{errStat.prettyPrint()} at {errIdx}")
        for oid, val in varBinds:
            out.append((oid.asTuple(), val))
    return out

def parse_ip_from_ipaddressifindex_oid(oid_tuple, base_oid_tuple):
    if len(oid_tuple) <= len(base_oid_tuple):
        return None
    s = oid_tuple[len(base_oid_tuple):]
    if len(s) < 2:
        return None
    addr_type = s[0]
    addr_len = s[1]
    if len(s) < 2 + addr_len:
        return None
    addr_bytes = list(s[2:2 + addr_len])

    if addr_type == 1 and addr_len == 4:
        return "ipv4", ".".join(str(x) for x in addr_bytes)

    if addr_type == 2 and addr_len == 16:
        raw = bytes(addr_bytes)
        return "ipv6", ipaddress.IPv6Address(raw).compressed

    if addr_type == 4 and addr_len >= 20:
        raw = bytes(addr_bytes[:16])
        return "ipv6", ipaddress.IPv6Address(raw).compressed

    return None

def collect_router(host, community, port, timeout, retries):
    if_descr_rows = snmp_walk(host, community, OID_IFDESCR, port, timeout, retries)
    if_descr = {}
    for oid_t, val in if_descr_rows:
        idx = int(oid_t[-1])
        if_descr[idx] = str(val)

    if_status_rows = snmp_walk(host, community, OID_IFOPERSTATUS, port, timeout, retries)
    if_status = {}
    for oid_t, val in if_status_rows:
        idx = int(oid_t[-1])
        name = if_descr.get(idx, f"ifIndex{idx}")
        if_status[name] = "up" if int(val) == 1 else "down"

    addr_rows = snmp_walk(host, community, OID_IPADDRESSIFINDEX, port, timeout, retries)
    ipv4_by_if = {}
    ipv6_by_if = {}
    for oid_t, val in addr_rows:
        parsed = parse_ip_from_ipaddressifindex_oid(oid_t, OID_IPADDRESSIFINDEX)
        if not parsed:
            continue
        fam, addr = parsed
        if_index = int(val)
        if_name = if_descr.get(if_index, f"ifIndex{if_index}")
        if fam == "ipv4":
            ipv4_by_if.setdefault(if_name, [])
            if addr not in ipv4_by_if[if_name]:
                ipv4_by_if[if_name].append(addr)
        else:
            ipv6_by_if.setdefault(if_name, [])
            if addr not in ipv6_by_if[if_name]:
                ipv6_by_if[if_name].append(addr)

    return {"ipv4": ipv4_by_if, "ipv6": ipv6_by_if}, if_status

def _vals_from_walk(rows):
    vals = []
    for _, v in rows:
        try:
            n = int(v)
            if 0 <= n <= 100:
                vals.append(n)
        except Exception:
            pass
    return vals

def get_cpu_percent(host, community, port, timeout, retries):
    old_vals = []
    for oid in CPU_OLD_GET:
        try:
            n = int(snmp_get(host, community, oid, port, timeout, retries))
            if 0 <= n <= 100:
                old_vals.append(n)
        except Exception:
            pass
    if any(v > 0 for v in old_vals):
        return float(max(old_vals))

    for base in (CPM_5SEC_BASE, CPM_1MIN_BASE, CPM_5MIN_BASE):
        try:
            vals = _vals_from_walk(snmp_walk(host, community, base, port, timeout, retries))
            if vals:
                return float(max(vals))
        except Exception:
            pass

    try:
        vals = _vals_from_walk(snmp_walk(host, community, HR_PROCESSOR_LOAD_BASE, port, timeout, retries))
        if vals:
            return float(sum(vals) / len(vals))
    except Exception:
        pass

    if old_vals:
        return float(max(old_vals))
    raise RuntimeError("No CPU OID responded on R1")

def poll_cpu(host, community, port, timeout, retries, duration, interval):
    t0 = time.monotonic()
    next_t = 0.0
    times = []
    values = []
    while True:
        now = time.monotonic() - t0
        if now >= duration:
            break
        cpu = get_cpu_percent(host, community, port, timeout, retries)
        times.append(now)
        values.append(cpu)
        next_t += interval
        sleep_for = next_t - (time.monotonic() - t0)
        if sleep_for > 0:
            time.sleep(sleep_for)
    return times, values

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--community", required=True)
    ap.add_argument("--port", type=int, default=161)
    ap.add_argument("--timeout", type=float, default=2.0)
    ap.add_argument("--retries", type=int, default=1)

    ap.add_argument("--r1", required=True)
    ap.add_argument("--r2", default="10.0.2.51")
    ap.add_argument("--r3", default="10.0.2.52")
    ap.add_argument("--r4", default="192.0.2.1")
    ap.add_argument("--r5", default="10.0.2.5")

    ap.add_argument("--out", default="NMsnmp_output.txt")
    ap.add_argument("--jpg", default="NMsnmp_cpu_R1.jpg")

    ap.add_argument("--duration", type=float, default=120.0)
    ap.add_argument("--interval", type=float, default=5.0)
    args = ap.parse_args()

    routers = {"R1": args.r1, "R2": args.r2, "R3": args.r3, "R4": args.r4, "R5": args.r5}

    addresses = {}
    statuses = {}

    for name, host in routers.items():
        addr, st = collect_router(host, args.community, args.port, args.timeout, args.retries)
        addresses[name] = addr
        statuses[name] = st

    payload = {"addresses": addresses, "interface_status": statuses}
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    x, y = poll_cpu(routers["R1"], args.community, args.port, args.timeout, args.retries, args.duration, args.interval)
    plt.figure()
    plt.plot(x, y)
    plt.xlabel("Seconds")
    plt.ylabel("CPU Utilization (%)")
    plt.title("R1 CPU Utilization (5s intervals, 2 minutes)")
    plt.ylim(0, 100)
    plt.grid(True)
    plt.tight_layout()
    plt.savefig(args.jpg, format="jpg")
    plt.close()

    print(args.out)
    print(args.jpg)

if __name__ == "__main__":
    main()
