import argparse
import sys
from scapy.all import rdpcap, Ether, IP, ICMP

def run(pcap_path):
    pkts = rdpcap(pcap_path)
    pairs = set()
    for p in pkts:
        if p.haslayer(Ether) and p.haslayer(IP) and p.haslayer(ICMP):
            pairs.add((p[IP].src, p[Ether].src))
    for ip, mac in sorted(pairs):
        sys.stdout.write(f"{ip} {mac}\n")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcap", required=True)
    args = ap.parse_args()
    run(args.pcap)

if __name__ == "__main__":
    main()
