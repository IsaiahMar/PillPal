import unittest
import test_integration
from main import app, get_db
from datetime import date, timedelta

class DoctorWorkflowTest(unittest.TestCase):
    setUp = test_integration.PortalIntegrationTest.setUp
    tearDown = test_integration.PortalIntegrationTest.tearDown
    login = test_integration.PortalIntegrationTest.login
    def test_saved_notes_reviews_history_and_revocation(self):
        self.login('doctor@example.com')
        with self.client.session_transaction() as session:
            token=session['csrf_token']; doctor_id=session['user_id']
        base='/doctor/patients/1'
        self.assertEqual(self.client.post(base+'/notes',data={'body':'test'}).status_code,400)
        self.assertEqual(self.client.post(base+'/notes',data={'body':' ','csrf_token':token}).status_code,400)
        self.assertEqual(self.client.post(base+'/notes',data={'body':'Follow up next visit','csrf_token':token}).status_code,201)
        data=self.client.get(base+'/records?days=7').json
        self.assertEqual(data['notes'][0]['body'],'Follow up next visit')
        self.assertTrue(data['notes'][0]['author'])
        self.assertTrue(data['notes'][0]['created_at'])
        start=(date.today()-timedelta(days=6)).isoformat()
        self.assertTrue(all(start<=x['scheduled_date']<=date.today().isoformat() for x in data['history']))
        self.assertEqual(self.client.get(base+'/records?days=99').status_code,400)
        with app.app_context(): before=get_db().execute('SELECT COUNT(*) FROM dose_logs').fetchone()[0]
        self.assertEqual(self.client.post(base+'/review',data={'csrf_token':token,'follow_up':'2000-01-01'}).status_code,400)
        self.assertEqual(self.client.post(base+'/review',data={'csrf_token':token,'follow_up':date.today().isoformat()}).status_code,200)
        self.assertTrue(self.client.get(base+'/records').json['review']['reviewed_at'])
        with app.app_context():
            db=get_db()
            self.assertEqual(before,db.execute('SELECT COUNT(*) FROM dose_logs').fetchone()[0])
            other=db.execute("INSERT INTO users(name,email,password_hash,role) VALUES('Other','other@example.com','unused','doctor')").lastrowid
            db.execute('INSERT INTO doctor_links VALUES(1,?)',(other,));db.commit()
        with self.client.session_transaction() as session: session['user_id']=other
        self.assertEqual(self.client.get(base+'/records').json['notes'],[])
        with self.client.session_transaction() as session: session['user_id']=doctor_id
        self.assertEqual(len(self.client.get(base+'/records').json['notes']),1)
        with app.app_context():
            get_db().execute('DELETE FROM doctor_links');get_db().commit()
        self.assertEqual(self.client.get(base+'/records').status_code,403)
        self.assertEqual(self.client.post(base+'/notes',data={'body':'No access','csrf_token':token}).status_code,403)
        self.assertEqual(self.client.post(base+'/review',data={'csrf_token':token}).status_code,403)

if __name__=='__main__': unittest.main()
