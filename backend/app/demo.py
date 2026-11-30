"""Additive synthetic portfolio fixtures. No deletes, migrations or credential output.

Default is a plan. --apply requires the separately guarded migration URL and an
ignored private state file. Re-running with that state verifies and preserves it.
"""
import argparse
from datetime import datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
import secrets
import subprocess
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from app.deployment import MigrationSettings, target_url
from app.models import Business, User, UserRole, Customer, Staff, Service, Appointment, Payment, AuditLog
from app.core.security import hash_password

LABEL = 'Gulberg Studio (Synthetic Portfolio Demo)'
CUSTOMERS = ['Ahmed Raza', 'Hassan Ali', 'Omar Farooq', 'Ayesha Khan', 'Fatima Noor', 'Sara Malik', 'Bilal Ahmed', 'Zain Iqbal']
SERVICES = [('Classic haircut','Hair',30,'800.00'),('Beard trim','Grooming',20,'400.00'),
 ('Haircut and beard','Grooming',45,'1100.00'),('Refreshing facial','Skin',45,'1800.00'),
 ('Hair colour','Hair',60,'3500.00'),('Style consultation','Consultation',15,'300.00')]


def private_path(path):
    path = path.resolve()
    result = subprocess.run(['git','check-ignore','-q',str(path)],capture_output=True)
    if result.returncode != 0:
        raise ValueError('State file must be Git-ignored before creating credentials')
    return path


def fixtures(session, state):
    """Insert only the manifest's newly allocated tenant; caller owns transaction."""
    bid = UUID(state['business_id'])
    if session.get(Business,bid) is not None:
        owner=session.get(User,UUID(state['owner']['id']))
        if not owner or owner.business_id != bid or owner.email != state['owner']['email']:
            raise ValueError('Existing demo identity does not match private state')
        return False
    if session.scalar(select(Business.id).where(Business.name==LABEL)) is not None:
        raise ValueError('Demo exists without this manifest; refusing duplicate or overwrite')
    now=datetime.now(ZoneInfo('Asia/Karachi'));today=now.replace(hour=0,minute=0,second=0,microsecond=0)
    session.add(Business(id=bid,name=LABEL,timezone='Asia/Karachi',currency='PKR'));session.flush()
    for key,role in [('owner',UserRole.OWNER),('staff_login',UserRole.STAFF)]:
        record=state[key]
        session.add(User(id=UUID(record['id']),business_id=bid,full_name=record['name'],email=record['email'],
            password_hash=hash_password(record['password']),role=role,is_active=True))
    session.flush()
    customers=[Customer(business_id=bid,name=name+' (Demo)',notes='Synthetic portfolio customer. No real contact details.') for name in CUSTOMERS]
    hours=[{'day':day,'start':'09:00','end':'23:00'} for day in range(7)]
    staff=[Staff(business_id=bid,name=name+' (Demo)',specialty=specialty,hours=hours,active=True)
        for name,specialty in [('Usman Ali','Barber and grooming'),('Sana Ahmed','Hair and skincare'),('Bilal Hassan','Stylist')]]
    services=[Service(business_id=bid,name=name,category=category,duration_minutes=minutes,price=Decimal(price),
        description='Synthetic portfolio service; prices in PKR.',active=True) for name,category,minutes,price in SERVICES]
    session.add_all(customers+staff+services);session.flush()
    appointments=[];payments=[]
    for day in range(7):
        for offset in range(2):
            service=services[(day+offset)%len(services)]
            start=today-timedelta(days=day)+timedelta(hours=10+offset*2)
            # Today can only be represented as completed when it is actually past.
            if start+timedelta(minutes=service.duration_minutes)>now:continue
            appointment=Appointment(business_id=bid,customer_id=customers[(day+offset)%len(customers)].id,
                staff_id=staff[offset].id,service_id=service.id,starts_at=start,
                ends_at=start+timedelta(minutes=service.duration_minutes),status='completed',booking_type='scheduled',
                booked_price=service.price,booked_duration_minutes=service.duration_minutes)
            session.add(appointment);session.flush();appointments.append(appointment)
            # One partial receipt on alternating days gives useful honest balances.
            amount=service.price if day%2==0 else service.price/2
            payment=Payment(business_id=bid,appointment_id=appointment.id,recorded_by_id=UUID(state['owner']['id']),
                amount=amount,currency='PKR',method=['cash','bank_transfer','jazzcash','easypaisa'][(day+offset)%4],
                reference='Synthetic portfolio receipt',paid_at=start+timedelta(minutes=service.duration_minutes))
            session.add(payment);session.flush();payments.append(payment)
            session.add(AuditLog(business_id=bid,operator_id=UUID(state['owner']['id']),action='payment.recorded',resource_id=payment.id,created_at=payment.paid_at))
    for i in range(5):
        service=services[i];start=today+timedelta(days=1 if i<3 else 2,hours=11+i)
        appointment=Appointment(business_id=bid,customer_id=customers[i].id,staff_id=staff[i%3].id,
            service_id=service.id,starts_at=start,ends_at=start+timedelta(minutes=service.duration_minutes),
            status='confirmed',booking_type='scheduled',booked_price=service.price,booked_duration_minutes=service.duration_minutes)
        session.add(appointment);session.flush();appointments.append(appointment)
        session.add(AuditLog(business_id=bid,operator_id=UUID(state['owner']['id']),action='appointment.created',resource_id=appointment.id))
    state['fixtures']={'customers':[str(x.id) for x in customers],'staff':[str(x.id) for x in staff],
        'services':[str(x.id) for x in services],'appointments':[str(x.id) for x in appointments]}
    return True


def initialize(env_file,state_file):
    state_file=private_path(state_file)
    if state_file.exists():state=json.loads(state_file.read_text(encoding='utf-8'))
    else:
        tag=uuid4().hex
        state={'business_id':str(uuid4()),'label':LABEL,'synthetic':True}
        for key,role,name in [('owner','owner','Ayesha Malik (Demo Owner)'),('staff_login','staff','Usman Ali (Demo Reception)')]:
            state[key]={'id':str(uuid4()),'name':name,'email':f'portfolio-{role}-{tag}@example.com','password':secrets.token_urlsafe(32)}
        state_file.write_text(json.dumps(state,indent=2),encoding='utf-8')
    if state.get('label')!=LABEL or state.get('synthetic') is not True:raise ValueError('Not a recognized demo manifest')
    config=MigrationSettings(_env_file=env_file)
    url=target_url(config.migration_database_url,config.deploy_database_host,config.deploy_database_name,'salonpulse_migrator')
    engine=create_engine(url,hide_parameters=True,connect_args={'connect_timeout':15})
    try:
        with Session(engine) as session, session.begin():created=fixtures(session,state)
        state_file.write_text(json.dumps(state,indent=2),encoding='utf-8')
        print('Synthetic demo created.' if created else 'Existing demo identity verified; records and edits preserved.')
        print('Credentials remain only in the ignored private state file. No existing tenant was changed.')
    finally:engine.dispose()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true');parser.add_argument('--env-file',type=Path)
    parser.add_argument('--state-file',type=Path)
    args=parser.parse_args()
    if not args.apply:
        print('Plan only: create one synthetic business, owner/staff logins, 8 customers, 3 staff, 6 services, historical receipts and future appointments. No database access.');return
    if not args.env_file or not args.state_file:parser.error('--apply requires private --env-file and --state-file')
    try:initialize(args.env_file,args.state_file)
    except Exception:
        print('Demo setup failed; private details suppressed. Keep the manifest for safe recovery.');raise SystemExit(1) from None

if __name__=='__main__':main()
