-- =========================================================
-- DistriStore 360 - Esquema de base de datos (Supabase / PostgreSQL)
-- Ejecutar en Supabase: SQL Editor -> New query -> pegar y Run
-- =========================================================

DROP TABLE IF EXISTS despachos, facturas, detalle_pedido, pedidos, inventarios,
                     productos, categorias, sucursales, clientes, usuarios CASCADE;

CREATE TABLE categorias (
    id      SERIAL PRIMARY KEY,
    nombre  VARCHAR(100) NOT NULL UNIQUE,
    estado  BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE productos (
    id            SERIAL PRIMARY KEY,
    categoria_id  INT NOT NULL REFERENCES categorias(id),
    nombre        VARCHAR(150) NOT NULL,
    precio        NUMERIC(10,2) NOT NULL CHECK (precio > 0),
    estado        BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE sucursales (
    id         SERIAL PRIMARY KEY,
    nombre     VARCHAR(100) NOT NULL,
    ciudad     VARCHAR(100) NOT NULL,
    direccion  VARCHAR(200) NOT NULL,
    latitud    NUMERIC(9,6) NOT NULL CHECK (latitud BETWEEN -90 AND 90),
    longitud   NUMERIC(9,6) NOT NULL CHECK (longitud BETWEEN -180 AND 180),
    estado     BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE inventarios (
    id           SERIAL PRIMARY KEY,
    sucursal_id  INT NOT NULL REFERENCES sucursales(id),
    producto_id  INT NOT NULL REFERENCES productos(id),
    stock        INT NOT NULL DEFAULT 0 CHECK (stock >= 0),   -- nunca negativo
    CONSTRAINT uq_sucursal_producto UNIQUE (sucursal_id, producto_id)
);

CREATE TABLE clientes (
    id        SERIAL PRIMARY KEY,
    cedula    VARCHAR(10)  NOT NULL UNIQUE,
    nombres   VARCHAR(150) NOT NULL,
    correo    VARCHAR(150) NOT NULL,
    telefono  VARCHAR(15)  NOT NULL,
    estado    BOOLEAN NOT NULL DEFAULT TRUE   -- para eliminacion logica
);

CREATE TABLE pedidos (
    id                SERIAL PRIMARY KEY,
    cliente_id        INT NOT NULL REFERENCES clientes(id),
    sucursal_id       INT NOT NULL REFERENCES sucursales(id),
    fecha             TIMESTAMP NOT NULL DEFAULT NOW(),
    total             NUMERIC(10,2) NOT NULL CHECK (total >= 0),
    distancia_km      NUMERIC(10,2) NOT NULL,
    -- destino de entrega elegido en el mapa
    direccion_destino VARCHAR(200) NOT NULL,
    latitud_destino   NUMERIC(9,6) NOT NULL,
    longitud_destino  NUMERIC(9,6) NOT NULL,
    estado            VARCHAR(30) NOT NULL DEFAULT 'PENDIENTE_FACTURA'
        CHECK (estado IN ('PENDIENTE_FACTURA', 'FACTURADO'))
);

CREATE TABLE detalle_pedido (
    id           SERIAL PRIMARY KEY,
    pedido_id    INT NOT NULL REFERENCES pedidos(id),
    producto_id  INT NOT NULL REFERENCES productos(id),
    cantidad     INT NOT NULL CHECK (cantidad > 0),
    precio       NUMERIC(10,2) NOT NULL,
    subtotal     NUMERIC(10,2) NOT NULL
);

CREATE TABLE facturas (
    id         SERIAL PRIMARY KEY,
    pedido_id  INT NOT NULL UNIQUE REFERENCES pedidos(id),  -- UNIQUE: impide facturas duplicadas
    numero     VARCHAR(20) NOT NULL UNIQUE,
    subtotal   NUMERIC(10,2) NOT NULL,
    impuesto   NUMERIC(10,2) NOT NULL,
    total      NUMERIC(10,2) NOT NULL,
    xml        TEXT NOT NULL
);

CREATE TABLE despachos (
    id                SERIAL PRIMARY KEY,
    pedido_id         INT NOT NULL UNIQUE REFERENCES pedidos(id),  -- un despacho por pedido
    direccion         VARCHAR(200) NOT NULL,
    latitud_destino   NUMERIC(9,6) NOT NULL,
    longitud_destino  NUMERIC(9,6) NOT NULL,
    costo_envio       NUMERIC(10,2) NOT NULL,
    estado            VARCHAR(30) NOT NULL DEFAULT 'EN_PREPARACION'
);

CREATE TABLE usuarios (
    id             SERIAL PRIMARY KEY,
    nombre         VARCHAR(100) NOT NULL,
    correo         VARCHAR(150) NOT NULL UNIQUE,
    password_hash  VARCHAR(255) NOT NULL,
    rol            VARCHAR(20)  NOT NULL CHECK (rol IN ('admin', 'cliente')),
    estado         BOOLEAN NOT NULL DEFAULT TRUE
);
