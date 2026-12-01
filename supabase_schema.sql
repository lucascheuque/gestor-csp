-- ============================================================
-- SCRIPT UNIFICADO DE BASE DE DATOS PARA SUPABASE (PostgreSQL)
-- PROYECTO: Gestor CSP · Con Sabor Peruano · Grupo 12
-- DESCRIPCIÓN: Modelo de control gerencial (KPIs, inventario, compras, reportes)
-- NO es POS ni reemplaza a FUDO. FUDO hace los pedidos; este sistema da indicadores.
-- ============================================================

-- ------------------------------------------------------------
-- 1. Dimensión Calendario
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dim_calendario (
    dim_id INT PRIMARY KEY,
    fecha DATE NOT NULL UNIQUE,
    dia_semana VARCHAR(15) NOT NULL,
    semana INT NOT NULL,
    mes VARCHAR(15) NOT NULL,
    trimestre INT NOT NULL,
    anio INT NOT NULL,
    es_fin_de_semana BOOLEAN NOT NULL DEFAULT FALSE
);

-- ------------------------------------------------------------
-- 2. Unidades de medida (catálogo maestro)
-- Evita que cada usuario escriba unidad diferente (kg, kilos, Kg, etc.)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS unidades_medida (
    cod_unidad VARCHAR(10) PRIMARY KEY,
    nombre VARCHAR(30) NOT NULL,
    tipo VARCHAR(15) NOT NULL CHECK (tipo IN ('masa', 'volumen', 'unidad')),
    factor_a_base NUMERIC(10, 4) NOT NULL DEFAULT 1.0000
);

-- Datos iniciales de unidades
INSERT INTO unidades_medida (cod_unidad, nombre, tipo, factor_a_base) VALUES
('KG', 'Kilogramo', 'masa', 1.0000),
('G', 'Gramo', 'masa', 0.0010),
('L', 'Litro', 'volumen', 1.0000),
('ML', 'Mililitro', 'volumen', 0.0010),
('UN', 'Unidad', 'unidad', 1.0000)
ON CONFLICT (cod_unidad) DO NOTHING;

-- ------------------------------------------------------------
-- 3. Proveedores
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS proveedores (
    rut_proveedor VARCHAR(20) PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL,
    telefono VARCHAR(20),
    direccion VARCHAR(150),
    email VARCHAR(100),
    disponible BOOLEAN NOT NULL DEFAULT TRUE
);

-- ------------------------------------------------------------
-- 4. Usuarios del sistema
-- Roles: Gerente, Administrador, Funcionario
-- Autenticación: RUT + contraseña
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS usuarios (
    rut VARCHAR(20) PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL,
    correo VARCHAR(150) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    rol VARCHAR(20) NOT NULL CHECK (rol IN ('Gerente', 'Administrador', 'Funcionario')),
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    tema VARCHAR(10) NOT NULL DEFAULT 'claro' CHECK (tema IN ('claro', 'oscuro')),
    orden_paginas JSONB DEFAULT '["Dashboard", "Ventas", "Compras & Gastos", "Inventario", "Reportes"]'::jsonb,
    fecha_creacion TIMESTAMP NOT NULL DEFAULT NOW()
);

-- ------------------------------------------------------------
-- 5. Roles y permisos por módulo
-- Permite granular qué ve/edita/elimina cada rol en cada módulo.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS roles_permisos (
    rol VARCHAR(20) NOT NULL CHECK (rol IN ('Gerente', 'Administrador', 'Funcionario')),
    modulo VARCHAR(50) NOT NULL,
    puede_ver BOOLEAN NOT NULL DEFAULT TRUE,
    puede_editar BOOLEAN NOT NULL DEFAULT FALSE,
    puede_eliminar BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (rol, modulo)
);

-- Permisos por defecto
INSERT INTO roles_permisos (rol, modulo, puede_ver, puede_editar, puede_eliminar) VALUES
('Gerente', 'Dashboard', TRUE, TRUE, FALSE),
('Gerente', 'Ventas', TRUE, TRUE, TRUE),
('Gerente', 'Compras & Gastos', TRUE, TRUE, TRUE),
('Gerente', 'Detalle de Boleta', TRUE, TRUE, TRUE),
('Gerente', 'Inventario', TRUE, TRUE, TRUE),
('Gerente', 'Reportes', TRUE, TRUE, FALSE),
('Gerente', 'Usuarios', TRUE, TRUE, TRUE),
('Gerente', 'Configuración', TRUE, TRUE, FALSE),
('Administrador', 'Dashboard', TRUE, TRUE, FALSE),
('Administrador', 'Ventas', TRUE, TRUE, TRUE),
('Administrador', 'Compras & Gastos', TRUE, TRUE, TRUE),
('Administrador', 'Detalle de Boleta', TRUE, TRUE, TRUE),
('Administrador', 'Inventario', TRUE, TRUE, TRUE),
('Administrador', 'Reportes', TRUE, TRUE, FALSE),
('Administrador', 'Usuarios', TRUE, TRUE, TRUE),
('Administrador', 'Configuración', TRUE, TRUE, FALSE),
('Funcionario', 'Dashboard', FALSE, FALSE, FALSE),
('Funcionario', 'Ventas', TRUE, TRUE, FALSE),
('Funcionario', 'Compras & Gastos', TRUE, TRUE, FALSE),
('Funcionario', 'Detalle de Boleta', TRUE, TRUE, FALSE),
('Funcionario', 'Inventario', TRUE, TRUE, FALSE),
('Funcionario', 'Reportes', FALSE, FALSE, FALSE),
('Funcionario', 'Usuarios', FALSE, FALSE, FALSE),
('Funcionario', 'Configuración', TRUE, FALSE, FALSE)
ON CONFLICT (rol, modulo) DO NOTHING;

-- ------------------------------------------------------------
-- 6. Ingredientes y bodega
-- preparable = TRUE si el ingrediente es un plato preparado (ej. jugo, lomo saltado)
--                    y requiere receta para descontar stock al vender.
-- preparable = FALSE si es producto directo (ej. Coca-Cola botella), se descuenta directo.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ingredientes (
    cod_ingrediente VARCHAR(20) PRIMARY KEY,
    nombre_ingrediente VARCHAR(100) NOT NULL,
    stock_actual NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    cod_unidad VARCHAR(10) NOT NULL REFERENCES unidades_medida(cod_unidad),
    stock_minimo NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    disponible BOOLEAN NOT NULL DEFAULT TRUE,
    preparable BOOLEAN NOT NULL DEFAULT FALSE
);

-- ------------------------------------------------------------
-- 7. Recetas (cabecera)
-- Una receta = un plato preparable (ej. Jugo de naranja, Lomo Saltado)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS recetas (
    cod_receta VARCHAR(20) PRIMARY KEY,
    nombre_receta VARCHAR(100) NOT NULL,
    rendimiento_porciones INT NOT NULL DEFAULT 1,
    cod_unidad_rendimiento VARCHAR(10) NOT NULL REFERENCES unidades_medida(cod_unidad)
);

-- ------------------------------------------------------------
-- 8. Detalle de recetas
-- Qué ingredientes y cuánto de cada uno lleva una receta por porción.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS detalle_receta (
    id_detalle BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cod_receta VARCHAR(20) NOT NULL REFERENCES recetas(cod_receta) ON DELETE CASCADE,
    cod_ingrediente VARCHAR(20) NOT NULL REFERENCES ingredientes(cod_ingrediente),
    cantidad NUMERIC(10, 2) NOT NULL,
    cod_unidad VARCHAR(10) NOT NULL REFERENCES unidades_medida(cod_unidad)
);

CREATE INDEX IF NOT EXISTS idx_detalle_receta_cod_receta ON detalle_receta(cod_receta);

-- ------------------------------------------------------------
-- 9. Boletas (cabecera de compras)
-- Una boleta = una compra a un proveedor con varios detalles.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS boletas (
    num_boleta VARCHAR(50) PRIMARY KEY,
    rut_proveedor VARCHAR(20) NOT NULL REFERENCES proveedores(rut_proveedor),
    dim_id INT NOT NULL REFERENCES dim_calendario(dim_id),
    fecha_emision DATE NOT NULL,
    fecha_pago DATE,
    estado_pago VARCHAR(20) NOT NULL CHECK (estado_pago IN ('PAGADO', 'NO_PAGADO', 'PENDIENTE')),
    estado_recepcion VARCHAR(25) NOT NULL CHECK (estado_recepcion IN ('RECIBIDO', 'PARCIALMENTE_RECIBIDO', 'NO_RECIBIDO')),
    total NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    medio_pago VARCHAR(30),
    observacion_general TEXT
);

CREATE INDEX IF NOT EXISTS idx_boletas_fecha ON boletas(fecha_emision);
CREATE INDEX IF NOT EXISTS idx_boletas_proveedor ON boletas(rut_proveedor);

-- ------------------------------------------------------------
-- 10. Detalle de boletas
-- Cada línea de una boleta: qué ingrediente, cuánto se pidió, cuánto llegó, precio.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS detalle_boleta (
    id_detalle BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    num_boleta VARCHAR(50) NOT NULL REFERENCES boletas(num_boleta) ON DELETE CASCADE,
    cod_ingrediente VARCHAR(20) NOT NULL REFERENCES ingredientes(cod_ingrediente),
    cantidad_pedida NUMERIC(10, 2) NOT NULL,
    cantidad_recibida NUMERIC(10, 2) NOT NULL,
    precio_unitario NUMERIC(12, 2) NOT NULL,
    subtotal NUMERIC(12, 2) NOT NULL,
    observacion_detalle TEXT
);

CREATE INDEX IF NOT EXISTS idx_detalle_boleta_num ON detalle_boleta(num_boleta);

-- ------------------------------------------------------------
-- 11. Ventas (cabecera)
-- cod_venta se auto-genera desde la app (VEN-001, VEN-002, ...)
-- tipo_venta: PLATO (tiene receta) o PRODUCTO (no tiene receta, descuenta directo)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ventas (
    cod_venta VARCHAR(20) PRIMARY KEY,
    dim_id INT NOT NULL REFERENCES dim_calendario(dim_id),
    rut_usuario VARCHAR(20) NOT NULL REFERENCES usuarios(rut),
    fecha DATE NOT NULL,
    tipo_venta VARCHAR(10) NOT NULL CHECK (tipo_venta IN ('PLATO', 'PRODUCTO')),
    medio_pago VARCHAR(30),
    origen VARCHAR(30),
    total NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    estado VARCHAR(20) NOT NULL DEFAULT 'COMPLETADA' CHECK (estado IN ('COMPLETADA', 'ANULADA'))
);

CREATE INDEX IF NOT EXISTS idx_ventas_fecha ON ventas(fecha);
CREATE INDEX IF NOT EXISTS idx_ventas_usuario ON ventas(rut_usuario);

-- ------------------------------------------------------------
-- 12. Detalle de ventas
-- Cada línea de una venta: puede ser un plato (cod_receta) o producto directo (cod_ingrediente).
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS detalle_venta (
    id_detalle BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cod_venta VARCHAR(20) NOT NULL REFERENCES ventas(cod_venta) ON DELETE CASCADE,
    tipo_item VARCHAR(10) NOT NULL CHECK (tipo_item IN ('PLATO', 'PRODUCTO')),
    cod_receta VARCHAR(20) REFERENCES recetas(cod_receta),
    cod_ingrediente VARCHAR(20) REFERENCES ingredientes(cod_ingrediente),
    cantidad INT NOT NULL,
    monto_linea NUMERIC(12, 2) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_detalle_venta_cod_venta ON detalle_venta(cod_venta);

-- ------------------------------------------------------------
-- 13. Row Level Security (RLS) básico para Supabase
-- Activar RLS en tablas sensibles. Las políticas se ajustan según rol en la app.
-- ------------------------------------------------------------
ALTER TABLE usuarios ENABLE ROW LEVEL SECURITY;
ALTER TABLE ingredientes ENABLE ROW LEVEL SECURITY;
ALTER TABLE recetas ENABLE ROW LEVEL SECURITY;
ALTER TABLE detalle_receta ENABLE ROW LEVEL SECURITY;
ALTER TABLE boletas ENABLE ROW LEVEL SECURITY;
ALTER TABLE detalle_boleta ENABLE ROW LEVEL SECURITY;
ALTER TABLE ventas ENABLE ROW LEVEL SECURITY;
ALTER TABLE detalle_venta ENABLE ROW LEVEL SECURITY;

-- Nota: Las políticas RLS específicas se crean en el SQL Editor de Supabase
-- o se dejan abiertas para desarrollo. En producción, restringir por rol.

-- ============================================================
-- FIN DEL SCRIPT
-- ============================================================


-- ============================================================
-- COMPLEMENTO PARA SUPABASE: dim_calendario + políticas base
-- Ejecutar DESPUÉS de supabase_schema.sql
-- ============================================================

-- 1. Poblar dim_calendario (2024-01-01 a 2027-12-31)
INSERT INTO dim_calendario (
    dim_id,
    fecha,
    dia_semana,
    semana,
    mes,
    trimestre,
    anio,
    es_fin_de_semana
)
SELECT
    TO_CHAR(d::date, 'YYYYMMDD')::INT AS dim_id,
    d::date AS fecha,
    CASE EXTRACT(ISODOW FROM d)
        WHEN 1 THEN 'Lunes'
        WHEN 2 THEN 'Martes'
        WHEN 3 THEN 'Miércoles'
        WHEN 4 THEN 'Jueves'
        WHEN 5 THEN 'Viernes'
        WHEN 6 THEN 'Sábado'
        WHEN 7 THEN 'Domingo'
    END AS dia_semana,
    EXTRACT(WEEK FROM d)::INT AS semana,
    CASE EXTRACT(MONTH FROM d)
        WHEN 1 THEN 'Enero'
        WHEN 2 THEN 'Febrero'
        WHEN 3 THEN 'Marzo'
        WHEN 4 THEN 'Abril'
        WHEN 5 THEN 'Mayo'
        WHEN 6 THEN 'Junio'
        WHEN 7 THEN 'Julio'
        WHEN 8 THEN 'Agosto'
        WHEN 9 THEN 'Septiembre'
        WHEN 10 THEN 'Octubre'
        WHEN 11 THEN 'Noviembre'
        WHEN 12 THEN 'Diciembre'
    END AS mes,
    EXTRACT(QUARTER FROM d)::INT AS trimestre,
    EXTRACT(YEAR FROM d)::INT AS anio,
    (EXTRACT(ISODOW FROM d) IN (6, 7)) AS es_fin_de_semana
FROM GENERATE_SERIES('2024-01-01'::date, '2027-12-31'::date, '1 day'::interval) AS d
ON CONFLICT (dim_id) DO NOTHING;

-- 2. Políticas RLS iniciales (ajustar según roles/autenticación en producción)
DROP POLICY IF EXISTS "allow_all_usuarios" ON usuarios;
CREATE POLICY "allow_all_usuarios" ON usuarios FOR ALL USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "allow_all_ingredientes" ON ingredientes;
CREATE POLICY "allow_all_ingredientes" ON ingredientes FOR ALL USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "allow_all_recetas" ON recetas;
CREATE POLICY "allow_all_recetas" ON recetas FOR ALL USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "allow_all_detalle_receta" ON detalle_receta;
CREATE POLICY "allow_all_detalle_receta" ON detalle_receta FOR ALL USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "allow_all_boletas" ON boletas;
CREATE POLICY "allow_all_boletas" ON boletas FOR ALL USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "allow_all_detalle_boleta" ON detalle_boleta;
CREATE POLICY "allow_all_detalle_boleta" ON detalle_boleta FOR ALL USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "allow_all_ventas" ON ventas;
CREATE POLICY "allow_all_ventas" ON ventas FOR ALL USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "allow_all_detalle_venta" ON detalle_venta;
CREATE POLICY "allow_all_detalle_venta" ON detalle_venta FOR ALL USING (true) WITH CHECK (true);