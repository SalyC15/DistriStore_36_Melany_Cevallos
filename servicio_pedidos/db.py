import os
import queue
import time

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv()

DEC2FLOAT = psycopg2.extensions.new_type(
    psycopg2.extensions.DECIMAL.values, "DEC2FLOAT",
    lambda valor, cur: float(valor) if valor is not None else None)
psycopg2.extensions.register_type(DEC2FLOAT)


_libres = queue.LifoQueue()
MAX_LIBRES = 2  


class ConexionReutilizable(psycopg2.extensions.connection):
    def close(self):
        if self.closed:
            return
        try:
            self.rollback()                
            if _libres.qsize() < MAX_LIBRES:
                self.ultimo_uso = time.time()
                _libres.put_nowait(self)    
                return
        except Exception:
            pass
        super().close()


def conectar():
    while True:
        try:
            conn = _libres.get_nowait()
        except queue.Empty:
            break
        try:
            if time.time() - conn.ultimo_uso > 30:   
                conn.cursor().execute("SELECT 1")
            return conn
        except Exception:
            psycopg2.extensions.connection.close(conn)   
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
