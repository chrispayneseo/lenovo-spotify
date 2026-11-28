"""Dock detection: is this Mac connected to the desk by Ethernet?

Read-only. Parses `networksetup -listallhardwareports` and `ifconfig <dev>`;
changes no network settings. The parsing functions take text so they can be
tested with canned output on any OS.
"""
import re, subprocess

_PORT_RE = re.compile(r"Hardware Port:\s*(.+?)\s*\nDevice:\s*(\S+)", re.M)
# Ports that are never the desk cable. Adapters are often named after their chip
# (e.g. "AX88179A"), so wired ports are not recognised by name but by the link
# itself (see link_up).
_NOT_WIRED = re.compile(r"wi-?fi|airport|bridge|bluetooth|iphone|ipad|vpn|tunnel|thunderbolt \d", re.I)


def wired_devices(hardware_ports_text):
    """Device names (en5, ...) of hardware ports that could be a wired adapter."""
    return [dev for name, dev in _PORT_RE.findall(hardware_ports_text) if not _NOT_WIRED.search(name)]


def link_up(ifconfig_text):
    """True for an active Ethernet link (media like 1000baseT) with a real IPv4 address."""
    if not re.search(r"^\s*status:\s*active\s*$", ifconfig_text, re.M):
        return False
    if not re.search(r"^\s*media:.*\d+base", ifconfig_text, re.M | re.I):
        return False
    for ip in re.findall(r"^\s*inet\s+(\d+\.\d+\.\d+\.\d+)", ifconfig_text, re.M):
        if not ip.startswith("169.254.") and not ip.startswith("127."):
            return True
    return False


def _run(argv):
    return subprocess.run(argv, capture_output=True, text=True, timeout=5).stdout


def raw_docked(run=_run):
    """Instantaneous state: any Ethernet-type port connected right now."""
    try:
        for dev in wired_devices(run(["networksetup", "-listallhardwareports"])):
            if link_up(run(["ifconfig", dev])):
                return True
    except (OSError, subprocess.SubprocessError):
        return False
    return False


class DockState:
    """Debounced docked flag: a new value must hold for `hold` seconds."""

    def __init__(self, hold=3.0):
        self.hold = hold
        self.docked = False
        self.since = None          # epoch when it became docked, else None
        self._cand = False
        self._cand_at = None

    def start(self, raw, now):
        """Take the first reading as the committed state (no debounce at start-up)."""
        self.docked = raw
        self.since = int(now) if raw else None

    def update(self, raw, now):
        """Feed the instantaneous value; returns True if the committed state changed."""
        if raw == self.docked:
            self._cand_at = None
            return False
        if self._cand_at is None or raw != self._cand:
            self._cand, self._cand_at = raw, now
            return False
        if now - self._cand_at >= self.hold:
            self.docked = raw
            self.since = int(now) if raw else None
            self._cand_at = None
            return True
        return False
