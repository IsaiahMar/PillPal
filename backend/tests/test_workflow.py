from test_doctors import doctor, DOC, OTHER_DOC, MED
from conftest import as_user


def test_workflow(client, patient, doctor):
    med=client.post('/api/medications',headers=patient,json=MED).json()['id']
    client.post('/api/doctors',headers=patient,json={'email':'doc-1@example.com'})
    assert client.get('/api/doctor/patients/pat-1',headers=DOC).json()['medications'][0]['id']==med
    r=client.post('/api/conversations',headers=patient,json={'doctor_id':'doc-1','subject':'Question','body':'Discuss this pill','medication_id':med})
    assert r.status_code==201,r.text
    path=f"/api/conversations/{r.json()['id']}"
    assert client.get('/api/conversations',headers=DOC).json()[0]['unread']==1
    first=client.get(path,headers=DOC)
    assert first.headers['cache-control']=='no-store'
    last=first.json()['messages'][-1]['id']
    client.post(path+'/reply',headers=patient,json={'body':'Another question'})
    client.post(path+'/read',headers=DOC,json={'through_id':last})
    assert client.get('/api/conversations',headers=DOC).json()[0]['unread']==1
    assert client.post(path+'/reply',headers=DOC,json={'body':'Thanks for asking'}).status_code==201
    history=client.get(path,headers=patient).json()['messages']
    assert history[-1]['sender_id']=='doc-1'
    assert client.get('/api/conversations',headers=patient).json()[0]['unread']==1
    client.post(path+'/read',headers=patient,json={'through_id':history[-1]['id']})
    assert client.get('/api/conversations',headers=patient).json()[0]['unread']==0
    assert client.get(path,headers=OTHER_DOC).status_code==404
    assert client.post(path+'/reply',headers=OTHER_DOC,json={'body':'x'}).status_code==404
    assert client.post(path+'/read',headers=OTHER_DOC,json={'through_id':last}).status_code==404
    assert client.post(path+'/reply',headers=patient,json={'body':'  '}).status_code==422
    assert client.post(path+'/reply',headers=patient,json={'body':'x'*4001}).status_code==422
    assert client.get(path).status_code==401
    client.put('/api/me',headers=as_user('other'),json={'full_name':'Other','role':'patient'})
    assert client.get(path,headers=as_user('other')).status_code==404
    other_med=client.post('/api/medications',headers=as_user('other'),json=MED).json()['id']
    assert client.post('/api/conversations',headers=patient,json={'doctor_id':'doc-1','subject':'x','body':'x','medication_id':other_med}).status_code==404
    client.delete('/api/doctors/doc-1',headers=patient)
    for user in (patient,DOC):
        assert client.get(path,headers=user).status_code==404
        assert client.post(path+'/reply',headers=user,json={'body':'x'}).status_code==404
        assert client.get('/api/conversations',headers=user).json()==[]


def test_private_followups(client,patient,doctor):
    client.post('/api/doctors',headers=patient,json={'email':'doc-1@example.com'})
    base='/api/doctor/patients/pat-1'
    before=client.get(base,headers=DOC).json()['counts']
    assert client.post(base+'/notes',headers=DOC,json={'body':'Private note'}).status_code==201
    assert client.put(base+'/review',headers=DOC,json={'follow_up':'2026-03-11'}).status_code==200
    saved=client.get(base+'/follow-up',headers=DOC).json()
    assert saved['notes'][0]['body']=='Private note'
    assert saved['reviewed_at'] and saved['follow_up']=='2026-03-11'
    assert client.put(base+'/review',headers=DOC,json={'follow_up':'2020-01-01'}).status_code==422
    assert client.get(base,headers=DOC).json()['counts']==before
    assert client.get(base+'/follow-up',headers=patient).status_code==403
    assert client.get(base+'/follow-up',headers=OTHER_DOC).status_code==404
    client.post('/api/doctors',headers=patient,json={'email':'doc-2@example.com'})
    assert client.get(base+'/follow-up',headers=OTHER_DOC).json()['notes']==[]
    client.delete('/api/doctors/doc-1',headers=patient)
    assert client.post(base+'/notes',headers=DOC,json={'body':'x'}).status_code==404
    assert client.put(base+'/review',headers=DOC,json={}).status_code==404
