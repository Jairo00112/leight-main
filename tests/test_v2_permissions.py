import unittest

from flask import Flask, session

from models.database import obtener_permisos_usuario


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


if __name__ == "__main__":
    unittest.main()
