# Autor: George Barbosa
"""Porta RMR do Traffic Steering por execução: o bind() na 4560 sai em outra porta, sem alterar o original."""
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.closed_loop import portas
from scripts.closed_loop.ts_driver import TS_PORT, _free_port

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="LD_PRELOAD e /proc/net/tcp")


def test_acusa_a_porta_com_dois_em_escuta():
    with socket.socket() as a, socket.socket() as b:
        for s in (a, b):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        a.bind(("127.0.0.1", 0))
        porta = a.getsockname()[1]
        assert portas.em_escuta(porta) == 0
        a.listen()
        assert portas.em_escuta(porta) == 1 and porta not in portas.em_disputa()
        assert porta in portas.conferir_execucao()
        b.bind(("127.0.0.1", porta))
        b.listen()
        assert porta in portas.em_disputa()      # o caso das duas filas da cl_pr11
        with pytest.raises(RuntimeError, match=str(porta)):
            portas.conferir_execucao()


@pytest.mark.skipif(shutil.which("gcc") is None, reason="sem gcc")
def test_bind_troca_so_a_porta_fixa(tmp_path):
    so = tmp_path / "librdl_porta.so"
    subprocess.run(["gcc", "-shared", "-fPIC", "-o", str(so), str(ROOT / "xapps-originais/ts/porta_rmr.c"), "-ldl"], check=True)
    nova, outra = _free_port(), _free_port()
    cod = ("import socket,sys\nfor p in map(int, sys.argv[1:]):\n"
           "    s=socket.socket(); s.bind(('127.0.0.1', p)); print(s.getsockname()[1]); s.close()")
    env = dict(os.environ, LD_PRELOAD=str(so), RDL_PORTA_DE=str(TS_PORT), RDL_PORTA_PARA=str(nova))
    r = subprocess.run([sys.executable, "-c", cod, str(TS_PORT), str(outra)], env=env, capture_output=True, text=True, check=True)
    assert r.stdout.split() == [str(nova), str(outra)]
    assert f"porta RMR em uso: {nova}" in r.stderr
