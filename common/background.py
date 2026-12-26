"""Publicación de tareas en segundo plano."""

import logging
from typing import Any

logger = logging.getLogger(__name__)


def enqueue(task: Any, *args: Any, countdown: int | None = None) -> bool:
    """Publica una tarea sin que un fallo de Redis llegue a quien la pidió.

    Se llama con lo importante ya guardado: si Redis no responde, no se puede
    contestar que falló algo que sí se guardó. El registro queda pendiente en la
    base y el barrido periódico lo retoma. Devuelve si se pudo publicar.
    """
    try:
        task.apply_async(args=args, countdown=countdown)
    except Exception as error:
        # Solo la clase: el mensaje podría traer la dirección o la clave de Redis.
        logger.error("No se pudo publicar la tarea %s: %s", task.name, type(error).__name__)
        return False
    return True
