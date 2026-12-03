import os
import tempfile
import unittest
from main import app
from seed import seed


class PortalIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.previous_url = app.config.get('DATABASE_URL')
        app.config['DATABASE_URL'] = None
        self.previous = app.config['DATABASE']
        app.config['DATABASE'] = os.path.join(self.directory.name, 'test.db')
        seed()
        self.client = app.test_client()

    def tearDown(self):
        app.config['DATABASE_URL'] = self.previous_url
        app.config['DATABASE'] = self.previous
        self.directory.cleanup()

    def login(self, email):
        self.client.get('/login')
        with self.client.session_transaction() as session:
            token = session['csrf_token']
        return self.client.post('/login', data=dict(email=email, password='password123', csrf_token=token), follow_redirects=True)

    def test_portals_share_one_app(self):
        self.assertEqual(self.client.get('/').status_code, 302)
        self.assertEqual(self.client.get('/login').status_code, 200)
        self.assertEqual(self.client.get('/register').status_code, 200)
        self.assertEqual(self.client.get('/doctor').status_code, 302)
        self.assertEqual(self.client.get('/dashboard').status_code, 302)
        for asset in ['doctor.css', 'doctor.js', 'style.css']:
            with self.client.get('/static/' + asset) as response:
                self.assertEqual(response.status_code, 200)

    def test_patient_login(self):
        response = self.login('pat@example.com')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Lisinopril', response.data)
        for path in ['/medications/new', '/contacts', '/caregivers', '/doctors']:
            self.assertEqual(self.client.get(path).status_code, 200)

    def test_doctor_assignment_access(self):
        self.assertEqual(self.login('doctor@example.com').status_code, 200)
        page = self.client.get('/doctor')
        self.assertIn(b'Pat Demo', page.data)
        self.assertIn(b'Lisinopril', page.data)
        self.assertEqual(self.client.get('/medications/new').status_code, 403)
        from main import get_db
        with app.app_context():
            get_db().execute('DELETE FROM doctor_links')
            get_db().commit()
        self.assertNotIn(b'Lisinopril', self.client.get('/doctor').data)

    def test_patient_cannot_be_doctor(self):
        self.login('pat@example.com')
        self.assertEqual(self.client.get('/doctor').status_code, 403)
        self.client.get('/doctors')
        with self.client.session_transaction() as session:
            token = session['csrf_token']
        self.assertEqual(self.client.post('/doctors', data={'email':'doctor@example.com','csrf_token':token}).status_code, 302)

    def test_caregiver_permissions(self):
        self.assertEqual(self.login('care@example.com').status_code, 200)
        self.assertEqual(self.client.get('/patients/1').status_code, 200)
        self.assertEqual(self.client.get('/patients/999').status_code, 403)
        self.assertEqual(self.client.get('/medications/new').status_code, 403)


if __name__ == '__main__':
    unittest.main()
