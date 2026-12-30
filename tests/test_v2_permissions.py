import unittest

from flask import Flask, session

from app import app
from models.database import obtener_permisos_usuario
from utils.time_utils import parse_date_input


class V2RolePermissionTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.secret_key = "test-only"

    def test_admin_has_operator_management_and_reports(self):
        with self.app.test_request_context("/"):
            session.update(operator_id=12, organization_id=3, role="ADMIN")

            permissions = obtener_permisos_usuario(12)

            self.assertIn("usuarios.ver_usuarios", permissions)
            self.assertIn("reportes.exportar_reportes", permissions)
            self.assertIn("configuracion.gestionar_roles", permissions)

    def test_guard_cannot_manage_operators_or_reports(self):
        with self.app.test_request_context("/"):
            session.update(operator_id=12, organization_id=3, role="GUARD")

            permissions = obtener_permisos_usuario(12)

            self.assertIn("acceso.control_acceso", permissions)
            self.assertNotIn("usuarios.ver_usuarios", permissions)
            self.assertNotIn("reportes.ver_reportes", permissions)

    def test_permissions_are_not_returned_for_a_different_operator(self):
        with self.app.test_request_context("/"):
            session.update(operator_id=12, organization_id=3, role="ADMIN")

            self.assertEqual(obtener_permisos_usuario(13), [])

    def test_guard_has_no_edit_or_delete_permissions(self):
        with self.app.test_request_context("/"):
            session.update(operator_id=12, organization_id=3, role="GUARD")

            permissions = obtener_permisos_usuario(12)

            self.assertFalse(any(
                "editar" in permission or "eliminar" in permission
                for permission in permissions
            ))


class DateInputTests(unittest.TestCase):
    def test_parses_html_date_and_colombian_fallback(self):
        self.assertEqual(str(parse_date_input("2025-08-12")), "2025-08-12")
        self.assertEqual(str(parse_date_input("12/08/2025")), "2025-08-12")

    def test_rejects_empty_and_invalid_date_values(self):
        for value in ("", "31/02/2025", "not-a-date", None):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_date_input(value)

    def test_daily_report_accepts_empty_end_date_and_both_formats(self):
        for date_value in ("2025-08-12", "12/08/2025"):
            with self.subTest(date_value=date_value):
                client = app.test_client()
                with client.session_transaction() as browser_session:
                    browser_session.update(
                        usuario_id=12,
                        operator_id=12,
                        organization_id=3,
                        role="ADMIN",
                        _csrf_token="test-token",
                    )

                response = client.post("/reportes", data={
                    "csrf_token": "test-token",
                    "tipo": "diario",
                    "fecha_inicio": date_value,
                    "fecha_fin": "",
                    "formato": "html",
                })

                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.headers["Location"].endswith("/reportes/ver"))
                with client.session_transaction() as browser_session:
                    self.assertEqual(
                        browser_session["reporte_params"]["fecha_inicio"],
                        "2025-08-12",
                    )
                    self.assertEqual(
                        browser_session["reporte_params"]["fecha_fin"],
                        "2025-08-12",
                    )

    def test_monthly_report_rejects_more_than_31_inclusive_days(self):
        client = app.test_client()
        with client.session_transaction() as browser_session:
            browser_session.update(
                usuario_id=12,
                operator_id=12,
                organization_id=3,
                role="ADMIN",
                _csrf_token="test-token",
            )

        response = client.post("/reportes", data={
            "csrf_token": "test-token",
            "tipo": "mensual",
            "fecha_inicio": "2025-01-01",
            "fecha_fin": "2025-02-01",
            "formato": "html",
        })

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/reportes"))
        with client.session_transaction() as browser_session:
            self.assertNotIn("reporte_params", browser_session)


if __name__ == "__main__":
    unittest.main()
