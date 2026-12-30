"""Queries and transactional operations for the ControlGate v2 schema."""
from datetime import timedelta
import uuid

from utils.db_utils import get_mysql_connection
from utils.time_utils import app_now


def _today():
    return app_now().date()


def get_operator_by_email(email):
    conn = get_mysql_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT o.id, o.organization_id, o.assigned_site_id,
                      o.assigned_door_id, o.full_name, o.email,
                      o.password_hash, o.role, o.is_active,
                      org.name AS organization_name, org.logo_url,
                      org.primary_color
               FROM operators o
               JOIN organizations org ON org.id = o.organization_id
               WHERE o.email = %s AND o.is_active = 1 AND org.is_active = 1""",
            (email,),
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        conn.close()


def lookup_person(organization_id, doc_number):
    conn = get_mysql_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT doc_type, doc_number, full_name, phone, email,
                      company_name, person_type, status, valid_until
               FROM people
               WHERE organization_id = %s AND doc_number = %s
               LIMIT 1""",
            (organization_id, doc_number),
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        conn.close()


def list_people(organization_id, status, search):
    conn = get_mysql_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        query = """SELECT p.id, p.full_name AS nombre, p.doc_number AS identificacion,
                          p.company_name AS empresa, p.phone AS telefono,
                          p.doc_type, p.person_type, p.created_at AS fecha_registro,
                          CASE WHEN p.status = 'ACTIVE' THEN 'activo' ELSE 'inactivo' END
                              AS estado,
                          credential.credential_code AS codigo,
                          (SELECT COUNT(*) FROM access_events ae
                           WHERE ae.person_id = p.id AND ae.organization_id = p.organization_id
                             AND ae.direction = 'IN'
                             AND ae.result IN ('APPROVED', 'MANUAL_OVERRIDE'))
                              AS total_visitas
                   FROM people p
                   LEFT JOIN credentials credential ON credential.id = (
                       SELECT MAX(c.id) FROM credentials c
                       WHERE c.person_id = p.id AND c.organization_id = p.organization_id
                         AND c.is_active = 1 AND c.valid_from <= %s
                         AND c.valid_until > %s
                   )
                   WHERE p.organization_id = %s"""
        now = app_now().replace(tzinfo=None)
        params = [now, now, organization_id]
        if status == "activo":
            query += " AND p.status = 'ACTIVE'"
        elif status == "inactivo":
            query += " AND p.status = 'SUSPENDED'"
        if search:
            query += """ AND (p.full_name LIKE %s OR p.doc_number LIKE %s
                              OR p.company_name LIKE %s)"""
            pattern = "%" + search + "%"
            params.extend((pattern, pattern, pattern))
        query += " ORDER BY p.id"
        cursor.execute(query, tuple(params))
        return cursor.fetchall()
    finally:
        cursor.close()
        conn.close()


def get_person(organization_id, person_id):
    conn = get_mysql_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT id, doc_type, doc_number AS identificacion, full_name AS nombre,
                      phone AS telefono, email, company_name AS empresa,
                      person_type, status
               FROM people WHERE id = %s AND organization_id = %s""",
            (person_id, organization_id),
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        conn.close()


def update_person(organization_id, person_id, data):
    conn = get_mysql_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id FROM people WHERE id = %s AND organization_id = %s",
            (person_id, organization_id),
        )
        if cursor.fetchone() is None:
            return False
        cursor.execute(
            """UPDATE people
               SET doc_type = %s, doc_number = %s, full_name = %s, phone = %s,
                   email = %s, company_name = %s
               WHERE id = %s AND organization_id = %s""",
            (
                data["doc_type"], data["doc_number"], data["full_name"],
                data["phone"], data["email"], data["company_name"],
                person_id, organization_id,
            ),
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def toggle_person_status(organization_id, person_id):
    conn = get_mysql_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """UPDATE people SET status = CASE
                   WHEN status = 'ACTIVE' THEN 'SUSPENDED' ELSE 'ACTIVE' END
               WHERE id = %s AND organization_id = %s
                 AND status IN ('ACTIVE', 'SUSPENDED')""",
            (person_id, organization_id),
        )
        conn.commit()
        return cursor.rowcount == 1
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def get_active_credential(organization_id, code):
    conn = get_mysql_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT c.credential_code
               FROM credentials c
               JOIN people p ON p.id = c.person_id
               WHERE c.credential_code = %s AND c.organization_id = %s
                 AND c.is_active = 1 AND c.valid_from <= %s AND c.valid_until > %s
                 AND p.status = 'ACTIVE'""",
            (
                code, organization_id, app_now().replace(tzinfo=None),
                app_now().replace(tzinfo=None),
            ),
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        conn.close()


def register_person(data, organization_id, operator_id, ip_address):
    conn = get_mysql_connection()
    cursor = None
    try:
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT id, status FROM people
               WHERE organization_id = %s AND doc_type = %s AND doc_number = %s
               FOR UPDATE""",
            (organization_id, data["doc_type"], data["doc_number"]),
        )
        existing = cursor.fetchone()
        if existing:
            person_id = existing["id"]
            cursor.execute(
                """UPDATE people
                   SET full_name = %s, phone = %s, email = %s, company_name = %s,
                       person_type = %s
                   WHERE id = %s AND organization_id = %s""",
                (
                    data["full_name"], data["phone"], data["email"],
                    data["company_name"], data["person_type"],
                    person_id, organization_id,
                ),
            )
        else:
            cursor.execute(
                """INSERT INTO people
                   (organization_id, doc_type, doc_number, full_name, phone,
                    email, company_name, person_type, status)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'ACTIVE')""",
                (
                    organization_id, data["doc_type"], data["doc_number"],
                    data["full_name"], data["phone"], data["email"],
                    data["company_name"], data["person_type"],
                ),
            )
            person_id = cursor.lastrowid

        cursor.execute(
            """INSERT INTO consents
               (organization_id, person_id, policy_version, channel, accepted,
                ip_address, notes)
               VALUES (%s, %s, 'v1.0', 'GATE_TABLET', 1, %s, %s)""",
            (
                organization_id, person_id, ip_address,
                "Consentimiento informado Ley 1581 de 2012",
            ),
        )

        item_type = data.get("item_type", "").strip()
        if item_type:
            cursor.execute(
                """INSERT INTO visitor_items
                   (organization_id, person_id, item_type, brand_model, serial_number)
                   VALUES (%s, %s, %s, %s, %s)""",
                (
                    organization_id, person_id, item_type,
                    data.get("brand_model", "").strip() or None,
                    data.get("serial_number", "").strip() or None,
                ),
            )

        credential_code = None
        if data.get("generate_credential"):
            credential_code = uuid.uuid4().hex.upper()
            now = app_now().replace(tzinfo=None)
            cursor.execute(
                """INSERT INTO credentials
                   (organization_id, person_id, credential_type, credential_code,
                    host_operator_id, valid_from, valid_until, max_uses, uses_count,
                    is_active)
                   VALUES (%s, %s, 'QR_TEMP', %s, %s, %s, %s, 1, 0, 1)""",
                (
                    organization_id, person_id, credential_code, operator_id,
                    now, now + timedelta(hours=8),
                ),
            )
        conn.commit()
        return person_id, credential_code
    except Exception:
        conn.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def _site_clause(site_id, column="site_id"):
    if site_id is None:
        return "", ()
    return " AND {} = %s".format(column), (site_id,)


def _get_dashboard_metrics(cursor, organization_id, site_id):
    site_filter, site_params = _site_clause(site_id, "site_id")
    cursor.execute(
        """SELECT COUNT(*) AS total FROM v_current_occupancy
           WHERE organization_id = %s""" + site_filter,
        (organization_id,) + site_params,
    )
    inside_count = cursor.fetchone()["total"]
    cursor.execute(
        """SELECT COUNT(*) AS total FROM access_events
           WHERE organization_id = %s AND direction = 'IN'
             AND result IN ('APPROVED', 'MANUAL_OVERRIDE')
             AND DATE(event_time) = %s""" + site_filter,
        (organization_id, _today()) + site_params,
    )
    entries_today = cursor.fetchone()["total"]
    cursor.execute(
        """SELECT COUNT(*) AS total FROM access_events
           WHERE organization_id = %s
             AND result IN ('DENIED_EXPIRED', 'DENIED_SCHEDULE',
                            'DENIED_BLOCKED', 'DENIED_INVALID')
             AND DATE(event_time) = %s""" + site_filter,
        (organization_id, _today()) + site_params,
    )
    denied_today = cursor.fetchone()["total"]
    return {
        "inside_count": inside_count,
        "entries_today": entries_today,
        "denied_today": denied_today,
    }


def get_dashboard_metrics(organization_id, site_id):
    conn = get_mysql_connection()
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        return _get_dashboard_metrics(cursor, organization_id, site_id)
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def get_dashboard_data(organization_id, site_id, assigned_door_id):
    conn = get_mysql_connection()
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        site_filter, site_params = _site_clause(site_id, "site_id")
        metrics = _get_dashboard_metrics(cursor, organization_id, site_id)
        cursor.execute(
            """SELECT occupancy.person_id, occupancy.doc_type,
                      occupancy.doc_number, occupancy.full_name,
                      occupancy.person_type, occupancy.company_name,
                      occupancy.last_entry_time, occupancy.site_id,
                      sites.name AS site_name
               FROM v_current_occupancy occupancy
               JOIN sites ON sites.id = occupancy.site_id
               WHERE occupancy.organization_id = %s""" +
            _site_clause(site_id, "occupancy.site_id")[0] +
            " ORDER BY occupancy.last_entry_time DESC",
            (organization_id,) + site_params,
        )
        people_inside = cursor.fetchall()

        door_params = [organization_id]
        door_sql = """SELECT dz.id, dz.name, s.id AS site_id, s.name AS site_name
                      FROM doors_zones dz
                      JOIN sites s ON s.id = dz.site_id
                      WHERE s.organization_id = %s AND s.is_active = 1
                        AND dz.is_active = 1"""
        if site_id is not None:
            door_sql += " AND s.id = %s"
            door_params.append(site_id)
        if assigned_door_id is not None:
            door_sql += " AND dz.id = %s"
            door_params.append(assigned_door_id)
        door_sql += " ORDER BY s.name, dz.name"
        cursor.execute(door_sql, tuple(door_params))
        doors = cursor.fetchall()
        return {
            **metrics,
            "people_inside": people_inside,
            "doors": doors,
        }
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def process_scan(organization_id, operator_id, assigned_site_id,
                 assigned_door_id, code, door_id, direction):
    conn = get_mysql_connection()
    cursor = None
    try:
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT dz.id AS door_id, dz.site_id, dz.is_restricted,
                      dz.is_active, s.organization_id
               FROM doors_zones dz
               JOIN sites s ON s.id = dz.site_id
               WHERE dz.id = %s AND s.organization_id = %s
                 AND s.is_active = 1""",
            (door_id, organization_id),
        )
        door = cursor.fetchone()
        if (not door or not door["is_active"]
                or (assigned_site_id is not None and door["site_id"] != assigned_site_id)
                or (assigned_door_id is not None and door["door_id"] != assigned_door_id)):
            conn.rollback()
            return {"approved": False, "result": "DENIED_INVALID",
                    "reason": "Puerta no válida para este operador."}, 400

        cursor.execute(
            """SELECT c.id AS credential_id, c.person_id, c.valid_from,
                      c.valid_until, c.max_uses, c.uses_count, c.is_active,
                      p.full_name, p.status, p.person_type, p.valid_until AS person_valid_until
               FROM credentials c
               JOIN people p ON p.id = c.person_id
               WHERE c.credential_code = %s AND c.organization_id = %s
                 AND c.credential_type IN ('QR_TEMP', 'PIN')
               FOR UPDATE""",
            (code, organization_id),
        )
        credential = cursor.fetchone()
        result = "APPROVED"
        reason = None
        person_id = credential["person_id"] if credential else None
        credential_id = credential["credential_id"] if credential else None
        now = app_now().replace(tzinfo=None)

        if not credential:
            result, reason = "DENIED_INVALID", "Código desconocido."
        elif credential["status"] in ("BLOCKED", "SUSPENDED"):
            result, reason = "DENIED_BLOCKED", "La persona está bloqueada o suspendida."
        elif not credential["is_active"] or credential["valid_from"] > now \
                or credential["valid_until"] <= now \
                or (direction == "IN" and credential["max_uses"] is not None
                    and credential["uses_count"] >= credential["max_uses"]) \
                or (credential["person_valid_until"] is not None
                    and credential["person_valid_until"] <= now):
            result, reason = "DENIED_EXPIRED", "Credencial vencida o sin usos disponibles."
        else:
            cursor.execute(
                """SELECT allowed_days, start_time, end_time
                   FROM access_rules
                   WHERE organization_id = %s AND door_id = %s AND is_active = 1
                     AND (person_id = %s OR person_id IS NULL)
                     AND (person_type = %s OR person_type IS NULL)""",
                (
                    organization_id, door_id, person_id,
                    credential["person_type"],
                ),
            )
            rules = cursor.fetchall()
            current_minute = now.time()
            day_number = now.isoweekday()
            matched_rule = any(
                str(day_number) in (rule["allowed_days"] or "").split(",")
                and rule["start_time"] <= current_minute <= rule["end_time"]
                for rule in rules
            )
            if (rules and not matched_rule) or (door["is_restricted"] and not rules):
                result, reason = "DENIED_SCHEDULE", "Fuera del horario o zona permitidos."
            else:
                cursor.execute(
                    """SELECT direction FROM access_events
                       WHERE organization_id = %s AND person_id = %s
                         AND result IN ('APPROVED', 'MANUAL_OVERRIDE')
                       ORDER BY id DESC LIMIT 1""",
                    (organization_id, person_id),
                )
                previous = cursor.fetchone()
                if direction == "IN" and previous and previous["direction"] == "IN":
                    result, reason = "DENIED_INVALID", "La persona ya figura dentro."
                elif direction == "OUT" and (not previous or previous["direction"] != "IN"):
                    result, reason = "DENIED_INVALID", "La persona no figura dentro."

        if result == "APPROVED" and direction == "IN":
            cursor.execute(
                """UPDATE credentials SET uses_count = uses_count + 1
                   WHERE id = %s
                     AND (max_uses IS NULL OR uses_count < max_uses)
                     AND is_active = 1""",
                (credential_id,),
            )
            if cursor.rowcount != 1:
                result, reason = "DENIED_EXPIRED", "Credencial sin usos disponibles."

        cursor.execute(
            """INSERT INTO access_events
               (organization_id, site_id, door_id, person_id, credential_id,
                operator_id, direction, result, reason, event_time)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                organization_id, door["site_id"], door_id, person_id,
                credential_id, operator_id, direction, result, reason, now,
            ),
        )
        if result != "APPROVED":
            severity = "HIGH" if result in ("DENIED_INVALID", "DENIED_BLOCKED") else "MEDIUM"
            cursor.execute(
                """INSERT INTO system_alerts
                   (organization_id, description, severity, operator_id, person_id)
                   VALUES (%s, %s, %s, %s, %s)""",
                (
                    organization_id, reason or "Intento de acceso denegado.",
                    severity, operator_id, person_id,
                ),
            )
        if result == "APPROVED" and direction == "OUT" and person_id is not None:
            cursor.execute(
                """UPDATE visitor_items SET status = 'EXITED', checked_out_at = %s
                   WHERE organization_id = %s AND person_id = %s AND status = 'INSIDE'""",
                (now, organization_id, person_id),
            )
        conn.commit()
        return {
            "approved": result == "APPROVED",
            "result": result,
            "reason": reason,
            "person": credential["full_name"] if credential else None,
        }, 200
    except Exception:
        conn.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def quick_exit(organization_id, operator_id, assigned_site_id,
               assigned_door_id, person_id):
    conn = get_mysql_connection()
    cursor = None
    try:
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)
        sql = """SELECT ae.site_id
                 FROM access_events ae
                 WHERE ae.organization_id = %s AND ae.person_id = %s
                   AND ae.result IN ('APPROVED', 'MANUAL_OVERRIDE')
                   AND ae.id = (
                       SELECT MAX(latest.id)
                       FROM access_events latest
                       WHERE latest.organization_id = ae.organization_id
                         AND latest.person_id = ae.person_id
                         AND latest.result IN ('APPROVED', 'MANUAL_OVERRIDE')
                   )
                   AND ae.direction = 'IN'"""
        params = [organization_id, person_id]
        if assigned_site_id is not None:
            sql += " AND ae.site_id = %s"
            params.append(assigned_site_id)
        sql += " LIMIT 1 FOR UPDATE"
        cursor.execute(sql, tuple(params))
        occupancy = cursor.fetchone()
        if not occupancy:
            conn.rollback()
            return False
        site_id = occupancy["site_id"]
        if assigned_door_id is not None:
            cursor.execute(
                """SELECT id FROM doors_zones
                   WHERE id = %s AND site_id = %s AND is_active = 1""",
                (assigned_door_id, site_id),
            )
        else:
            cursor.execute(
                """SELECT id FROM doors_zones
                   WHERE site_id = %s AND is_active = 1 ORDER BY id LIMIT 1""",
                (site_id,),
            )
        door = cursor.fetchone()
        if not door:
            conn.rollback()
            return False
        now = app_now().replace(tzinfo=None)
        cursor.execute(
            """INSERT INTO access_events
               (organization_id, site_id, door_id, person_id, operator_id,
                direction, result, reason, event_time)
               VALUES (%s, %s, %s, %s, %s, 'OUT', 'APPROVED',
                       'Salida rápida registrada por operador', %s)""",
            (organization_id, site_id, door["id"], person_id, operator_id, now),
        )
        cursor.execute(
            """UPDATE visitor_items SET status = 'EXITED', checked_out_at = %s
               WHERE organization_id = %s AND person_id = %s AND status = 'INSIDE'""",
            (now, organization_id, person_id),
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def get_occupancy(organization_id, site_id):
    conn = get_mysql_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        sql = """SELECT occupancy.site_id, sites.name AS site_name,
                        occupancy.person_id, occupancy.doc_type,
                        occupancy.doc_number, occupancy.full_name,
                        occupancy.person_type, occupancy.company_name,
                        occupancy.last_entry_time
                 FROM v_current_occupancy occupancy
                 JOIN sites ON sites.id = occupancy.site_id
                 WHERE occupancy.organization_id = %s"""
        params = [organization_id]
        if site_id is not None:
            sql += " AND occupancy.site_id = %s"
            params.append(site_id)
        sql += " ORDER BY occupancy.site_id, occupancy.full_name"
        cursor.execute(sql, tuple(params))
        return cursor.fetchall()
    finally:
        cursor.close()
        conn.close()


def list_access_events(organization_id, site_id=None, start_date=None,
                      end_date=None, direction=None, approved=None):
    conn = get_mysql_connection()
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        query = """SELECT ae.id, ae.event_time AS fecha_hora,
                          p.full_name AS visitante_nombre,
                          o.full_name AS usuario_nombre,
                          CASE ae.direction WHEN 'IN' THEN 'entrada' ELSE 'salida' END AS tipo,
                          CASE WHEN ae.result IN ('APPROVED', 'MANUAL_OVERRIDE')
                               THEN 1 ELSE 0 END AS autorizado,
                          ae.result, ae.reason
                   FROM access_events ae
                   LEFT JOIN people p ON p.id = ae.person_id
                   LEFT JOIN operators o ON o.id = ae.operator_id
                   WHERE ae.organization_id = %s"""
        params = [organization_id]
        if site_id is not None:
            query += " AND ae.site_id = %s"
            params.append(site_id)
        if start_date:
            query += " AND DATE(ae.event_time) >= %s"
            params.append(start_date)
        if end_date:
            query += " AND DATE(ae.event_time) <= %s"
            params.append(end_date)
        if direction in ("IN", "OUT"):
            query += " AND ae.direction = %s"
            params.append(direction)
        if approved == "yes":
            query += " AND ae.result IN ('APPROVED', 'MANUAL_OVERRIDE')"
        elif approved == "no":
            query += " AND ae.result NOT IN ('APPROVED', 'MANUAL_OVERRIDE')"
        query += " ORDER BY ae.event_time DESC, ae.id DESC"
        cursor.execute(query, tuple(params))
        return cursor.fetchall()
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def get_report_access_events(organization_id, site_id, start_date, end_date):
    conn = get_mysql_connection()
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        query = """SELECT ae.event_time AS fecha_hora,
                          p.full_name AS visitante,
                          p.doc_number AS identificacion,
                          p.company_name AS empresa,
                          CASE ae.direction WHEN 'IN' THEN 'entrada' ELSE 'salida' END AS tipo,
                          CASE WHEN ae.result IN ('APPROVED', 'MANUAL_OVERRIDE')
                               THEN 1 ELSE 0 END AS autorizado,
                          o.full_name AS guardia,
                          ae.result, ae.reason
                   FROM access_events ae
                   LEFT JOIN people p ON p.id = ae.person_id
                   LEFT JOIN operators o ON o.id = ae.operator_id
                   WHERE ae.organization_id = %s
                     AND DATE(ae.event_time) BETWEEN %s AND %s"""
        params = [organization_id, start_date, end_date]
        if site_id is not None:
            query += " AND ae.site_id = %s"
            params.append(site_id)
        query += " ORDER BY ae.event_time DESC, ae.id DESC"
        cursor.execute(query, tuple(params))
        return cursor.fetchall()
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def get_access_report_statistics(organization_id, site_id, start_date, end_date):
    conn = get_mysql_connection()
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        query = """SELECT COUNT(*) AS total_accesos,
                          COALESCE(SUM(CASE WHEN result IN ('APPROVED', 'MANUAL_OVERRIDE')
                                            THEN 1 ELSE 0 END), 0) AS accesos_autorizados,
                          COALESCE(SUM(CASE WHEN result NOT IN ('APPROVED', 'MANUAL_OVERRIDE')
                                            THEN 1 ELSE 0 END), 0) AS accesos_denegados,
                          COUNT(DISTINCT person_id) AS visitantes_unicos,
                          COALESCE(SUM(CASE WHEN direction = 'IN' THEN 1 ELSE 0 END), 0)
                              AS total_entradas,
                          COALESCE(SUM(CASE WHEN direction = 'OUT' THEN 1 ELSE 0 END), 0)
                              AS total_salidas
                   FROM access_events
                   WHERE organization_id = %s
                     AND DATE(event_time) BETWEEN %s AND %s"""
        params = [organization_id, start_date, end_date]
        if site_id is not None:
            query += " AND site_id = %s"
            params.append(site_id)
        cursor.execute(query, tuple(params))
        return cursor.fetchone()
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def get_general_report_statistics(organization_id, site_id):
    conn = get_mysql_connection()
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT COUNT(*) AS total FROM people
               WHERE organization_id = %s AND status = 'ACTIVE'""",
            (organization_id,),
        )
        statistics = {"visitantes_activos": cursor.fetchone()["total"]}
        cursor.execute(
            """SELECT COUNT(*) AS total FROM operators
               WHERE organization_id = %s AND is_active = 1""",
            (organization_id,),
        )
        statistics["usuarios_activos"] = cursor.fetchone()["total"]
        site_sql = " AND site_id = %s" if site_id is not None else ""
        event_params = [organization_id]
        if site_id is not None:
            event_params.append(site_id)
        cursor.execute(
            """SELECT COUNT(*) AS total FROM access_events
               WHERE organization_id = %s AND DATE(event_time) = CURDATE()""" + site_sql,
            tuple(event_params),
        )
        statistics["accesos_hoy"] = cursor.fetchone()["total"]
        cursor.execute(
            """SELECT COUNT(*) AS total FROM system_alerts
               WHERE organization_id = %s AND DATE(created_at) = CURDATE()""",
            (organization_id,),
        )
        statistics["alertas_hoy"] = cursor.fetchone()["total"]
        cursor.execute(
            """SELECT COUNT(*) AS total FROM credentials
               WHERE organization_id = %s AND is_active = 1
                 AND valid_from <= NOW() AND valid_until > NOW()""",
            (organization_id,),
        )
        statistics["credenciales_activas"] = cursor.fetchone()["total"]
        cursor.execute(
            """SELECT DATE(event_time) AS fecha, COUNT(*) AS total,
                      SUM(CASE WHEN direction = 'IN' THEN 1 ELSE 0 END) AS entradas,
                      SUM(CASE WHEN direction = 'OUT' THEN 1 ELSE 0 END) AS salidas,
                      SUM(CASE WHEN result NOT IN ('APPROVED', 'MANUAL_OVERRIDE')
                               THEN 1 ELSE 0 END) AS denegados
               FROM access_events
               WHERE organization_id = %s""" + site_sql + """
                 AND event_time >= DATE_SUB(CURDATE(), INTERVAL 6 DAY)
               GROUP BY DATE(event_time) ORDER BY fecha DESC""",
            tuple(event_params),
        )
        accesses_by_day = cursor.fetchall()
        cursor.execute(
            """SELECT p.full_name AS nombre, p.company_name AS empresa,
                      COUNT(*) AS total_visitas
               FROM access_events ae
               JOIN people p ON p.id = ae.person_id
               WHERE ae.organization_id = %s AND ae.direction = 'IN'
                 AND ae.result IN ('APPROVED', 'MANUAL_OVERRIDE')""" +
            (" AND ae.site_id = %s" if site_id is not None else "") + """
               GROUP BY p.id, p.full_name, p.company_name
               ORDER BY total_visitas DESC LIMIT 10""",
            tuple(event_params),
        )
        frequent_visitors = cursor.fetchall()
        return statistics, accesses_by_day, frequent_visitors
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def list_alerts(organization_id, severity=None, start_date=None, end_date=None):
    conn = get_mysql_connection()
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        query = """SELECT a.id, a.description AS descripcion,
                          LOWER(a.severity) AS nivel, a.created_at AS fecha,
                          o.full_name AS usuario_nombre, p.full_name AS visitante_nombre
                   FROM system_alerts a
                   LEFT JOIN operators o ON o.id = a.operator_id
                   LEFT JOIN people p ON p.id = a.person_id
                   WHERE a.organization_id = %s"""
        params = [organization_id]
        if severity:
            query += " AND a.severity = %s"
            params.append(severity.upper())
        if start_date:
            query += " AND DATE(a.created_at) >= %s"
            params.append(start_date)
        if end_date:
            query += " AND DATE(a.created_at) <= %s"
            params.append(end_date)
        query += " ORDER BY a.created_at DESC, a.id DESC"
        cursor.execute(query, tuple(params))
        alerts = cursor.fetchall()
        cursor.execute(
            """SELECT COUNT(*) AS total,
                      SUM(CASE WHEN severity = 'HIGH' THEN 1 ELSE 0 END) AS altas,
                      SUM(CASE WHEN severity = 'MEDIUM' THEN 1 ELSE 0 END) AS medias,
                      SUM(CASE WHEN severity = 'LOW' THEN 1 ELSE 0 END) AS bajas
               FROM system_alerts
               WHERE organization_id = %s AND DATE(created_at) = CURDATE()""",
            (organization_id,),
        )
        return alerts, cursor.fetchone()
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def create_alert(organization_id, description, severity, operator_id, person_id=None):
    conn = get_mysql_connection()
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT id FROM operators
               WHERE id = %s AND organization_id = %s AND is_active = 1""",
            (operator_id, organization_id),
        )
        if cursor.fetchone() is None:
            raise ValueError("El operador no pertenece a la organización activa.")
        if person_id is not None:
            cursor.execute(
                """SELECT id FROM people
                   WHERE id = %s AND organization_id = %s""",
                (person_id, organization_id),
            )
            if cursor.fetchone() is None:
                raise ValueError("La persona no pertenece a la organización.")
        cursor.close()
        cursor = conn.cursor()
        cursor.execute(
            """INSERT INTO system_alerts
               (organization_id, description, severity, operator_id, person_id)
               VALUES (%s, %s, %s, %s, %s)""",
            (organization_id, description, severity.upper(), operator_id, person_id),
        )
        conn.commit()
        return cursor.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def delete_alert(organization_id, alert_id):
    conn = get_mysql_connection()
    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM system_alerts WHERE organization_id = %s AND id = %s",
            (organization_id, alert_id),
        )
        conn.commit()
        return cursor.rowcount == 1
    except Exception:
        conn.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()
