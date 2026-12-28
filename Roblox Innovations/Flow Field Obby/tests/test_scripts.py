"""What holds for every one of our Roblox games: four scripts, no outdated calls, Roblox's own rules, and it starts.

This file, pretend_roblox.py and pretend_roblox.luau are the same in all seven games, so each game can be taken out alone.
"""

import re

from pretend_roblox import CLIENT, CONFIG, MODULE, SCRIPTS, SERVER, play

server, client, config = SCRIPTS[SERVER], SCRIPTS[CLIENT], SCRIPTS[CONFIG]


# ---------------------------------------------------------------------------
# Four scripts that know each other
# ---------------------------------------------------------------------------

def test_has_four_scripts():
    assert len(SCRIPTS) == 4


def test_has_one_config():
    assert len([name for name in SCRIPTS if name.endswith("Config")]) == 1


def test_has_one_server():
    assert len([name for name in SCRIPTS if name.endswith("Server")]) == 1


def test_has_one_client():
    assert len([name for name in SCRIPTS if name.endswith("Client")]) == 1


def test_has_one_shared_module():
    assert len([name for name in SCRIPTS if not name.endswith(("Config", "Server", "Client"))]) == 1


def test_config_returns_table():
    assert re.search(r"^return\s+\w+", config, re.MULTILINE)


def test_module_returns_table():
    assert re.search(r"^return\s+\w+", SCRIPTS[MODULE], re.MULTILINE)


def test_server_requires_config():
    assert CONFIG in server


def test_server_requires_module():
    assert MODULE in server


def test_client_requires_config():
    assert CONFIG in client


def test_config_not_empty():
    assert len(re.findall(r"Config\.\w+\s*=", config)) >= 3


def test_no_hardcoded_player_ids():
    assert not re.findall(r"\b\d{7,}\b", config)


def test_every_script_has_a_header():
    for name, source in SCRIPTS.items():
        assert re.search(r"^--", "\n".join(source.splitlines()[:5]), re.MULTILINE), name


# ---------------------------------------------------------------------------
# Roblox's own rules, from create.roblox.com/docs
# ---------------------------------------------------------------------------

DEPRECATED = [
    (r"(?<!task\.)(?<!\w)wait\s*\(", "Use task.wait() instead of wait()"),
    (r"(?<!task\.)(?<!\w)spawn\s*\(", "Use task.spawn() instead of spawn()"),
    (r"(?<!task\.)(?<!\w)delay\s*\(", "Use task.delay() instead of delay()"),
    (r"(?<!os\.)(?<!\w)tick\s*\(", "Use os.clock() instead of tick()"),
    (r":connect\s*\(", "Use :Connect(), lowercase is deprecated"),
]


def test_no_deprecated_calls():
    found = [f"{name}:{number}: {advice}" for name, source in SCRIPTS.items()
             for number, line in enumerate(source.splitlines(), 1) if not line.lstrip().startswith("--")
             for pattern, advice in DEPRECATED if re.search(pattern, line)]
    assert not found, "\n".join(found)


def test_written_text_gets_filtered():
    """Roblox removes games that show players unfiltered text."""
    if any('Instance.new("TextBox")' in source for source in SCRIPTS.values()):
        assert "FilterStringAsync(" in server and "GetNonChatStringForBroadcastAsync(" in server


def test_unreadable_save_is_never_replaced():
    """When the DataStore can't be read, the player's real save has to survive."""
    if "SetAsync(" in server:
        save = server[server.index("local function savePlayerData("):server.index("SetAsync(")]
        assert re.search(r"if not data or \S*unreadable\S* then return end", save)


# ---------------------------------------------------------------------------
# In the pretend Roblox
# ---------------------------------------------------------------------------

def test_it_starts(tmp_path):
    """The server, two players who come and go, and the client on a player's screen."""
    play("""
        start() run(1)
        local ann, bob = join(1, "Ann"), join(2, "Bob")
        body(ann) body(bob) run(1)
        client(ann) beat(30)
        leave(bob) beat(5) leave(ann) beat(5)
        check(#warnings == 0, "no warnings: " .. table.concat(warnings, ", "))
    """, tmp_path)
