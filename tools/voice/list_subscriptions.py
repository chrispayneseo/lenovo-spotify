#!/usr/bin/env python3
"""Lists your Pocket Casts subscriptions (title and show id), read-only, so you can pick the ones for the clock's Pocket Casts
long-press list. Run it on the Dell, where the Pocket Casts login already lives:

    set -a; . ~/work/clock-voice/env; set +a
    python3 tools/voice/list_subscriptions.py            # everything
    python3 tools/voice/list_subscriptions.py news       # only titles containing "news"

Then on the Mac, for each show you want:
    python3 ~/deck-agent/deck_agent.py add-podcast <show id> "<title>"
Or let it write those commands for you: --commands takes names to look for (punctuation and spaces are ignored, so "restishistory"
finds "The Rest Is History"; an exact title like "Leedsista ⭑彡" is matched exactly first) and prints one ready-to-run add-podcast line per show that matches exactly one subscription:
    python3 tools/voice/list_subscriptions.py --commands squareball leedsista newsagents
If the email/password are not in the environment you are asked for them (the password is not shown and is not saved).
"""
import getpass, os, re, shlex, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pocketcasts_client as pc


def norm(text):
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def command_lines(shows, terms):
    """(lines to run, warnings): one add-podcast line per term that matches exactly one subscription."""
    lines, warns = [], []
    for term in terms:
        exact = sorted(((t or ""), u) for u, t in shows.items() if (t or "").strip().lower() == term.strip().lower())     # an exact title always wins
        hits = exact or sorted(((t or ""), u) for u, t in shows.items() if norm(term) and norm(term) in norm(t))
        if not hits: warns.append("no subscription matches %r" % term)
        elif len(hits) > 1: warns.append("%r matches %d shows, be more specific: %s" % (term, len(hits), "; ".join(t for t, _ in hits)))
        else: lines.append("python3 ~/deck-agent/deck_agent.py add-podcast %s %s" % (hits[0][1], shlex.quote(hits[0][0])))
    return lines, warns


def main(argv):
    email = os.environ.get("POCKETCASTS_EMAIL") or input("Pocket Casts email: ")
    password = os.environ.get("POCKETCASTS_PASSWORD") or getpass.getpass("Pocket Casts password: ")
    client = pc.PocketCasts(email, password, write=False)          # write=False: nothing can be changed in your account
    shows = client._shows(force=True)
    if not shows:
        print("No subscriptions found (login failed, or none).", file=sys.stderr)
        return 1
    if len(argv) > 1 and argv[1] == "--commands":
        lines, warns = command_lines(shows, argv[2:])
        for l in lines: print(l)
        for w in warns: print("WARNING: " + w, file=sys.stderr)
        return 0 if lines else 1
    want = " ".join(argv[1:]).lower()
    rows = sorted(((t or "").lower(), t or "", u) for u, t in shows.items() if want in (t or "").lower())
    for _, title, uuid in rows:
        print("%-40s %s" % (title[:40], uuid))
    print("\n%d shown of %d. Add one with:  python3 ~/deck-agent/deck_agent.py add-podcast <show id> \"<title>\"" % (len(rows), len(shows)), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
