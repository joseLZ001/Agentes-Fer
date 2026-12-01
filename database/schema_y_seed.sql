-- ============================================================================
-- Base de Datos: Agentes-Fer (Supabase / PostgreSQL)
-- Esquema, Trigger, Vista de solo lectura y 40 registros iniciales
-- ============================================================================

CREATE TABLE IF NOT EXISTS sucursales (
    id_sucursal INTEGER PRIMARY KEY,
    nombre VARCHAR(80) NOT NULL,
    ciudad VARCHAR(50) NOT NULL,
    region VARCHAR(50) NOT NULL,
    direccion VARCHAR(150) NOT NULL,
    telefono_contacto VARCHAR(20) NOT NULL
);

CREATE TABLE IF NOT EXISTS inventario_maquinaria (
    id_inventario INTEGER PRIMARY KEY,
    modelo_cat VARCHAR(60) NOT NULL,
    tipo_equipo VARCHAR(80) NOT NULL,
    sector VARCHAR(20) NOT NULL,
    id_sucursal INTEGER NOT NULL REFERENCES sucursales(id_sucursal),
    unidades_disponibles INTEGER NOT NULL DEFAULT 0,
    modalidad_comercial VARCHAR(20) NOT NULL,
    precio_referencial_usd NUMERIC(12, 2) NOT NULL,
    tiempo_entrega_dias INTEGER NOT NULL,
    estado_stock VARCHAR(20) NOT NULL,
    ultima_actualizacion TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE OR REPLACE FUNCTION public.fn_actualizar_fecha()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
BEGIN
    NEW.ultima_actualizacion := now();
    RETURN NEW;
END;
$function$;

DROP TRIGGER IF EXISTS trg_inventario_fecha ON inventario_maquinaria;
CREATE TRIGGER trg_inventario_fecha
    BEFORE UPDATE ON inventario_maquinaria
    FOR EACH ROW
    EXECUTE FUNCTION public.fn_actualizar_fecha();

CREATE OR REPLACE VIEW vw_stock_disponible AS
SELECT
    i.id_inventario,
    i.modelo_cat,
    i.tipo_equipo,
    i.sector,
    s.nombre AS sucursal,
    s.ciudad,
    s.region,
    s.telefono_contacto,
    i.unidades_disponibles,
    (i.unidades_disponibles > 0) AS hay_stock,
    i.estado_stock,
    i.modalidad_comercial,
    i.precio_referencial_usd,
    i.tiempo_entrega_dias,
    i.ultima_actualizacion
FROM inventario_maquinaria i
JOIN sucursales s ON s.id_sucursal = i.id_sucursal;

-- Datos iniciales de sucursales (5 sedes)
INSERT INTO sucursales (id_sucursal, nombre, ciudad, region, direccion, telefono_contacto) VALUES
(1, 'Ferreyros - Sede Industrial', 'Lima', 'Lima', 'Av. Cristóbal de Peralta Norte 820, Santiago de Surco', '(01) 626-4000'),
(2, 'Ferreyros - Arequipa', 'Arequipa', 'Arequipa', 'Variante de Uchumayo Km 4.5, Cerro Colorado', '(054) 380-100'),
(3, 'Ferreyros - Trujillo', 'Trujillo', 'La Libertad', 'Av. Industrial 1450, Zona Industrial', '(044) 485-500'),
(4, 'Ferreyros - Cajamarca', 'Cajamarca', 'Cajamarca', 'Carretera a Baños del Inca Km 3, Cajamarca', '(076) 599-200'),
(5, 'Ferreyros - Cusco', 'Cusco', 'Cusco', 'Av. de la Cultura 2100, Wanchaq', '(084) 255-300')
ON CONFLICT (id_sucursal) DO NOTHING;

-- Datos iniciales de inventario (40 registros)
INSERT INTO inventario_maquinaria (
    id_inventario, modelo_cat, tipo_equipo, sector, id_sucursal,
    unidades_disponibles, modalidad_comercial, precio_referencial_usd,
    tiempo_entrega_dias, estado_stock
) VALUES
(1, 'Caterpillar 320', 'Excavadora hidráulica sobre orugas', 'Construcción', 1, 1, 'Venta / Alquiler', 238500.00, 7, 'Disponible'),
(2, 'Caterpillar 336', 'Excavadora hidráulica sobre orugas', 'Construcción', 1, 2, 'Venta', 335000.00, 10, 'Disponible'),
(3, 'Caterpillar 420F2', 'Retroexcavadora cargadora', 'Construcción', 1, 6, 'Venta / Alquiler', 118000.00, 5, 'Disponible'),
(4, 'Caterpillar 305.5E2', 'Miniexcavadora', 'Construcción', 1, 5, 'Alquiler', 62000.00, 3, 'Disponible'),
(5, 'Caterpillar 966M', 'Cargador de ruedas', 'Construcción', 1, 3, 'Venta', 385000.00, 12, 'Disponible'),
(6, 'Caterpillar 14M', 'Motoniveladora', 'Construcción', 1, 2, 'Venta / Alquiler', 520000.00, 15, 'Disponible'),
(7, 'Caterpillar CS56B', 'Compactador de suelos vibratorio', 'Construcción', 1, 3, 'Venta', 190000.00, 10, 'Disponible'),
(8, 'Caterpillar PM620', 'Fresadora en frío (recuperadora)', 'Construcción', 1, 1, 'Alquiler', 780000.00, 20, 'Disponible'),
(9, 'Caterpillar AP555F', 'Pavimentadora de asfalto sobre orugas', 'Construcción', 1, 2, 'Venta', 410000.00, 18, 'Disponible'),
(10, 'Caterpillar C175-16', 'Motor industrial / grupo electrógeno', 'Energía', 1, 2, 'Venta', 520000.00, 25, 'Disponible'),
(11, 'Caterpillar C32 Marino', 'Motor marino', 'Marino', 1, 3, 'Venta', 340000.00, 30, 'Disponible'),
(12, 'Caterpillar 777G', 'Camión minero rígido', 'Minería', 1, 1, 'Venta', 1600000.00, 45, 'Disponible'),
(13, 'Caterpillar 797F', 'Camión minero de acarreo', 'Minería', 2, 0, 'Venta', 5200000.00, 120, 'En tránsito'),
(14, 'Caterpillar 793F', 'Camión minero de acarreo', 'Minería', 2, 1, 'Venta', 2900000.00, 60, 'Disponible'),
(15, 'Caterpillar 994K', 'Cargador de ruedas minero', 'Minería', 2, 1, 'Venta', 3200000.00, 75, 'Disponible'),
(16, 'Caterpillar 988K', 'Cargador de ruedas', 'Minería', 2, 2, 'Venta / Alquiler', 1050000.00, 30, 'Disponible'),
(17, 'Caterpillar D10T2', 'Tractor de orugas', 'Minería', 2, 2, 'Venta', 1300000.00, 40, 'Disponible'),
(18, 'Caterpillar 6020B', 'Pala hidráulica minera', 'Minería', 2, 0, 'Venta', 2600000.00, 150, 'Agotado'),
(19, 'Caterpillar 320', 'Excavadora hidráulica sobre orugas', 'Construcción', 2, 3, 'Venta / Alquiler', 248000.00, 8, 'Disponible'),
(20, 'Caterpillar MD6250', 'Perforadora rotativa', 'Minería', 2, 1, 'Venta', 3900000.00, 90, 'Disponible'),
(21, 'Caterpillar 320', 'Excavadora hidráulica sobre orugas', 'Construcción', 3, 2, 'Alquiler', 242000.00, 6, 'Disponible'),
(22, 'Caterpillar 420F2', 'Retroexcavadora cargadora', 'Construcción', 3, 4, 'Venta', 120000.00, 6, 'Disponible'),
(23, 'Caterpillar D6', 'Tractor de orugas', 'Agrícola', 3, 2, 'Venta / Alquiler', 420000.00, 14, 'Disponible'),
(24, 'Caterpillar TH407D', 'Manipulador telescópico', 'Agrícola', 3, 3, 'Venta', 160000.00, 8, 'Disponible'),
(25, 'Caterpillar 262D3', 'Minicargador', 'Agrícola', 3, 5, 'Venta / Alquiler', 65000.00, 4, 'Disponible'),
(26, 'Caterpillar C4.4 Riego', 'Motor para riego', 'Agrícola', 3, 6, 'Venta', 48000.00, 7, 'Disponible'),
(27, 'Caterpillar D8T', 'Tractor de orugas', 'Construcción', 3, 1, 'Alquiler', 750000.00, 20, 'Disponible'),
(28, 'Caterpillar 785D', 'Camión minero de acarreo', 'Minería', 4, 1, 'Venta', 2200000.00, 70, 'Disponible'),
(29, 'Caterpillar 6015B', 'Pala hidráulica minera', 'Minería', 4, 1, 'Venta', 1900000.00, 100, 'Disponible'),
(30, 'Caterpillar 390F', 'Excavadora hidráulica sobre orugas', 'Minería', 4, 2, 'Venta / Alquiler', 850000.00, 35, 'Disponible'),
(31, 'Caterpillar D11T', 'Tractor de orugas', 'Minería', 4, 1, 'Venta', 1700000.00, 60, 'Disponible'),
(32, 'Caterpillar AD45', 'Camión minero subterráneo', 'Minería', 4, 1, 'Venta', 1900000.00, 80, 'Disponible'),
(33, 'Caterpillar R1700', 'Cargador subterráneo LHD', 'Minería', 4, 2, 'Venta / Alquiler', 1400000.00, 55, 'Disponible'),
(34, 'Caterpillar 24M', 'Motoniveladora', 'Minería', 4, 1, 'Alquiler', 1500000.00, 50, 'Disponible'),
(35, 'Caterpillar 320', 'Excavadora hidráulica sobre orugas', 'Construcción', 5, 1, 'Venta', 250000.00, 12, 'Disponible'),
(36, 'Caterpillar 336', 'Excavadora hidráulica sobre orugas', 'Construcción', 5, 0, 'Venta', 340000.00, 25, 'En tránsito'),
(37, 'Caterpillar 6040', 'Pala hidráulica minera', 'Minería', 5, 0, 'Venta', 7500000.00, 180, 'Agotado'),
(38, 'Caterpillar 966M', 'Cargador de ruedas', 'Construcción', 5, 2, 'Alquiler', 385000.00, 9, 'Disponible'),
(39, 'Caterpillar 14M', 'Motoniveladora', 'Construcción', 5, 1, 'Alquiler', 520000.00, 15, 'Disponible'),
(40, 'Caterpillar 305.5E2', 'Miniexcavadora', 'Construcción', 5, 2, 'Alquiler', 62000.00, 5, 'Disponible')
ON CONFLICT (id_inventario) DO NOTHING;
