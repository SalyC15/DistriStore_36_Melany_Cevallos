-- =========================================================
-- DistriStore 360 - Datos de prueba
-- Ejecutar DESPUES de 01_esquema.sql
-- =========================================================

-- Usuarios (contraseñas: admin123 y cliente123, guardadas como hash)
INSERT INTO usuarios (nombre, correo, password_hash, rol) VALUES
('Administrador', 'admin@distristore.com',   'pbkdf2:sha256:1000000$mZEgxVecHphoBVsq$2afe91c97dc00c8791d132dd7a13b76ee79d8119a1bc8e79095adb5bfd42bd9c', 'admin'),
('Cliente Demo',  'cliente@distristore.com', 'pbkdf2:sha256:1000000$jQoTVXL20SvmZX90$d323278c005b8fd12d654a6df79f85bb07073be5a8a06e044cb434cb0c44acb7', 'cliente');

-- 4 sucursales con coordenadas reales (Ecuador)
INSERT INTO sucursales (nombre, ciudad, direccion, latitud, longitud) VALUES
('Sucursal Ambato',    'Ambato',    'Av. Cevallos y Montalvo',     -1.241700, -78.619700),
('Sucursal Quito',     'Quito',     'Av. Amazonas y Naciones Unidas', -0.180653, -78.467834),
('Sucursal Riobamba',  'Riobamba',  'Av. Daniel León Borja',       -1.664400, -78.654600),
('Sucursal Latacunga', 'Latacunga', 'Calle Quito y Padre Salcedo', -0.933300, -78.616700);

-- 3 categorías
INSERT INTO categorias (nombre) VALUES ('Computación'), ('Accesorios'), ('Celulares');

-- 12 productos
INSERT INTO productos (categoria_id, nombre, precio) VALUES
(1, 'Laptop Lenovo',        850.00),
(1, 'Laptop HP',            780.00),
(1, 'Monitor Samsung 24',   190.00),
(1, 'Impresora Epson',      230.00),
(2, 'Mouse Logitech',        25.00),
(2, 'Teclado Redragon',      65.00),
(2, 'Audífonos Sony',        80.00),
(2, 'Memoria USB 64GB',      12.00),
(3, 'Samsung Galaxy A15',   220.00),
(3, 'Xiaomi Redmi 13',      190.00),
(3, 'iPhone 13',            750.00),
(3, 'Motorola G54',         210.00);

-- Inventarios diferenciados por sucursal (sucursal_id, producto_id, stock)
INSERT INTO inventarios (sucursal_id, producto_id, stock) VALUES
(1,1,10),(1,2,5),(1,3,8),(1,4,3),(1,5,30),(1,6,20),(1,7,12),(1,8,50),(1,9,7),(1,10,6),(1,11,2),(1,12,1),
(2,1,15),(2,2,10),(2,3,12),(2,4,6),(2,5,40),(2,6,25),(2,7,15),(2,8,60),(2,9,9),(2,10,8),(2,11,4),(2,12,0),
(3,1,4),(3,2,3),(3,3,5),(3,4,2),(3,5,20),(3,6,10),(3,7,6),(3,8,30),(3,9,5),(3,10,4),(3,11,0),(3,12,0),
(4,1,6),(4,2,0),(4,3,4),(4,4,1),(4,5,15),(4,6,8),(4,7,5),(4,8,25),(4,9,3),(4,10,2),(4,11,1),(4,12,0);
-- Nota: el producto 12 (Motorola G54) solo tiene 1 unidad y solo en Ambato.
-- Se usa para la prueba de concurrencia (dos pedidos a la vez, solo uno debe pasar).

-- 6 clientes (el último está enlazado por correo al usuario cliente@distristore.com)
INSERT INTO clientes (cedula, nombres, correo, telefono) VALUES
('1804567890', 'Ana López',      'ana@email.com',    '0991111111'),
('1805678901', 'Carlos Pérez',   'carlos@email.com', '0992222222'),
('1806789012', 'María Sánchez',  'maria@email.com',  '0993333333'),
('1807890123', 'Luis Torres',    'luis@email.com',   '0994444444'),
('1808901234', 'Sofía Andrade',  'sofia@email.com',  '0995555555'),
('1809012345', 'Cliente Demo',   'cliente@distristore.com', '0996666666');

-- 3 pedidos de prueba (pendientes de facturar)
INSERT INTO pedidos (cliente_id, sucursal_id, total, distancia_km, direccion_destino, latitud_destino, longitud_destino) VALUES
(1, 1, 875.00, 1.20, 'Ficoa, Ambato',           -1.232000, -78.632000),
(2, 2,  65.00, 2.50, 'La Carolina, Quito',      -0.183000, -78.485000),
(3, 3, 220.00, 0.90, 'Parque Sucre, Riobamba',  -1.672000, -78.648000);

INSERT INTO detalle_pedido (pedido_id, producto_id, cantidad, precio, subtotal) VALUES
(1, 1, 1, 850.00, 850.00),
(1, 5, 1,  25.00,  25.00),
(2, 6, 1,  65.00,  65.00),
(3, 9, 1, 220.00, 220.00);
