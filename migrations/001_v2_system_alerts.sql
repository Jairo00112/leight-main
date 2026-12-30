CREATE TABLE IF NOT EXISTS system_alerts (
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
