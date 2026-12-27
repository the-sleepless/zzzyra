import importlib.machinery
import importlib.util
import json
import pwd
import shlex
import socket
import struct
import threading
from pathlib import Path

import pytest

PATH = Path(__file__).parent.parent / "system" / "zzzyra-greeter"
loader = importlib.machinery.SourceFileLoader("greeter", str(PATH))
greeter = importlib.util.module_from_spec(importlib.util.spec_from_loader("greeter", loader))
loader.exec_module(greeter)


def fake_greetd(path, replies):
    """Answers one connection with `replies` and records what it was asked."""
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(path))
    server.listen()
    asked = []

    def serve():
        connection, _ = server.accept()
        for reply in replies:
            head = connection.recv(4)
            if not head:
                break
            asked.append(json.loads(connection.recv(struct.unpack("=I", head)[0])))
            body = json.dumps(reply).encode()
            connection.sendall(struct.pack("=I", len(body)) + body)

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    return asked, thread


SECRET = {"type": "auth_message", "auth_message_type": "secret", "auth_message": "Password:"}
SUCCESS = {"type": "success"}


def test_a_right_password_starts_the_session(tmp_path):
    asked, thread = fake_greetd(tmp_path / "s", [SECRET, SUCCESS, SUCCESS])
    greeter.Greetd(str(tmp_path / "s")).log_in("sleep", "secret", ["lume"])
    thread.join(2)
    assert [message["type"] for message in asked] == ["create_session", "post_auth_message_response", "start_session"]
    assert asked[1]["response"] == "secret"
    assert asked[2]["cmd"] == ["lume"]
    assert "XDG_CURRENT_DESKTOP=Lume" in asked[2]["env"]


def test_a_wrong_password_cancels_the_session(tmp_path):
    refusal = {"type": "error", "error_type": "auth_error", "description": "pam"}
    asked, thread = fake_greetd(tmp_path / "s", [SECRET, refusal, SUCCESS])
    with pytest.raises(greeter.Refused, match="wrong user or password"):
        greeter.Greetd(str(tmp_path / "s")).log_in("sleep", "no", ["lume"])
    thread.join(2)
    assert asked[-1]["type"] == "cancel_session"


def test_without_accounts_the_name_is_typed():
    form = greeter.Form()
    for key in "sleep":
        assert not form.key(key)
    assert not form.key("\r")
    for key in "abc\x7f":
        form.key(key)
    assert (form.user, form.password, form.on_password) == ("sleep", "ab", True)
    assert form.key("\r")


def test_a_known_user_is_fixed_and_only_the_password_is_typed():
    form = greeter.Form(["sleep"])
    for key in ["a", "b", "\t", "\x1b[A", "\x1b[C"]:
        form.key(key)
    assert (form.user, form.password) == ("sleep", "ab")
    assert ">" not in greeter.screen(form, 80, 25) and "<" not in greeter.screen(form, 80, 25)


def test_the_arrows_show_where_there_are_more_users():
    form = greeter.Form(["ana", "bia", "caio"], last="ana")

    def marks():
        painted = greeter.screen(form, 80, 25)
        return "<" in painted, ">" in painted

    assert marks() == (False, True)
    form.key("x")
    form.key("\x1b[C")
    assert (form.user, form.password, marks()) == ("bia", "", (True, True))
    form.key("\x1b[C")
    form.key("\x1b[C")
    assert (form.user, marks()) == ("caio", (True, False))
    assert greeter.Form(["ana", "bia"], last="bia").user == "bia"


def test_only_the_accounts_of_people_are_listed():
    def account(name, uid, shell="/bin/bash"):
        return pwd.struct_passwd((name, "x", uid, uid, "", "/home/" + name, shell))

    accounts = [account("root", 0), account("bia", 1001), account("ana", 1000), account("greeter", 968), account("nobody", 65534), account("off", 1002, "/usr/bin/nologin")]
    assert greeter.people(accounts) == ["ana", "bia"]


def test_the_password_is_never_drawn():
    form = greeter.Form(["sleep"])
    for key in "hunter2":
        form.key(key)
    painted = greeter.screen(form, 80, 25)
    assert "hunter2" not in painted and "*******" in painted
    assert "user:" in painted and "password:" in painted


def test_the_session_comes_from_the_settings_file(tmp_path):
    assert greeter.session_command(tmp_path / "none")[-1] == "lume"
    (tmp_path / "conf").write_text("session = startplasma-wayland\n")
    assert greeter.session_command(tmp_path / "conf")[-1] == "startplasma-wayland"


def test_no_word_of_the_session_command_needs_quoting():
    # greetd joins them into a shell line as they are.
    assert all(shlex.quote(word) == word for word in greeter.session_command("/nonexistent"))
