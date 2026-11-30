"""Live acceptance against the retained synthetic demo; private credentials only.

Mutations intentionally become demo history. The separate isolation-probe tenant
has no business records and is removed in finally. Audit protection stays enabled.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta
from decimal import Decimal
import json
from pathlib import Path
import secrets
import sys
import time
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from uuid import UUID,uuid4
from zoneinfo import ZoneInfo
from sqlalchemy import create_engine,select,text,func
from sqlalchemy.orm import Session
from app.deployment import MigrationSettings,target_url,TABLES
from app.models import Business,User,UserRole,Payment,Appointment
from app.core.security import hash_password
from app.demo import LABEL,private_path

API='https://salonpulse-api.onrender.com'

def run(state_file,env_file,report_file):
    state_file=private_path(state_file);state=json.loads(state_file.read_text(encoding='utf-8'))
    assert state['label']==LABEL and state['synthetic'] is True
    config=MigrationSettings(_env_file=env_file)
    url=target_url(config.migration_database_url,config.deploy_database_host,config.deploy_database_name,'salonpulse_migrator')
    engine=create_engine(url,hide_parameters=True,connect_args={'connect_timeout':15})
    probe_id,probe_uid=uuid4(),uuid4();probe_email='acceptance-'+uuid4().hex+'@example.com';probe_password=secrets.token_urlsafe(32)
    checks=[];requests=0;started=time.monotonic();phase='prepare';probe_created=False
    def check(value,label):
        if not value:raise AssertionError(label)
        checks.append(label)
    def call(method,path,body=None,token=None,expected=200):
        nonlocal requests
        headers={'Content-Type':'application/json','Origin':'https://salonpulse-omega.vercel.app'}
        if token:headers['Authorization']='Bearer '+token
        req=Request(API+path,method=method,headers=headers,data=json.dumps(body).encode() if body is not None else None)
        try:
            with urlopen(req,timeout=50) as r:code,data=r.status,r.read()
        except HTTPError as e:
            code,data=e.code,e.read()
            if code==429:raise RuntimeError('Hosted authentication limit reached; respect Retry-After') from None
        requests+=1
        parts=path.split('?')[0].strip('/').split('/')
        category=parts[1] if len(parts)>1 else parts[0]
        check(code==expected,f'{phase}: {method} {category} expected {expected}, got {code}')
        return json.loads(data) if data else None
    def login(record):return call('POST','/api/auth/login',{'email':record['email'],'password':record['password']})['access_token']
    def create(path,data,token):return call('POST',path,data,token,201)
    try:
        with Session(engine) as s,s.begin():
            assert s.get(User,UUID(state['owner']['id'])).business_id==UUID(state['business_id'])
            s.add(Business(id=probe_id,name='Temporary isolation probe '+str(probe_id)));s.flush()
            s.add(User(id=probe_uid,business_id=probe_id,full_name='Temporary isolation owner',email=probe_email,password_hash=hash_password(probe_password),role=UserRole.OWNER,is_active=True))
        probe_created=True
        call('GET','/health');call('GET','/health/db');phase='authentication'
        owner=login(state['owner']);staff=login(state['staff_login']);other=login({'email':probe_email,'password':probe_password})
        me=call('GET','/api/auth/me',token=owner);check(me['business_id']==state['business_id'] and me['role']=='owner','Owner identity and business')
        call('GET','/api/customers',expected=401)
        for path in ('/api/staff','/api/services','/api/appointments','/api/customers'):call('GET',path,token=staff)
        for path in ('/api/analytics/revenue','/api/audit-logs','/api/finance/reconciliation'):call('GET',path,token=staff,expected=403)
        phase='directory CRUD and validation'
        customer=create('/api/customers',{'name':'Reception quick-add (Demo)','notes':'Synthetic acceptance row; removed after validation.'},staff)
        call('PATCH','/api/customers/'+customer['id'],{'name':'Reception quick-add edited (Demo)'},staff)
        call('DELETE','/api/customers/'+customer['id'],token=staff,expected=204)
        call('GET','/api/customers/'+customer['id'],token=owner,expected=404)
        call('POST','/api/customers',{'name':'','phone':'invalid'},owner,422)
        call('POST','/api/customers',{'name':'Forged tenant','business_id':str(probe_id)},owner,422)
        employee=create('/api/staff',{'name':'Trial stylist (Demo)','specialty':'Synthetic roster check'},owner)
        call('PATCH','/api/staff/'+employee['id'],{'active':False,'specialty':'Updated trial'},owner)
        call('DELETE','/api/staff/'+employee['id'],token=owner,expected=204)
        call('POST','/api/staff',{'name':'Denied'},staff,403)
        call('POST','/api/staff',{'name':'Invalid shift','hours':[{'day':1,'start':'18:00','end':'09:00'}]},owner,422)
        service=create('/api/services',{'name':'Weekend grooming offer (Demo)','price':'300.00','duration_minutes':15},owner)
        call('PATCH','/api/services/'+service['id'],{'price':'350.00','description':'Synthetic service change for audit demonstration.'},owner)
        call('DELETE','/api/services/'+service['id'],token=owner,expected=204)
        call('POST','/api/services',{'name':' classic haircut ','price':'800.00','duration_minutes':30},owner,409)
        call('POST','/api/services',{'name':'Invalid price','price':'-1.00','duration_minutes':30},owner,422)
        call('POST','/api/services',{'name':'Invalid precision','price':'1.001','duration_minutes':30},owner,422)
        call('POST','/api/services',{'name':'Denied','price':'1.00','duration_minutes':1},staff,403)
        cid,sid,vid=(state['fixtures'][k][0] for k in ('customers','staff','services'))
        phase='tenant isolation'
        for path in ('/api/customers/'+cid,'/api/staff/'+sid,'/api/services/'+vid):
            call('GET',path,token=other,expected=404);call('PATCH',path,{'name':'Tenant attack'},other,404);call('DELETE',path,token=other,expected=404)
        check(call('GET','/api/customers',token=other)['total']==0,'Other tenant sees zero demo customers')
        phase='appointments and conflict locks'
        start=(datetime.now(ZoneInfo('Asia/Karachi'))+timedelta(days=3)).replace(hour=15,minute=0,second=0,microsecond=0)
        base={'customer_id':cid,'staff_id':sid,'service_id':vid,'starts_at':start.isoformat()}
        booking=create('/api/appointments',base,owner)
        call('POST','/api/appointments',base,other,404)
        call('POST','/api/appointments',base,owner,409)
        call('POST','/api/appointments',{**base,'starts_at':(start-timedelta(days=5)).isoformat()},owner,422)
        call('POST','/api/appointments',{**base,'starts_at':start.replace(hour=23).isoformat()},owner,422)
        call('PATCH','/api/appointments/'+booking['id'],{'starts_at':(start+timedelta(hours=1)).isoformat()},owner)
        call('PATCH','/api/staff/'+sid,{'active':False},owner,409)
        call('PATCH','/api/staff/'+sid,{'active':False,'confirm_upcoming':True},owner)
        call('POST','/api/appointments',{**base,'starts_at':(start+timedelta(days=1)).isoformat()},owner,422)
        call('PATCH','/api/staff/'+sid,{'active':True},owner)
        call('PATCH','/api/services/'+vid,{'active':False},owner,409)
        call('PATCH','/api/services/'+vid,{'active':False,'confirm_upcoming':True},owner)
        call('POST','/api/appointments',{**base,'starts_at':(start+timedelta(days=1)).isoformat()},owner,422)
        call('PATCH','/api/services/'+vid,{'active':True,'price':'850.00'},owner)
        preserved=call('GET','/api/appointments/'+booking['id'],token=owner)
        check(Decimal(preserved['booked_price'])==Decimal('800.00'),'Booked price snapshot survives catalog change')
        call('PATCH','/api/services/'+vid,{'price':'800.00'},owner)
        call('DELETE','/api/appointments/'+booking['id'],token=staff,expected=204)
        check(call('GET','/api/appointments/'+booking['id'],token=owner)['status']=='cancelled','Cancellation preserves history')
        call('POST','/api/appointments/'+booking['id']+'/payments',{'amount':'1.00','method':'cash','idempotency_key':str(uuid4())},owner,409)
        # A cancelled slot is immediately available again.
        paid=create('/api/appointments',{**base,'starts_at':(start+timedelta(hours=1)).isoformat()},owner)
        call('DELETE','/api/appointments/'+state['fixtures']['appointments'][0],token=owner,expected=409)
        conflict={**base,'staff_id':state['fixtures']['staff'][2],'starts_at':(start+timedelta(days=1)).isoformat()}
        def concurrent_create(_):
            req=Request(API+'/api/appointments',method='POST',headers={'Content-Type':'application/json','Authorization':'Bearer '+owner},data=json.dumps(conflict).encode())
            try:
                with urlopen(req,timeout=45) as r:return r.status
            except HTTPError as e:return e.code
        with ThreadPoolExecutor(max_workers=2) as pool:statuses=list(pool.map(concurrent_create,range(2)))
        check(sorted(statuses)==[201,409],'Concurrent booking requests produce one booking')
        walk=create('/api/appointments',{'customer_id':state['fixtures']['customers'][1],'staff_id':state['fixtures']['staff'][1],
            'service_id':state['fixtures']['services'][5],'booking_type':'walk_in'},staff)
        check(walk['status']=='in_progress','Walk-in starts immediately')
        call('PATCH','/api/appointments/'+walk['id'],{'status':'completed'},staff)
        call('PATCH','/api/appointments/'+walk['id'],{'status':'confirmed'},owner,409)
        phase='payments and recovery'
        path='/api/appointments/'+paid['id'];key=str(uuid4())
        payload={'amount':'250.00','method':'cash','idempotency_key':key,'reference':'Synthetic demo receipt'}
        receipt=create(path+'/payments',payload,owner)
        replay=call('POST',path+'/payments',payload,owner)
        check(replay['id']==receipt['id'],'Duplicate payment replay returns original receipt')
        call('POST',path+'/payments',{**payload,'amount':'251.00'},owner,409)
        create(path+'/payments',{'amount':'100.00','method':'jazzcash','idempotency_key':str(uuid4())},staff)
        call('GET',path+'/payments',token=staff,expected=403)
        call('GET','/api/payments/'+receipt['id'],token=other,expected=404)
        check(call('GET',path+'/payment-summary',token=staff)['balance_due']=='450.00','Staff sees necessary balance only')
        intent=create(path+'/payment-intents',{'amount':'450.00','method':'bank_transfer','idempotency_key':str(uuid4())},owner)
        active=call('GET',path+'/payment-intents/active',token=owner)
        check(active['intent_id']==intent['intent_id'],'Pending recovery survives independent request')
        intent_path=path+'/payment-intents/'+intent['intent_id']
        call('POST',intent_path+'/reconcile',token=staff,expected=404)
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:call('POST',intent_path+'/confirm',token=owner),range(2)))
        check(all(r['state']=='recorded' for r in results),'Concurrent intent retries converge to recorded')
        recovered=call('POST',intent_path+'/reconcile',token=owner)
        check(recovered['summary']['total_paid']=='800.00','Lost response recovery has exactly one final payment')
        call('POST',intent_path+'/acknowledge',token=owner)
        history=call('GET',path+'/payments?limit=2',token=owner)
        check(history['total']==3 and len(history['items'])==2,'Payment history pagination and receipt count')
        check(history['summary']['state']=='paid','Full payment state derived from totals')
        call('POST',path+'/payments',{'amount':'0.01','method':'easypaisa','idempotency_key':str(uuid4())},owner,409)
        phase='analytics audit reconciliation'
        analytics=call('GET','/api/analytics/revenue',token=owner)
        reconciliation=call('GET','/api/finance/reconciliation',token=owner)
        check(reconciliation['consistent'] and reconciliation['totals_match'],'Financial reconciliation consistent')
        check(all(v==0 for v in reconciliation['issues'].values()),'Zero financial integrity issues')
        check(analytics['currency']=='PKR' and analytics['timezone']=='Asia/Karachi','Business currency and timezone')
        with engine.connect() as c:
            c.exec_driver_sql('SET TRANSACTION READ ONLY')
            bid=UUID(state['business_id']);total=c.scalar(select(func.coalesce(func.sum(Payment.amount),0)).where(Payment.business_id==bid))
            check(Decimal(reconciliation['collected_total'])==total,'Collected revenue matches independent SQL Decimal oracle')
            for period in ('daily','weekly','monthly'):
                start_date=datetime.fromisoformat(analytics[period]['start']).replace(tzinfo=ZoneInfo('Asia/Karachi'))
                end_date=datetime.fromisoformat(analytics[period]['end_exclusive']).replace(tzinfo=ZoneInfo('Asia/Karachi'))
                total=c.scalar(select(func.coalesce(func.sum(Payment.amount),0)).where(Payment.business_id==bid,Payment.paid_at>=start_date,Payment.paid_at<end_date))
                check(total==Decimal(analytics[period]['collected']),period+' revenue matches timezone-bounded SQL oracle')
        audits=call('GET','/api/audit-logs?limit=5',token=owner)
        check(audits['total']>=3 and len(audits['items'])==5,'Paginated owner audit history present')
        call('GET','/api/workspace',token=owner)
        state['acceptance']={'paid_appointment':paid['id'],'walk_in':walk['id'],'cancelled':booking['id']}
        state_file.write_text(json.dumps(state,indent=2),encoding='utf-8')
        result={'status':'passed','http_requests':requests+2,'checks_passed':len(checks),'duration_seconds':round(time.monotonic()-started,2),
            'checks':checks,'demo_data_retained':True,'isolated_probe_cleanup':'pending','credentials_published':False}
        report_file.write_text(json.dumps(result,indent=2),encoding='utf-8')
        print('Live acceptance passed:',len(checks),'checks. Intentional synthetic demo history retained.')
    finally:
        if probe_created:
            with Session(engine) as s,s.begin():
                probe=s.get(Business,probe_id);user=s.get(User,probe_uid)
                assert probe and probe.name=='Temporary isolation probe '+str(probe_id) and user.email==probe_email
                from app.db.base import Base
                for table in Base.metadata.tables.values():
                    if table.name not in {'businesses','users'} and 'business_id' in table.c:
                        assert s.scalar(select(func.count()).select_from(table).where(table.c.business_id==probe_id))==0
                s.delete(user);s.flush();s.delete(probe)
            print('Isolated cross-tenant probe removed; no original or intentional demo data deleted.')
            if report_file.exists():
                report=json.loads(report_file.read_text(encoding='utf-8'));report['isolated_probe_cleanup']='passed';report_file.write_text(json.dumps(report,indent=2),encoding='utf-8')
        engine.dispose()

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--state-file',type=Path,required=True)
    parser.add_argument('--env-file',type=Path,required=True);parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args()
    try:run(args.state_file,args.env_file,args.report)
    except Exception as e:
        print('Acceptance stopped safely:',type(e).__name__,str(e) if isinstance(e,(AssertionError,RuntimeError)) else 'private details suppressed')
        raise SystemExit(1) from None
if __name__=='__main__':main()
