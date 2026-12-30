-- =========================================================================
-- CONTROLGATE v2 - Esquema Base Empresarial (MySQL 8.0+ / Railway)
-- Incluye: Multi-tenant, Multi-sede, Ley 1581/2012, QR/PIN, Equipos, SG-SST
-- =========================================================================

CREATE DATABASE IF NOT EXISTS railway
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE railway;
-- 1. ORGANIZACIONES (Empresas clientes / Multi-tenant)
CREATE TABLE organizations (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    nit VARCHAR(30) UNIQUE,
    logo_url VARCHAR(255) DEFAULT NULL,
    primary_color VARCHAR(20) DEFAULT '#0d6efd',
    is_active TINYINT(1) DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. SEDES Y ZONAS / PUERTAS
CREATE TABLE sites (
    id INT AUTO_INCREMENT PRIMARY KEY,
    organization_id INT NOT NULL,
    name VARCHAR(120) NOT NULL,          -- Ej: "Sede Principal Calle 30", "Bodega Norte"
    address VARCHAR(200),
    max_capacity INT DEFAULT NULL,       -- Para control de aforo SG-SST
    is_active TINYINT(1) DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (organization_id) REFERENCES organizations(id)
);

CREATE TABLE doors_zones (
    id INT AUTO_INCREMENT PRIMARY KEY,
    site_id INT NOT NULL,
    name VARCHAR(100) NOT NULL,          -- Ej: "Portería Peatonal", "Acceso Bodega"
    is_restricted TINYINT(1) DEFAULT 0,
    is_active TINYINT(1) DEFAULT 1,
    FOREIGN KEY (site_id) REFERENCES sites(id)
);

-- 3. USUARIOS OPERADORES (Admin, Anfitrión, Guardia acotado por sede/puesto)
CREATE TABLE operators (
    id INT AUTO_INCREMENT PRIMARY KEY,
    organization_id INT NOT NULL,
    assigned_site_id INT DEFAULT NULL,   -- NULL = acceso a todas las sedes (Admin)
    assigned_door_id INT DEFAULT NULL,   -- Puesto específico para el Guardia (Supervigilancia)
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('ADMIN', 'SUPERVISOR', 'HOST', 'GUARD') NOT NULL,
    is_active TINYINT(1) DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (organization_id) REFERENCES organizations(id),
    FOREIGN KEY (assigned_site_id) REFERENCES sites(id),
    FOREIGN KEY (assigned_door_id) REFERENCES doors_zones(id)
);

-- 4. PERSONAS (Separación de perfiles)
CREATE TABLE people (
    id INT AUTO_INCREMENT PRIMARY KEY,
    organization_id INT NOT NULL,
    doc_type ENUM('CC', 'CE', 'TI', 'PASSPORT', 'NIT') NOT NULL DEFAULT 'CC',
    doc_number VARCHAR(30) NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    phone VARCHAR(30),
    email VARCHAR(150),
    company_name VARCHAR(150),           -- Empresa contratista o EPS/ARL
    person_type ENUM('EMPLOYEE', 'CONTRACTOR', 'FREQUENT_VISITOR', 'OCCASIONAL_VISITOR') NOT NULL,
    status ENUM('ACTIVE', 'SUSPENDED', 'BLOCKED') DEFAULT 'ACTIVE',
    valid_until DATETIME DEFAULT NULL,   -- Vigencia para contratistas/visitantes frecuentes
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_org_doc (organization_id, doc_type, doc_number),
    FOREIGN KEY (organization_id) REFERENCES organizations(id)
);

-- 5. CONSENTIMIENTOS (Ley 1581 de 2012 - Consentimiento versionado)
CREATE TABLE consents (
    id INT AUTO_INCREMENT PRIMARY KEY,
    organization_id INT NOT NULL,
    person_id INT NOT NULL,
    policy_version VARCHAR(20) NOT NULL DEFAULT 'v1.0',
    channel ENUM('WEB_PREREGISTER', 'GATE_TABLET', 'WRITTEN_FORM') NOT NULL,
    accepted TINYINT(1) NOT NULL DEFAULT 1,
    ip_address VARCHAR(45) DEFAULT NULL,
    notes VARCHAR(255) DEFAULT NULL,
    recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (organization_id) REFERENCES organizations(id),
    FOREIGN KEY (person_id) REFERENCES people(id)
);

-- 6. CREDENCIALES (Alternativa sin biometría: QR temporal, PIN, RFID)
CREATE TABLE credentials (
    id INT AUTO_INCREMENT PRIMARY KEY,
    organization_id INT NOT NULL,
    person_id INT NOT NULL,
    credential_type ENUM('QR_TEMP', 'RFID', 'PIN', 'BIOMETRIC_REF') NOT NULL,
    credential_code VARCHAR(128) NOT NULL UNIQUE, -- Token UUID para QR o código hash
    host_operator_id INT DEFAULT NULL,            -- Quién invitó/prerregistró
    valid_from DATETIME NOT NULL,
    valid_until DATETIME NOT NULL,
    max_uses INT DEFAULT 1,                       -- 1 = un solo uso
    uses_count INT DEFAULT 0,
    is_active TINYINT(1) DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (organization_id) REFERENCES organizations(id),
    FOREIGN KEY (person_id) REFERENCES people(id),
    FOREIGN KEY (host_operator_id) REFERENCES operators(id)
);

-- 7. REGLAS DE ACCESO (Horarios y zonas permitidas)
CREATE TABLE access_rules (
    id INT AUTO_INCREMENT PRIMARY KEY,
    organization_id INT NOT NULL,
    door_id INT NOT NULL,
    person_id INT DEFAULT NULL,          -- NULL si aplica a todo un tipo de persona
    person_type ENUM('EMPLOYEE', 'CONTRACTOR', 'FREQUENT_VISITOR', 'OCCASIONAL_VISITOR') DEFAULT NULL,
    allowed_days VARCHAR(30) DEFAULT '1,2,3,4,5,6', -- 1=Lun ... 7=Dom
    start_time TIME NOT NULL DEFAULT '06:00:00',
    end_time TIME NOT NULL DEFAULT '22:00:00',
    is_active TINYINT(1) DEFAULT 1,
    FOREIGN KEY (organization_id) REFERENCES organizations(id),
    FOREIGN KEY (door_id) REFERENCES doors_zones(id),
    FOREIGN KEY (person_id) REFERENCES people(id)
);

-- 8. REGISTRO DE EQUIPOS (Portátiles, herramientas, seriales)
CREATE TABLE visitor_items (
    id INT AUTO_INCREMENT PRIMARY KEY,
    organization_id INT NOT NULL,
    person_id INT NOT NULL,
    item_type VARCHAR(80) NOT NULL,      -- Ej: "Portátil", "Taladro", "Maletín"
    brand_model VARCHAR(100),
    serial_number VARCHAR(100),
    photo_url VARCHAR(255) DEFAULT NULL,
    status ENUM('INSIDE', 'EXITED') DEFAULT 'INSIDE',
    checked_in_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    checked_out_at DATETIME DEFAULT NULL,
    FOREIGN KEY (organization_id) REFERENCES organizations(id),
    FOREIGN KEY (person_id) REFERENCES people(id)
);

-- 9. AUDITORÍA INMUTABLE (Bitácora de eventos: nunca se hace UPDATE/DELETE)
CREATE TABLE access_events (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    organization_id INT NOT NULL,
    site_id INT NOT NULL,
    door_id INT NOT NULL,
    person_id INT DEFAULT NULL,          -- NULL si fue un QR/código desconocido
    credential_id INT DEFAULT NULL,
    operator_id INT NOT NULL,            -- Guardia/Admin que registró o validó
    direction ENUM('IN', 'OUT') NOT NULL,
    result ENUM('APPROVED', 'DENIED_EXPIRED', 'DENIED_SCHEDULE', 'DENIED_BLOCKED', 'DENIED_INVALID', 'MANUAL_OVERRIDE') NOT NULL,
    reason VARCHAR(255) DEFAULT NULL,
    event_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_org_time (organization_id, event_time),
    INDEX idx_person_time (person_id, event_time),
    FOREIGN KEY (organization_id) REFERENCES organizations(id),
    FOREIGN KEY (site_id) REFERENCES sites(id),
    FOREIGN KEY (door_id) REFERENCES doors_zones(id),
    FOREIGN KEY (person_id) REFERENCES people(id),
    FOREIGN KEY (credential_id) REFERENCES credentials(id),
    FOREIGN KEY (operator_id) REFERENCES operators(id)
);

-- ALERTAS OPERATIVAS: no modifican la bitácora inmutable de accesos
CREATE TABLE system_alerts (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    organization_id INT NOT NULL,
    description VARCHAR(255) NOT NULL,
    severity ENUM('HIGH', 'MEDIUM', 'LOW') NOT NULL DEFAULT 'MEDIUM',
    operator_id INT DEFAULT NULL,
    person_id INT DEFAULT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_alert_org_created (organization_id, created_at),
    FOREIGN KEY (organization_id) REFERENCES organizations(id),
    FOREIGN KEY (operator_id) REFERENCES operators(id),
    FOREIGN KEY (person_id) REFERENCES people(id)
);

-- VISTA SG-SST: Personas actualmente dentro por sede (para emergencias / evacuación)
CREATE OR REPLACE VIEW v_current_occupancy AS
SELECT
    ae.organization_id,
    ae.site_id,
    p.id AS person_id,
    p.doc_type,
    p.doc_number,
    p.full_name,
    p.person_type,
    p.company_name,
    ae.event_time AS last_entry_time
FROM access_events ae
INNER JOIN (
    SELECT person_id, MAX(id) AS last_event_id
    FROM access_events
    WHERE result IN ('APPROVED', 'MANUAL_OVERRIDE') AND person_id IS NOT NULL
    GROUP BY person_id
) latest ON ae.id = latest.last_event_id
INNER JOIN people p ON p.id = ae.person_id
WHERE ae.direction = 'IN';

-- DATOS SEMILLA PARA DEMO INMEDIATA
INSERT INTO organizations (name, nit, primary_color)
VALUES ('Empresa Demo Atlántico S.A.S.', '900123456-7', '#0d6efd');

INSERT INTO sites (organization_id, name, address, max_capacity)
VALUES (1, 'Sede Principal - Barranquilla', 'Calle 30 # 15-40', 200);

INSERT INTO doors_zones (site_id, name, is_restricted)
VALUES (1, 'Portería Principal', 0), (1, 'Acceso Bodega', 1);