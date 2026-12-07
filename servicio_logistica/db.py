# Conexión a Supabase (PostgreSQL). La cadena de conexión viene del archivo .env
import os
import queue
import time

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv()

# Para que los NUMERIC de PostgreSQL lleguen como float y se puedan pasar a JSON
DEC2FLOAT = psycopg2.extensions.new_type(
    psycopg2.extensions.DECIMAL.values, "DEC2FLOAT",
    lambda valor, cur: float(valor) if valor is not None else None)
psycopg2.extensions.register_type(DEC2FLOAT)


# ---------- Reutilizar conexiones ----------
# Abrir una conexión nueva a Supabase tarda ~1.5 s. Un pedido hace muchas consultas,
# así que en vez de cerrar la conexión la guardamos para la siguiente consulta.
_libres = queue.LifoQueue()
MAX_LIBRES = 2   # pocas, para no pasar el límite de conexiones de Supabase


class ConexionReutilizable(psycopg2.extensions.connection):
    def close(self):
        if self.closed:
            return
        try:
            self.rollback()                 # deja la conexión limpia
            if _libres.qsize() < MAX_LIBRES:
                self.ultimo_uso = time.time()
                _libres.put_nowait(self)    # se guarda en vez de cerrarse
                return
        except Exception:
            pass
        super().close()


def conectar():
    # 1. Intentar con una conexión guardada (si sigue viva)
    while True:
        try:
            conn = _libres.get_nowait()
        except queue.Empty:
            break
        try:
            if time.time() - conn.ultimo_uso > 30:   # si estuvo mucho tiempo quieta, se prueba
                conn.cursor().execute("SELECT 1")
            return conn
        except Exception:
            psycopg2.extensions.connection.close(conn)   # estaba caída, se descarta
    # 2. Si no hay, abrir una nueva
    return psycopg2.connect(os.getenv("DATABASE_URL"), connect_timeout=5,
                            cursor_factory=psycopg2.extras.RealDictCursor,
                            connection_factory=ConexionReutilizable)


def consultar(sql, parametros=None, uno=False):
    """Ejecuta un SELECT y devuelve una lista (o un solo registro si uno=True)."""
    conn = conectar()
    try:
        cur = conn.cursor()
        cur.execute(sql, parametros)
        return cur.fetchone() if uno else cur.fetchall()
    finally:
        conn.close()


def ejecutar(sql, parametros=None):
    """Ejecuta INSERT/UPDATE/DELETE con RETURNING y confirma (commit)."""
    conn = conectar()
    try:
        cur = conn.cursor()
        cur.execute(sql, parametros)
        fila = cur.fetchone() if cur.description else None
        conn.commit()
        return fila
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
