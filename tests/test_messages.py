import unittest
import test_integration
from main import app,get_db

class MessagingTest(unittest.TestCase):
    setUp=test_integration.PortalIntegrationTest.setUp
    tearDown=test_integration.PortalIntegrationTest.tearDown
    login=test_integration.PortalIntegrationTest.login

    def token(self):
        with self.client.session_transaction() as s: return s['csrf_token']

    def test_conversation_reply_unread_and_revocation(self):
        self.login('pat@example.com')
        with app.app_context():
            doctor=get_db().execute("SELECT id FROM users WHERE role='doctor'").fetchone()[0]
            med=get_db().execute('SELECT id FROM medications WHERE user_id=1').fetchone()[0]
        token=self.token()
        payload=dict(doctor_id=doctor,medication_id=med,subject='Question',body='<script>hello</script>',csrf_token=token)
        self.assertEqual(self.client.post('/api/conversations',data={**payload,'medication_id':999}).status_code,403)
        self.assertEqual(self.client.post('/api/conversations',data={**payload,'body':' '}).status_code,400)
        r=self.client.post('/api/conversations',data=payload);self.assertEqual(r.status_code,201);cid=r.json['id']
        self.assertEqual(self.client.get('/messages').status_code,200)
        self.assertEqual(self.client.get('/api/conversations').json[0]['unread'],0)
        self.login('doctor@example.com');token=self.token()
        self.assertEqual(self.client.get('/api/conversations').json[0]['unread'],1)
        messages=self.client.get(f'/api/conversations/{cid}').json
        self.assertEqual(messages[0]['body'],'<script>hello</script>')
        self.assertEqual(self.client.post(f'/api/conversations/{cid}/read',data={'through_id':messages[-1]['id'],'csrf_token':token}).status_code,200)
        self.assertEqual(self.client.get('/api/conversations').json[0]['unread'],0)
        self.assertEqual(self.client.post(f'/api/conversations/{cid}/reply',data={'body':'Reply'}).status_code,400)
        self.assertEqual(self.client.post(f'/api/conversations/{cid}/reply',data={'body':'Reply','csrf_token':token}).status_code,201)
        self.login('pat@example.com');self.assertEqual(self.client.get('/api/conversations').json[0]['unread'],1)
        self.assertEqual(len(self.client.get(f'/api/conversations/{cid}').json),2)
        self.login('care@example.com');self.assertEqual(self.client.get(f'/api/conversations/{cid}').status_code,403)
        self.login('doctor@example.com');token=self.token()
        with app.app_context():get_db().execute('DELETE FROM doctor_links');get_db().commit()
        self.assertEqual(self.client.get('/api/conversations').json,[])
        self.assertEqual(self.client.get(f'/api/conversations/{cid}').status_code,403)
        self.assertEqual(self.client.post(f'/api/conversations/{cid}/reply',data={'body':'Blocked','csrf_token':token}).status_code,403)

    def test_other_doctor_cannot_access(self):
        self.login('pat@example.com')
        with app.app_context():
            db=get_db();doctor=db.execute("SELECT id FROM users WHERE role='doctor'").fetchone()[0]
            other=db.execute("INSERT INTO users(name,email,password_hash,role) VALUES('Other','other@example.com','unused','doctor')").lastrowid;db.execute('INSERT INTO doctor_links VALUES(1,?)',(other,));db.commit()
        r=self.client.post('/api/conversations',data={'doctor_id':doctor,'subject':'General','body':'Hello','csrf_token':self.token()})
        cid=r.json['id']
        with self.client.session_transaction() as s:s['user_id']=other
        self.assertEqual(self.client.get('/api/conversations').json,[])
        self.assertEqual(self.client.get(f'/api/conversations/{cid}').status_code,403)
