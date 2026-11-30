"""PillPal doctor portal UI prototype with static sample records."""
from flask import Flask, render_template

app = Flask(__name__)

PATIENTS = [
    {"id": "PP-1001", "name": "Eleanor Brooks", "initials": "EB", "age": 72, "caregiver": "Jamie Brooks", "status": "Needs review", "confirmed": 5, "scheduled": 6,
     "medications": [{"name": "Sample medication A", "dose": "1 tablet", "time": "8:00 AM", "status": "Confirmed", "remaining": 24}, {"name": "Sample medication B", "dose": "1 tablet", "time": "12:00 PM", "status": "Unconfirmed", "remaining": 8}],
     "activity": ["8:12 AM · Morning dose recorded as taken", "12:00 PM · Scheduled dose awaiting confirmation"]},
    {"id": "PP-1002", "name": "Arthur Chen", "initials": "AC", "age": 68, "caregiver": "Morgan Chen", "status": "Up to date", "confirmed": 4, "scheduled": 4,
     "medications": [{"name": "Sample medication C", "dose": "1 tablet", "time": "9:00 AM", "status": "Confirmed", "remaining": 18}],
     "activity": ["9:03 AM · Morning dose recorded as taken", "1:02 PM · Afternoon dose recorded as taken"]},
    {"id": "PP-1003", "name": "Rosa Williams", "initials": "RW", "age": 75, "caregiver": "Alex Williams", "status": "Needs review", "confirmed": 2, "scheduled": 3,
     "medications": [{"name": "Sample medication D", "dose": "1 tablet", "time": "10:00 AM", "status": "Unconfirmed", "remaining": 12}],
     "activity": ["8:05 AM · Morning dose recorded as taken", "10:00 AM · Scheduled dose awaiting confirmation"]},
    {"id": "PP-1004", "name": "Henry Patel", "initials": "HP", "age": 70, "caregiver": "Sam Patel", "status": "Up to date", "confirmed": 3, "scheduled": 3,
     "medications": [{"name": "Sample medication E", "dose": "1 tablet", "time": "8:30 AM", "status": "Confirmed", "remaining": 21}],
     "activity": ["8:31 AM · Morning dose recorded as taken"]},
]

@app.get('/')
@app.get('/doctor')
def doctor_dashboard():
    return render_template('doctor.html', patients=PATIENTS,
        confirmed=sum(p['confirmed'] for p in PATIENTS),
        scheduled=sum(p['scheduled'] for p in PATIENTS),
        review=sum(p['status'] == 'Needs review' for p in PATIENTS))


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000)
