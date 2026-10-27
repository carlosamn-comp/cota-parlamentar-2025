"""Hook PreToolUse: bloqueia edição manual do snapshot versionado.

Os arquivos de data/raw e data/externo têm o hash registrado no manifesto da coleta;
qualquer edição faria a preparação parar com "snapshot alterado". Eles só mudam pelo
comando de coleta, que roda pelo terminal e não passa por este hook.
"""

import json
import sys

PASTAS_PROTEGIDAS = ("/data/raw/", "/data/externo/")

sys.stderr.reconfigure(encoding="utf-8")  # no Windows, o padrão seria cp1252
try:
    evento = json.load(sys.stdin)
except json.JSONDecodeError:
    sys.exit(0)  # evento ilegível: não bloqueia nada por engano
caminho = str(evento.get("tool_input", {}).get("file_path", "")).replace("\\", "/")
if any(pasta in caminho for pasta in PASTAS_PROTEGIDAS):
    print(
        f"Bloqueado: {caminho} faz parte do snapshot versionado. "
        "Ele só muda com `python -m ceap coletar`.",
        file=sys.stderr,
    )
    sys.exit(2)  # código 2: o Claude Code cancela a ação e mostra a mensagem
