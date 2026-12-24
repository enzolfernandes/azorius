"""Iniciar com o Windows: liga, desliga e respeita o Gerenciador de Tarefas."""

from __future__ import annotations

import os

import pytest

from services import startup


@pytest.fixture
def entry(tmp_path):
    if os.name != "nt":
        pytest.skip("registro do Windows")
    # Nome próprio: o teste não toca na entrada do Azorius instalado.
    entry = startup.WindowsStartup("Azorius (teste automático)", tmp_path)
    yield entry
    entry.turn(False)


def test_turns_on_and_off(entry, tmp_path):
    assert not entry.is_on
    entry.turn(True)
    assert entry.is_on
    command = entry._read(startup._RUN)
    assert "pythonw.exe" in command and str(tmp_path) in command and startup.QUIET in command
    entry.turn(False)
    assert not entry.is_on and entry._read(startup._RUN) is None
    entry.turn(False)


def test_disabled_in_task_manager_counts_as_off(entry):
    entry.turn(True)
    with startup.winreg.CreateKey(startup.winreg.HKEY_CURRENT_USER, startup._APPROVED) as key:
        mark = bytes([3]) + bytes(11)
        startup.winreg.SetValueEx(key, entry._name, 0, startup.winreg.REG_BINARY, mark)
    assert not entry.is_on
    entry.turn(True)
    assert entry.is_on


def test_entry_of_a_moved_folder_counts_as_off(entry, tmp_path):
    entry.turn(True)
    assert not startup.WindowsStartup(entry._name, tmp_path / "outra").is_on
