import argparse
from pysnmp.hlapi import SnmpEngine, CommunityData, UdpTransportTarget, ContextData, ObjectType, ObjectIdentity, nextCmd, getCmd

def snmp_get(host, community, oid, timeout=2, retries=1):
    it = getCmd(
        SnmpEngine(),
        CommunityData(community, mpModel=1),
        UdpTransportTarget((host, 161), timeout=timeout, retries=retries),
        ContextData(),
        ObjectType(ObjectIdentity(oid))
    )
    errInd, errStat, errIdx, varBinds = next(it)
    if errInd:
        raise RuntimeError(str(errInd))
    if errStat:
        raise RuntimeError(f"{errStat.prettyPrint()} at {errIdx}")
    return [(vb[0].prettyPrint(), vb[1].prettyPrint()) for vb in varBinds]

def snmp_walk(host, community, oid, timeout=2, retries=1, max_rows=50):
    out = []
    for errInd, errStat, errIdx, varBinds in nextCmd(
        SnmpEngine(),
        CommunityData(community, mpModel=1),
        UdpTransportTarget((host, 161), timeout=timeout, retries=retries),
        ContextData(),
        ObjectType(ObjectIdentity(oid)),
        lexicographicMode=False
    ):
        if errInd:
            raise RuntimeError(str(errInd))
        if errStat:
            raise RuntimeError(f"{errStat.prettyPrint()} at {errIdx}")
        for vb in varBinds:
            out.append((vb[0].prettyPrint(), vb[1].prettyPrint()))
            if len(out) >= max_rows:
                return out
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", required=True)
    ap.add_argument("--community", required=True)
    args = ap.parse_args()

    print("sysName")
    print(snmp_get(args.host, args.community, "1.3.6.1.2.1.1.5.0"))
    print("ifDescr sample")
    print(snmp_walk(args.host, args.community, "1.3.6.1.2.1.2.2.1.2", max_rows=25))
    print("ifOperStatus sample")
    print(snmp_walk(args.host, args.community, "1.3.6.1.2.1.2.2.1.8", max_rows=25))
    print("ipAddressIfIndex sample")
    print(snmp_walk(args.host, args.community, "1.3.6.1.2.1.4.34.1.3", max_rows=40))

if __name__ == "__main__":
    main()
