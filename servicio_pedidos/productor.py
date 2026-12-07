# Productor Kafka: publica los pedidos confirmados en el tópico "pedidos_confirmados"
import json
import os
import time

from kafka import KafkaProducer

TOPICO = "pedidos_confirmados"
productor = None
ultimo_fallo = 0   # si Kafka está caído no se vuelve a intentar durante 30 s


def publicar_pedido(evento):
    """Envía el evento a Kafka. Si Kafka no responde (por ejemplo, la VM2 está apagada)
    solo se avisa en el log: el pedido ya quedó guardado en Supabase."""
    global productor, ultimo_fallo
    if time.time() - ultimo_fallo < 30:
        print(f"[Kafka] No disponible, no se publica el pedido {evento['pedido_id']}", flush=True)
        return False
    try:
        if productor is None:
            productor = KafkaProducer(
                bootstrap_servers=os.getenv("KAFKA_SERVER"),
                value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
                api_version=(3, 9),        # evita la consulta inicial de versión
                request_timeout_ms=3000,
                max_block_ms=3000,         # espera máximo 3 s si Kafka no responde
            )
        productor.send(TOPICO, key=str(evento["pedido_id"]).encode(), value=evento)
        productor.flush(timeout=3)
        print(f"[Kafka] Evento publicado: pedido {evento['pedido_id']} ({evento['estado']})", flush=True)
        return True
    except Exception as e:
        print(f"[Kafka] No se pudo publicar el pedido {evento['pedido_id']}: {e}", flush=True)
        productor = None
        ultimo_fallo = time.time()
        return False
