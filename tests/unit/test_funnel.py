"""O link público, com um `tailscale` de mentira."""

import io

import pytest

from services import funnel


class FakeProcess:
    def __init__(self, output):
        self.stdout = io.StringIO(output)
        self.terminated = False

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return 0 if self.terminated else None

    def terminate(self):
        self.terminated = True


@pytest.fixture
def run(monkeypatch):
    def run_with(outputs):
        commands, events = [], []

        def popen(command, **kwargs):
            commands.append(command[1:])
            return FakeProcess(outputs[len(commands) - 1])

        monkeypatch.setattr(funnel, "_program", lambda: "tailscale")
        monkeypatch.setattr(funnel.subprocess, "Popen", popen)
        funnel.Funnel(8502, lambda *event: events.append(event)).run()
        return commands, events

    return run_with


def test_link_is_reported_and_never_runs_in_background(run):
    commands, events = run(
        ["Available on the internet:\n\nhttps://pc.exemplo.ts.net:8443/\n|-- proxy http://127.0.0.1:8502\n"]
    )
    assert commands == [["funnel", "--https=8443", "8502"]]
    assert events[0] == ("link", "https://pc.exemplo.ts.net:8443")
    assert events[1][0] == "link_error"  # o processo terminou, então o link caiu


def test_busy_port_tries_the_next_one(run):
    commands, events = run(
        ["error: port in use\n", "Available on the internet:\nhttps://pc.exemplo.ts.net:10000/\n"]
    )
    assert commands[1] == ["funnel", "--https=10000", "8502"]
    assert events[0] == ("link", "https://pc.exemplo.ts.net:10000")


def test_approval_and_failure_reach_the_host(run):
    _, events = run(
        ["To enable, visit:\n\n https://login.tailscale.com/f/funnel?node=abc\n", "error: denied\n"]
    )
    assert events[0] == ("approve", "https://login.tailscale.com/f/funnel?node=abc")
    assert events[-1][0] == "link_error" and "denied" in events[-1][1]


def test_missing_tailscale(monkeypatch):
    events = []
    monkeypatch.setattr(funnel, "_program", lambda: None)
    funnel.Funnel(8502, lambda *event: events.append(event)).run()
    assert events == [("link_error", funnel.NOT_INSTALLED)]
