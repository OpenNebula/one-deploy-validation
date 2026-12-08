import json
import subprocess
import sys

zone = sys.argv[1]
stopped = sys.argv[2]
expected = set(sys.argv[3:])

try:
    output = subprocess.check_output(
        ["onezone", "show", zone, "-j"],
        text=True,
        stderr=subprocess.STDOUT,
        timeout=20,
    )

    servers = json.loads(output)["ZONE"]["SERVER_POOL"]["SERVER"]

    if isinstance(servers, dict):
        servers = [servers]

    states = {
        server["NAME"]: {
            "state": str(server.get("STATE", "")),
            "term": str(server.get("TERM", "")),
        }
        for server in servers
    }

    if len(states) != len(servers) or set(states) != expected:
        raise RuntimeError(
            f"Unexpected RAFT members: {states}"
        )

    leaders = [
        name for name, server in states.items()
        if server["state"] == "3"
    ]

    if len(leaders) != 1 or leaders[0] == stopped:
        raise RuntimeError(
            f"Expected exactly one surviving leader: {states}"
        )

    leader = leaders[0]
    term = states[leader]["term"]

    if not term.isdigit():
        raise RuntimeError("Invalid RAFT term")

    for name, server in states.items():
        if name == stopped:
            continue

        expected_state = "3" if name == leader else "2"

        if (
            server["state"] != expected_state
            or server["term"] != term
        ):
            raise RuntimeError(
                f"RAFT topology not stable: {states}"
            )

    print(json.dumps({
        "leader": leader,
        "term": term,
        "servers": states,
    }, sort_keys=True))

except Exception as exc:
    print(str(exc), file=sys.stderr)
    sys.exit(1)
