# Productor Kafka: publica los pedidos confirmados en el tópico "pedidos_confirmados"
import json
import os

from kafka import KafkaProducer

TOPICO = "pedidos_confirmados"
productor = None


def publicar_pedido(evento):
    """Envía el evento a Kafka. Si Kafka no responde, solo se muestra el error
    (el pedido ya quedó guardado en Supabase)."""
    global productor
    try:
        if productor is None:
            productor = KafkaProducer(
                bootstrap_servers=os.getenv("KAFKA_SERVER"),
                value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
                max_block_ms=5000,
            )
        productor.send(TOPICO, key=str(evento["pedido_id"]).encode(), value=evento)
        productor.flush(timeout=5)
        print(f"[Kafka] Evento publicado: pedido {evento['pedido_id']} ({evento['estado']})")
        return True
    except Exception as e:
        print(f"[Kafka] No se pudo publicar el pedido {evento['pedido_id']}: {e}")
        productor = None
        return False
