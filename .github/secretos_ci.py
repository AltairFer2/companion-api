"""Genera secretos desechables para el trabajo de CI.

Imprime líneas `NOMBRE=valor` para agregarlas a `$GITHUB_ENV`. Los valores se
crean en cada corrida y desaparecen con ella: no son los de ningún entorno.
"""

import base64
import secrets
import sys

MASTER_KEY_BYTES = 32
SECRET_BYTES = 48


def _key() -> str:
    return base64.b64encode(secrets.token_bytes(MASTER_KEY_BYTES)).decode()


def main() -> None:
    master_key = _key()
    lines = [
        f"COMPANION_SECRETO_DJANGO={secrets.token_urlsafe(SECRET_BYTES)}",
        f"COMPANION_SECRETO_TOKENS={secrets.token_urlsafe(SECRET_BYTES)}",
        f"COMPANION_LLAVE_MAESTRA={master_key}",
        f"COMPANION_LLAVE_SINCRONIZACION={_key()}",
    ]
    sys.stdout.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
