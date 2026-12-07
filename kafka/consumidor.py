# =========================================================
# Consumidor Kafka -> MongoDB Atlas
# Lee el tópico "pedidos_confirmados" y guarda/actualiza el historial.
# Usa pedido_id como clave: si el mismo pedido llega dos veces, se actualiza (no se duplica).
# =========================================================
import json
import os

from dotenv import load_dotenv
from kafka import KafkaConsumer
from pymongo import MongoClient

load_dotenv()

mongo = MongoClient(os.getenv("MONGO_URI"))
coleccion = mongo["distristore"]["historial_pedidos"]
coleccion.create_index("pedido_id", unique=True)

consumidor = KafkaConsumer(
    "pedidos_confirmados",
    bootstrap_servers=os.getenv("KAFKA_SERVER"),
    group_id="replicador_mongo",
    auto_offset_reset="earliest",
    value_deserializer=lambda v: json.loads(v.decode("utf-8")),
)

print("Consumidor escuchando el tópico 'pedidos_confirmados'...")
for mensaje in consumidor:
    evento = mensaje.value
    coleccion.update_one({"pedido_id": evento["pedido_id"]}, {"$set": evento}, upsert=True)
    print(f"[MongoDB] Pedido {evento['pedido_id']} replicado - estado: {evento['estado']}")
