# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Correções que o entrypoint do NORI aplica ao coletor de estatísticas do 5G-LENA (achado 122)."""

import re
import subprocess
import sys
from pathlib import Path

ENTRYPOINT = Path(__file__).parents[2] / "deploy/helm/nori-ns3/files/entrypoint.sh"
ORIGINAL = """void
NrBearerStatsConnector::EnsureConnected()
{
    if (!m_connected)
    {
        m_connected = true;
    }
}

void
NrBearerStatsConnector::ConnectSrb0Traces()
{
    auto it = m_ueManagerPathByCellIdRnti.find(key);
    NS_ASSERT(it != m_ueManagerPathByCellIdRnti.end());
}
"""


def aplica(tmp_path, texto):
    fonte = ENTRYPOINT.read_text(encoding="utf-8")
    codigo = re.search(r"python3 - \"\$CONECTOR\" <<'PY'[^\n]*\n(.*?)\nPY\n", fonte, re.S)[1]
    alvo = tmp_path / "conector.cc"
    alvo.write_text(texto, encoding="utf-8")
    r = subprocess.run([sys.executable, "-X", "utf8", "-c", codigo, str(alvo)], capture_output=True, text=True)
    return r.returncode, alvo.read_text(encoding="utf-8")


def test_aplica_as_duas_correcoes_e_nao_repete(tmp_path):
    codigo, novo = aplica(tmp_path, ORIGINAL)
    assert codigo == 0 and "NS_ASSERT(it" not in novo
    for sinal in ("RadioLinkFailure", "HandoverEndError"):
        assert novo.count(f'"{sinal}"') == 1
    assert novo.count("m_imsiSeenUe.erase(imsi)") == novo.count("m_imsiSeenGnb.erase(imsi)") == 1
    assert novo.count("{") == novo.count("}") and novo.count("(") == novo.count(")")
    assert aplica(tmp_path, novo) == (0, novo)


def test_nori_que_ja_tem_a_primeira_recebe_so_a_segunda(tmp_path):
    _, completo = aplica(tmp_path, ORIGINAL)
    i, j = completo.index("        // [xapp-rdl] queda"), completo.index("        m_connected = true;")
    assert aplica(tmp_path, completo[:i] + completo[j:]) == (0, completo)


def test_para_se_o_arquivo_mudou(tmp_path):
    codigo, igual = aplica(tmp_path, ORIGINAL.replace("m_connected = true", "m_ligado = true"))
    assert codigo != 0 and "[xapp-rdl]" not in igual
