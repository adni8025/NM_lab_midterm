from __future__ import annotations

import sys

import NMtcpdump
import NMdhcp
import NMsnmp
import NMgithub


def _call(module, candidates):
    for name in candidates:
        fn = getattr(module, name, None)
        if callable(fn):
            return fn()
    raise AttributeError(
        f"{module.__name__} does not expose any of these callables: {', '.join(candidates)}"
    )


def run_tcpdump():
    return _call(NMtcpdump, ["main", "run", "run_tcpdump", "parse_pcap"])


def run_dhcp():
    return _call(NMdhcp, ["main", "run", "run_dhcp", "configure_dhcp"])


def run_snmp():
    return _call(NMsnmp, ["main", "run", "run_snmp", "poll_snmp"])


def run_github():
    return _call(NMgithub, ["main", "run", "run_github", "push_latest_modified_files"])


def run_all():
    run_tcpdump()
    run_dhcp()
    run_snmp()
    run_github()


def menu():
    options = {
        "1": ("Run NMtcpdump", run_tcpdump),
        "2": ("Run NMdhcp", run_dhcp),
        "3": ("Run NMsnmp", run_snmp),
        "4": ("Run NMgithub", run_github),
        "5": ("Run ALL", run_all),
        "q": ("Quit", None),
    }

    while True:
        print("\nNMmain.py")
        for k, (label, _) in options.items():
            print(f"{k}. {label}")
        choice = input("Select an option: ").strip().lower()

        if choice == "q":
            return

        action = options.get(choice, (None, None))[1]
        if action is None:
            print("Invalid option.")
            continue

        try:
            action()
            print("Done.")
        except Exception as e:
            print(f"Error: {e}")


def main():
    if len(sys.argv) > 1:
        arg = sys.argv[1].lower()
        if arg in {"tcpdump", "1"}:
            return run_tcpdump()
        if arg in {"dhcp", "2"}:
            return run_dhcp()
        if arg in {"snmp", "3"}:
            return run_snmp()
        if arg in {"github", "4"}:
            return run_github()
        if arg in {"all", "5"}:
            return run_all()
        if arg in {"menu"}:
            return menu()
        raise SystemExit("Usage: python NMmain.py [menu|tcpdump|dhcp|snmp|github|all]")
    return menu()


if __name__ == "__main__":
    main()
