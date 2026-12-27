import os
from datetime import date, datetime
from urllib.parse import quote
from fastapi import FastAPI, Request, Form, Depends, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy import create_engine, Column, Integer, String, Text, Date, DateTime, ForeignKey, UniqueConstraint, LargeBinary, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker, relationship, Session
try:
    from werkzeug.security import generate_password_hash, check_password_hash
except ImportError:  # local smoke-test fallback; Render installs Werkzeug from requirements
    import hashlib, secrets, hmac
    def generate_password_hash(password):
        salt=secrets.token_hex(16)
        digest=hashlib.pbkdf2_hmac('sha256',password.encode(),salt.encode(),600000).hex()
        return f'pbkdf2_sha256$600000${salt}${digest}'
    def check_password_hash(encoded,password):
        try:
            method,iterations,salt,digest=encoded.split('$',3)
            if method!='pbkdf2_sha256': return False
            actual=hashlib.pbkdf2_hmac('sha256',password.encode(),salt.encode(),int(iterations)).hex()
            return hmac.compare_digest(actual,digest)
        except Exception: return False

DB_URL = os.getenv('DATABASE_URL', 'sqlite:///./smartschool.db').strip()
if os.getenv('REQUIRE_DATABASE_URL','false').lower()=='true' and not os.getenv('DATABASE_URL'):
    raise RuntimeError('DATABASE_URL is required on Render. Configure a persistent PostgreSQL database before deployment.')
if DB_URL.startswith('postgres://'):
    DB_URL = DB_URL.replace('postgres://', 'postgresql+psycopg://', 1)
elif DB_URL.startswith('postgresql://'):
    DB_URL = DB_URL.replace('postgresql://', 'postgresql+psycopg://', 1)
connect_args = {'check_same_thread': False} if DB_URL.startswith('sqlite') else {'connect_timeout': 10}
engine = create_engine(DB_URL, connect_args=connect_args, pool_pre_ping=True, pool_recycle=300)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

class User(Base):
    __tablename__='users'
    id=Column(Integer, primary_key=True)
    name=Column(String(120), nullable=False)
    email=Column(String(180), unique=True, nullable=False)
    password_hash=Column(String(255), nullable=False)
    role=Column(String(20), nullable=False)
    phone=Column(String(30), default='')
    assigned_classes=Column(String(300), default='')
    active=Column(Integer, default=1)
    must_change_password=Column(Integer, default=0)
    photo_data=Column(LargeBinary, nullable=True)
    photo_mime=Column(String(120), default='image/jpeg')

class Employee(Base):
    __tablename__='employees'
    id=Column(Integer, primary_key=True)
    name=Column(String(120), nullable=False)
    designation=Column(String(100), nullable=False)
    phone=Column(String(30), default='')
    email=Column(String(180), default='')
    active=Column(Integer, default=1)

class Student(Base):
    __tablename__='students'
    id=Column(Integer, primary_key=True)
    name=Column(String(120), nullable=False)
    admission_no=Column(String(40), unique=True, nullable=False)
    class_name=Column(String(20), nullable=False)
    section=Column(String(10), default='A')
    active=Column(Integer, default=1)
    parent_id=Column(Integer, ForeignKey('users.id'), nullable=False)
    created_by=Column(Integer, ForeignKey('users.id'), nullable=False)
    admission_date=Column(Date, nullable=True)
    parent=relationship('User', foreign_keys=[parent_id])


class Holiday(Base):
    __tablename__='school_holidays'
    id=Column(Integer, primary_key=True)
    holiday_date=Column(Date, nullable=False, unique=True)
    title=Column(String(180), nullable=False)
    details=Column(Text, default='')
    created_at=Column(DateTime, default=datetime.utcnow)

class Attendance(Base):
    __tablename__='attendance'
    id=Column(Integer, primary_key=True)
    student_id=Column(Integer, ForeignKey('students.id'), nullable=False)
    day=Column(Date, nullable=False)
    status=Column(String(12), nullable=False)
    marked_by=Column(Integer, ForeignKey('users.id'), nullable=False)
    __table_args__=(UniqueConstraint('student_id','day',name='uq_student_day'),)
    student=relationship('Student')

class Result(Base):
    __tablename__='results'
    id=Column(Integer, primary_key=True)
    student_id=Column(Integer, ForeignKey('students.id'), nullable=False)
    exam=Column(String(100), nullable=False)
    subject=Column(String(100), nullable=False)
    marks=Column(Integer, nullable=False)
    max_marks=Column(Integer, default=100)
    remarks=Column(Text, default='')
    academic_session=Column(String(20), default='2026-27')
    published=Column(Integer, default=0)
    entered_by=Column(Integer, ForeignKey('users.id'), nullable=False)
    student=relationship('Student')


class MediaAsset(Base):
    __tablename__='media_assets'
    id=Column(Integer, primary_key=True)
    title=Column(String(180), nullable=False)
    caption=Column(Text, default='')
    media_type=Column(String(20), nullable=False)  # image or video
    mime_type=Column(String(120), nullable=False)
    filename=Column(String(255), nullable=False)
    data=Column(LargeBinary, nullable=False)
    show_on_home=Column(Integer, default=1)
    created_at=Column(DateTime, default=datetime.utcnow)

class Notice(Base):
    __tablename__='notices'
    id=Column(Integer, primary_key=True)
    title=Column(String(180), nullable=False)
    body=Column(Text, nullable=False)
    target_class=Column(String(20), default='ALL')
    created_by=Column(Integer, ForeignKey('users.id'), nullable=False)
    created_at=Column(DateTime, default=datetime.utcnow)
    author=relationship('User')

class Homework(Base):
    __tablename__='homework'
    id=Column(Integer, primary_key=True)
    class_name=Column(String(20), nullable=False)
    section=Column(String(10), default='A')
    subject=Column(String(100), nullable=False)
    details=Column(Text, nullable=False)
    title=Column(String(180), default='Homework')
    instructions=Column(Text, default='')
    attachment_url=Column(String(500), default='')
    homework_type=Column(String(40), default='Practice')
    due_date=Column(Date, nullable=True)
    created_by=Column(Integer, ForeignKey('users.id'), nullable=False)
    created_at=Column(DateTime, default=datetime.utcnow)
    author=relationship('User')

class SiteContent(Base):
    __tablename__='site_content'
    id=Column(Integer, primary_key=True)
    key=Column(String(80), unique=True, nullable=False)
    value=Column(Text, nullable=False)

class AdmissionEnquiry(Base):
    __tablename__='admission_enquiries'
    id=Column(Integer, primary_key=True)
    parent_name=Column(String(140), nullable=False)
    student_name=Column(String(140), nullable=False)
    applying_class=Column(String(30), nullable=False)
    phone=Column(String(30), nullable=False)
    email=Column(String(180), default='')
    message=Column(Text, default='')
    status=Column(String(30), default='New')
    created_at=Column(DateTime, default=datetime.utcnow)

class SchoolEvent(Base):
    __tablename__='school_events'
    id=Column(Integer, primary_key=True)
    title=Column(String(180), nullable=False)
    details=Column(Text, default='')
    event_date=Column(Date, nullable=False)
    event_type=Column(String(40), default='Event')
    created_by=Column(Integer, ForeignKey('users.id'), nullable=False)
    created_at=Column(DateTime, default=datetime.utcnow)



Base.metadata.create_all(engine)
# Lightweight additive migrations for existing Render demo databases.
def migrate_schema():
    inspector = inspect(engine)
    with engine.begin() as conn:
        homework_cols = {c['name'] for c in inspector.get_columns('homework')}
        for name, ddl in [('title', "VARCHAR(180) DEFAULT 'Homework'"), ('instructions', "TEXT DEFAULT ''"), ('attachment_url', "VARCHAR(500) DEFAULT ''"), ('homework_type', "VARCHAR(40) DEFAULT 'Practice'")]:
            if name not in homework_cols:
                conn.execute(text(f'ALTER TABLE homework ADD COLUMN {name} {ddl}'))
        student_cols = {c['name'] for c in inspector.get_columns('students')}
        if 'active' not in student_cols:
            conn.execute(text('ALTER TABLE students ADD COLUMN active INTEGER DEFAULT 1'))
        user_cols = {c['name'] for c in inspector.get_columns('users')}
        if 'photo_data' not in user_cols:
            conn.execute(text('ALTER TABLE users ADD COLUMN photo_data BYTEA'))
        if 'photo_mime' not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN photo_mime VARCHAR(120) DEFAULT 'image/jpeg'"))
        if 'admission_date' not in student_cols:
            conn.execute(text('ALTER TABLE students ADD COLUMN admission_date DATE'))
        conn.execute(text('UPDATE students SET admission_date = CURRENT_DATE WHERE admission_date IS NULL'))
        result_cols = {c['name'] for c in inspector.get_columns('results')}
        if 'remarks' not in result_cols:
            conn.execute(text("ALTER TABLE results ADD COLUMN remarks TEXT DEFAULT ''"))
        if 'academic_session' not in result_cols:
            conn.execute(text("ALTER TABLE results ADD COLUMN academic_session VARCHAR(20) DEFAULT '2026-27'"))
        if 'published' not in result_cols:
            conn.execute(text('ALTER TABLE results ADD COLUMN published INTEGER DEFAULT 0'))
migrate_schema()
app=FastAPI(title='Gyan Pravah International School – Digital Campus')
app.add_middleware(SessionMiddleware, secret_key=os.getenv('SECRET_KEY','dev-only-change-this-secret'), same_site='lax', https_only=os.getenv('COOKIE_SECURE','false').lower()=='true')
app.mount('/static', StaticFiles(directory='static'), name='static')
templates=Jinja2Templates(directory='templates')

def get_db():
    db=SessionLocal()
    try: yield db
    finally: db.close()

def seed():
    db=SessionLocal()
    try:
        admin_email=os.getenv('ADMIN_EMAIL','admin@gpischandauli.in').lower()
        admin_password=os.getenv('ADMIN_PASSWORD','ChangeMe@2026')
        if not db.query(User).filter_by(email=admin_email).first():
            db.add(User(name='School Administrator',email=admin_email,password_hash=generate_password_hash(admin_password),role='admin',must_change_password=1))
        defaults={
          'school_name':'Gyan Pravah International School',
          'tagline':'Where Knowledge Meets Possibility',
          'about':'Gyan Pravah International School, located in Dharupur, Marui, Saidraja, Chandauli, focuses on academic excellence, moral values, physical fitness and creative self-expression.',
          'principal':'Welcome to Gyan Pravah International School. Our mission is to nurture academic excellence, moral integrity, physical fitness and creative self-expression in every learner.',
          'address':'Dharupur, Marui, Saidraja, Chandauli, Uttar Pradesh - 232110',
          'phone':'+91 7985026585 / +91 7398221174',
          'whatsapp':'917985026585',
          'email':'gyanpravahinternationalschool@gmail.com',
          'hero':'Where Knowledge Meets Possibility',
          'classes':'Nursery to Class XII | Academic Session April–March',
          'school_code':'CHA09665072262',
          'principal_name':'Mrs. Kumkum Tiwari',
          'principal_qualification':'M.A., B.Ed.',
          'campus_area':'7,192.5 sq. m.',
          'classrooms':'30 classrooms · 47 sq. m. each',
          'labs':'6 laboratories · 56 sq. m. each',
          'student_count':'2,500+',
          'educator_count':'95+',
          'admission_session':'2026-27',
          'hero_image':'/static/images/school-campus.png',
          'facilities':'Smart classrooms, science and computer laboratories, central library, sports grounds, CCTV surveillance and GPS-monitored transport.'
        }
        legacy_defaults={'school_name':'Smart Public School','tagline':'Learning Today, Leading Tomorrow','address':'Main Road, Your City, India','phone':'9876543210','email':'info@smartschool.demo','hero':'Building Bright Futures'}
        for k,v in defaults.items():
            obj=db.query(SiteContent).filter_by(key=k).first()
            if not obj:
                db.add(SiteContent(key=k,value=v))
            elif k in legacy_defaults and obj.value==legacy_defaults[k]:
                obj.value=v
        db.commit()
        if os.getenv('SEED_DEMO_USERS','true').lower()=='true' and not db.query(User).filter_by(email='teacher.demo@gpischandauli.in').first():
            t=User(name='Demo Class Teacher',email='teacher.demo@gpischandauli.in',password_hash=generate_password_hash('Teacher@123'),role='teacher',phone='9876500001',assigned_classes='5-A,6-A',must_change_password=1)
            db.add(t); db.commit()
            parent=User(name='Demo Parent',email='parent.demo@gpischandauli.in',password_hash=generate_password_hash('Parent@123'),role='parent',phone='9876500002',must_change_password=1)
            db.add(parent); db.commit()
            st=Student(name='Aarav Sharma',admission_no='GPI-DEMO-1001',class_name='5',section='A',parent_id=parent.id,created_by=t.id,admission_date=date(2026,4,1))
            db.add(st); db.commit()
            db.add(Notice(title='Welcome to Gyan Pravah Digital Campus',body='This is a sample class notice. Your teacher will share class updates here.',target_class='5-A',created_by=t.id))
            db.add(Homework(class_name='5',section='A',subject='English',title='Reading Practice',details='Read the assigned chapter and write five new vocabulary words.',homework_type='Practice',created_by=t.id))
            db.commit()
    finally: db.close()

seed()

def current_user(request:Request, db:Session):
    uid=request.session.get('uid')
    return db.query(User).filter_by(id=uid,active=1).first() if uid else None

def require_role(request, db, roles):
    u=current_user(request,db)
    if not u: raise HTTPException(status_code=401, detail='Please login')
    if u.role not in roles: raise HTTPException(status_code=403, detail='You do not have permission')
    return u

def academic_session_for(day):
    start_year=day.year if day.month>=4 else day.year-1
    return f'{start_year}-{str(start_year+1)[-2:]}'


def class_key(s): return f'{s.class_name}-{s.section}'
def school_working_days(start,end,holidays=None):
    if end < start: return 0
    closed=set(holidays or [])
    return sum(1 for n in range((end-start).days+1) if (start+__import__('datetime').timedelta(days=n)).weekday()!=6 and (start+__import__('datetime').timedelta(days=n)) not in closed)
def attendance_percentage(rows,start,end,holidays=None):
    working=school_working_days(start,end,holidays)
    attended=sum(1 for a in rows if a.status in ['Present','Late'] and start<=a.day<=end)
    return round(attended/working*100,1) if working else 0
def teacher_can(u, cls): return u.role=='admin' or cls in [x.strip() for x in (u.assigned_classes or '').split(',') if x.strip()]
def page(request, name, **ctx):
    return templates.TemplateResponse(name, {'request':request,'user':ctx.pop('user',None),**ctx})
def redirect(url): return RedirectResponse(url,status_code=303)

@app.get('/',response_class=HTMLResponse)
def home(request:Request,db:Session=Depends(get_db)):
    content={x.key:x.value for x in db.query(SiteContent).all()}
    notices=db.query(Notice).filter_by(target_class='ALL').order_by(Notice.created_at.desc()).limit(5).all()
    events=db.query(SchoolEvent).filter(SchoolEvent.event_date>=date.today()).order_by(SchoolEvent.event_date).limit(6).all()
    return page(request,'home.html',content=content,notices=notices,events=events,media=db.query(MediaAsset).filter_by(show_on_home=1).order_by(MediaAsset.created_at.desc()).limit(12).all())

@app.get('/login',response_class=HTMLResponse)
def login_page(request:Request,role:str='admin'):
    role = role if role in ['admin','teacher','parent'] else 'admin'
    return page(request,'login.html',error=None,selected_role=role)

@app.post('/login',response_class=HTMLResponse)
def login(request:Request,email:str=Form(...),password:str=Form(...),role:str=Form('admin'),db:Session=Depends(get_db)):
    u=db.query(User).filter_by(email=email.lower().strip(),active=1).first()
    if not u or not check_password_hash(u.password_hash,password) or u.role != role: return page(request,'login.html',error='Invalid credentials for the selected portal.',selected_role=role)
    request.session.clear(); request.session['uid']=u.id
    if u.must_change_password: return redirect('/change-password')
    return redirect('/dashboard')

@app.get('/logout')
def logout(request:Request): request.session.clear(); return redirect('/')

@app.get('/change-password',response_class=HTMLResponse)
def change_page(request:Request,db:Session=Depends(get_db)):
    u=current_user(request,db)
    if not u: return redirect('/login')
    return page(request,'change_password.html',user=u,error=None)

@app.post('/change-password')
def change_password(request:Request,password:str=Form(...),db:Session=Depends(get_db)):
    u=current_user(request,db)
    if not u: return redirect('/login')
    if len(password)<8: return page(request,'change_password.html',user=u,error='Password must be at least 8 characters')
    u.password_hash=generate_password_hash(password); u.must_change_password=0; db.commit(); return redirect('/dashboard')

@app.get('/dashboard',response_class=HTMLResponse)
def dashboard(request:Request,db:Session=Depends(get_db)):
    u=current_user(request,db)
    if not u: return redirect('/login')
    if u.must_change_password: return redirect('/change-password')
    if u.role=='admin':
        stats={'students':db.query(Student).count(),'teachers':db.query(User).filter_by(role='teacher',active=1).count(),'parents':db.query(User).filter_by(role='parent',active=1).count(),'employees':db.query(Employee).filter_by(active=1).count(),'notices':db.query(Notice).filter_by(target_class='ALL').count(),'enquiries':db.query(AdmissionEnquiry).count(),'events':db.query(SchoolEvent).count()}
        return page(request,'admin.html',user=u,stats=stats,teachers=db.query(User).filter_by(role='teacher').order_by(User.name).all(),content={x.key:x.value for x in db.query(SiteContent).all()},notices=db.query(Notice).filter_by(target_class='ALL').order_by(Notice.created_at.desc()).all(),enquiries=db.query(AdmissionEnquiry).order_by(AdmissionEnquiry.created_at.desc()).limit(50).all(),events=db.query(SchoolEvent).order_by(SchoolEvent.event_date).all(),holidays=db.query(Holiday).order_by(Holiday.holiday_date).all())
    if u.role=='teacher':
        students=[s for s in db.query(Student).filter_by(active=1).all() if teacher_can(u,class_key(s))]
        class_keys=[x.strip() for x in (u.assigned_classes or '').split(',') if x.strip()]
        notices=db.query(Notice).filter(Notice.created_by==u.id, Notice.target_class.in_(class_keys)).order_by(Notice.created_at.desc()).limit(30).all() if class_keys else []
        homework=db.query(Homework).filter(Homework.created_by==u.id).order_by(Homework.created_at.desc()).limit(50).all()
        return page(request,'teacher.html',user=u,students=students,notices=notices,homework=homework,events=db.query(SchoolEvent).filter(SchoolEvent.event_date>=date.today()).order_by(SchoolEvent.event_date).limit(5).all(),today=date.today().isoformat())
    students=db.query(Student).filter_by(parent_id=u.id,active=1).all()
    ids=[s.id for s in students]
    class_keys=list({class_key(s) for s in students})
    notices=db.query(Notice).filter(Notice.target_class=='ALL').order_by(Notice.created_at.desc()).all()
    if class_keys:
        notices += db.query(Notice).filter(Notice.target_class.in_(class_keys)).order_by(Notice.created_at.desc()).all()
    attendance=db.query(Attendance).filter(Attendance.student_id.in_(ids)).order_by(Attendance.day.desc()).all() if ids else []
    holiday_dates=[h.holiday_date for h in db.query(Holiday).filter(Holiday.holiday_date<=date.today()).all()]
    results=db.query(Result).filter(Result.student_id.in_(ids),Result.academic_session==academic_session_for(date.today()),Result.published==1).order_by(Result.exam,Result.subject).all() if ids else []
    homework=db.query(Homework).filter(Homework.class_name.in_([s.class_name for s in students])).order_by(Homework.created_at.desc()).all() if students else []
    today=date.today(); month_records={}; year_records={}
    class_teacher_map={}
    for teacher in db.query(User).filter_by(role='teacher',active=1).all():
        for assigned in [x.strip() for x in (teacher.assigned_classes or '').split(',') if x.strip()]:
            class_teacher_map.setdefault(assigned,[]).append(teacher)
    for s in students:
        rows=[a for a in attendance if a.student_id==s.id]
        session_start=date(today.year if today.month>=4 else today.year-1,4,1)
        session_end=date(session_start.year+1,4,1)
        session_rows=[a for a in rows if session_start<=a.day<session_end]
        admission_start=s.admission_date or session_start
        monthwise=[]
        for offset in range(12):
            m=(4+offset-1)%12+1; y=session_start.year+(1 if m<4 else 0)
            first=date(y,m,1); last=date(y+1,1,1)-date.resolution if m==12 else date(y,m+1,1)-date.resolution
            calc_start=max(first,admission_start)
            if first>today or calc_start>min(last,today): month_pct=0
            else: month_pct=attendance_percentage(rows,calc_start,min(last,today),holiday_dates)
            mr=[a for a in session_rows if a.day.year==y and a.day.month==m]
            monthwise.append({'label':date(y,m,1).strftime('%b'),'percentage':month_pct,'records':len([a for a in mr if a.status in ['Present','Absent','Late']])})
        previous_month=(today.month-1) if today.month>1 else 12
        previous_year=today.year if today.month>1 else today.year-1
        prev_start=date(previous_year,previous_month,1); prev_end=(date(today.year,today.month,1)-date.resolution)
        curr_start=date(today.year,today.month,1)
        calc_session_start=max(session_start,admission_start)
        calc_curr_start=max(curr_start,admission_start)
        calc_prev_start=max(prev_start,admission_start)
        working_days=school_working_days(admission_start,today,holiday_dates) if admission_start<=today else 0
        present_days=sum(1 for a in rows if a.status in ['Present','Late'] and admission_start<=a.day<=today)
        month_records[s.id]={'current':attendance_percentage(rows,calc_curr_start,today,holiday_dates),'previous':attendance_percentage(rows,calc_prev_start,prev_end,holiday_dates),'year':attendance_percentage(rows,calc_session_start,today,holiday_dates),'overall':attendance_percentage(rows,admission_start,today,holiday_dates),'rows':rows,'monthwise':monthwise,'session':academic_session_for(today),'admission_date':admission_start,'working_days':working_days,'present_days':present_days,'holidays':len([h for h in holiday_dates if admission_start<=h<=today])}
    return page(request,'parent.html',user=u,students=students,notices=notices,attendance=attendance,results=results,homework=homework,attendance_summary=month_records,class_teacher_map=class_teacher_map,holidays=db.query(Holiday).filter(Holiday.holiday_date>=today).order_by(Holiday.holiday_date).all(),events=db.query(SchoolEvent).filter(SchoolEvent.event_date>=today).order_by(SchoolEvent.event_date).limit(8).all(),today=today)

@app.post('/admin/holidays')
def add_holiday(request:Request,holiday_date:str=Form(...),title:str=Form(...),details:str=Form(''),db:Session=Depends(get_db)):
    require_role(request,db,['admin'])
    d=date.fromisoformat(holiday_date)
    existing=db.query(Holiday).filter_by(holiday_date=d).first()
    if existing:
        existing.title=title.strip(); existing.details=details.strip()
    else:
        db.add(Holiday(holiday_date=d,title=title.strip(),details=details.strip()))
    db.commit(); return redirect('/dashboard#holidays')

@app.post('/admin/holidays/{hid}/update')
def update_holiday(hid:int,request:Request,holiday_date:str=Form(...),title:str=Form(...),details:str=Form(''),db:Session=Depends(get_db)):
    require_role(request,db,['admin'])
    h=db.query(Holiday).filter_by(id=hid).first()
    if not h: raise HTTPException(404,'Holiday not found')
    d=date.fromisoformat(holiday_date)
    conflict=db.query(Holiday).filter(Holiday.holiday_date==d,Holiday.id!=hid).first()
    if conflict: raise HTTPException(400,'A holiday already exists on this date')
    h.holiday_date=d; h.title=title.strip(); h.details=details.strip(); db.commit(); return redirect('/dashboard#holidays')

@app.post('/admin/holidays/{hid}/delete')
def delete_holiday(hid:int,request:Request,db:Session=Depends(get_db)):
    require_role(request,db,['admin'])
    h=db.query(Holiday).filter_by(id=hid).first()
    if h: db.delete(h); db.commit()
    return redirect('/dashboard#holidays')

@app.post('/teacher/profile/photo')
async def teacher_profile_photo(request:Request,photo:UploadFile=File(...),db:Session=Depends(get_db)):
    u=require_role(request,db,['teacher'])
    if photo.content_type not in ['image/jpeg','image/png','image/webp']: raise HTTPException(400,'Upload a JPG, PNG or WebP photo')
    data=await photo.read()
    if len(data)>4*1024*1024: raise HTTPException(400,'Photo must be 4 MB or smaller')
    u.photo_data=data; u.photo_mime=photo.content_type; db.commit(); return redirect('/dashboard')

@app.get('/profile-photo/{uid}')
def profile_photo(uid:int,db:Session=Depends(get_db)):
    u=db.query(User).filter_by(id=uid).first()
    if not u or not u.photo_data: return Response(status_code=404)
    return Response(content=u.photo_data,media_type=u.photo_mime or 'image/jpeg',headers={'Cache-Control':'private, max-age=300'})

@app.get('/admin/teachers',response_class=HTMLResponse)
def teachers_page(request:Request,db:Session=Depends(get_db)):
    u=current_user(request,db)
    if not u: return redirect('/login')
    if u.role!='admin': raise HTTPException(403)
    return page(request,'teachers.html',user=u,teachers=db.query(User).filter_by(role='teacher').order_by(User.name).all(),message=None)

@app.post('/admin/teachers')
def add_teacher(request:Request,name:str=Form(...),email:str=Form(...),password:str=Form(...),phone:str=Form(''),classes:str=Form(''),db:Session=Depends(get_db)):
    u=require_role(request,db,['admin'])
    email=email.lower().strip()
    if db.query(User).filter_by(email=email).first(): raise HTTPException(400,'Email already exists')
    if len(password)<8: raise HTTPException(400,'Password must be at least 8 characters')
    db.add(User(name=name,email=email,password_hash=generate_password_hash(password),role='teacher',phone=phone,assigned_classes=classes,must_change_password=1)); db.commit(); return redirect('/admin/teachers')

@app.post('/admin/teachers/{tid}/toggle')
def toggle_teacher(tid:int,request:Request,db:Session=Depends(get_db)):
    require_role(request,db,['admin']); t=db.query(User).filter_by(id=tid,role='teacher').first()
    if not t: raise HTTPException(404)
    t.active=0 if t.active else 1; db.commit(); return redirect('/admin/teachers')

@app.post('/admin/teachers/{tid}/update')
def update_teacher(tid:int,request:Request,name:str=Form(...),phone:str=Form(''),classes:str=Form(''),db:Session=Depends(get_db)):
    require_role(request,db,['admin']); t=db.query(User).filter_by(id=tid,role='teacher').first()
    if not t: raise HTTPException(404)
    t.name=name; t.phone=phone; t.assigned_classes=classes; db.commit(); return redirect('/admin/teachers')

@app.post('/admin/teachers/{tid}/reset-password')
def reset_teacher_password(tid:int,request:Request,password:str=Form(...),db:Session=Depends(get_db)):
    require_role(request,db,['admin'])
    t=db.query(User).filter_by(id=tid,role='teacher').first()
    if not t: raise HTTPException(404)
    if len(password)<8: raise HTTPException(400,'Password must be at least 8 characters')
    t.password_hash=generate_password_hash(password); t.must_change_password=1; db.commit(); return redirect('/admin/teachers')

@app.post('/teacher/parents/{pid}/reset-password')
def reset_parent_password(pid:int,request:Request,password:str=Form(...),db:Session=Depends(get_db)):
    u=require_role(request,db,['teacher'])
    p=db.query(User).filter_by(id=pid,role='parent').first()
    if not p: raise HTTPException(404)
    linked=db.query(Student).filter_by(parent_id=p.id,active=1).all()
    if not linked or any(not teacher_can(u,class_key(s)) for s in linked): raise HTTPException(403)
    if len(password)<8: raise HTTPException(400,'Password must be at least 8 characters')
    p.password_hash=generate_password_hash(password); p.must_change_password=1; db.commit(); return redirect('/teacher/students')

@app.get('/admin/employees',response_class=HTMLResponse)
def employees_page(request:Request,db:Session=Depends(get_db)):
    u=current_user(request,db)
    if not u: return redirect('/login')
    if u.role!='admin': raise HTTPException(403)
    return page(request,'employees.html',user=u,employees=db.query(Employee).order_by(Employee.name).all())

@app.post('/admin/employees')
def add_employee(request:Request,name:str=Form(...),designation:str=Form(...),phone:str=Form(''),email:str=Form(''),db:Session=Depends(get_db)):
    require_role(request,db,['admin'])
    db.add(Employee(name=name,designation=designation,phone=phone,email=email)); db.commit(); return redirect('/admin/employees')

@app.post('/admin/employees/{eid}/toggle')
def toggle_employee(eid:int,request:Request,db:Session=Depends(get_db)):
    require_role(request,db,['admin']); e=db.query(Employee).filter_by(id=eid).first()
    if not e: raise HTTPException(404)
    e.active=0 if e.active else 1; db.commit(); return redirect('/admin/employees')

@app.get('/admin/students',response_class=HTMLResponse)
def admin_students(request:Request,db:Session=Depends(get_db)):
    u=current_user(request,db)
    if not u: return redirect('/login')
    if u.role!='admin': raise HTTPException(403)
    return page(request,'students.html',user=u,students=db.query(Student).order_by(Student.class_name,Student.name).all(),teachers=db.query(User).filter_by(role='teacher',active=1).all())



@app.post('/admin/site-content')
def update_site(request:Request,school_name:str=Form(...),tagline:str=Form(...),hero:str=Form(...),about:str=Form(...),principal:str=Form(...),address:str=Form(...),phone:str=Form(...),email:str=Form(...),whatsapp:str=Form(''),principal_name:str=Form(''),principal_qualification:str=Form(''),admission_session:str=Form(''),student_count:str=Form(''),educator_count:str=Form(''),campus_area:str=Form(''),classrooms:str=Form(''),labs:str=Form(''),db:Session=Depends(get_db)):
    require_role(request,db,['admin'])
    values={'school_name':school_name,'tagline':tagline,'hero':hero,'about':about,'principal':principal,'address':address,'phone':phone,'email':email,'whatsapp':whatsapp,'principal_name':principal_name,'principal_qualification':principal_qualification,'admission_session':admission_session,'student_count':student_count,'educator_count':educator_count,'campus_area':campus_area,'classrooms':classrooms,'labs':labs}
    for k,v in values.items():
        obj=db.query(SiteContent).filter_by(key=k).first()
        if obj: obj.value=v
        else: db.add(SiteContent(key=k,value=v))
    db.commit(); return redirect('/dashboard#website')

@app.post('/admin/notices')
def admin_notice(request:Request,title:str=Form(...),body:str=Form(...),db:Session=Depends(get_db)):
    u=require_role(request,db,['admin'])
    db.add(Notice(title=title,body=body,target_class='ALL',created_by=u.id)); db.commit(); return redirect('/dashboard')

@app.get('/teacher/students',response_class=HTMLResponse)
def teacher_students(request:Request,db:Session=Depends(get_db)):
    u=current_user(request,db)
    if not u: return redirect('/login')
    if u.role!='teacher': raise HTTPException(403)
    students=[s for s in db.query(Student).filter_by(active=1).all() if teacher_can(u,class_key(s))]
    return page(request,'teacher_students.html',user=u,students=students,today=date.today().isoformat())

@app.post('/teacher/students')
def create_student(request:Request,student_name:str=Form(...),admission_no:str=Form(...),class_key_value:str=Form(...),parent_name:str=Form(...),parent_email:str=Form(...),parent_phone:str=Form(''),parent_password:str=Form(...),admission_date:str=Form(...),db:Session=Depends(get_db)):
    u=require_role(request,db,['teacher']); cls=class_key_value
    if '-' not in cls: raise HTTPException(400,'Select a valid assigned class')
    class_name,section=cls.split('-',1)
    if not teacher_can(u,cls): raise HTTPException(403,'This class is not assigned to you')
    if len(parent_password)<8: raise HTTPException(400,'Parent password must be at least 8 characters')
    if db.query(Student).filter_by(admission_no=admission_no).first(): raise HTTPException(400,'Admission number already exists')
    email=parent_email.lower().strip()
    parent=db.query(User).filter_by(email=email).first()
    if parent and parent.role!='parent': raise HTTPException(400,'Email already belongs to another account')
    if not parent:
        parent=User(name=parent_name,email=email,password_hash=generate_password_hash(parent_password),role='parent',phone=parent_phone,must_change_password=1); db.add(parent); db.commit()
    db.add(Student(name=student_name,admission_no=admission_no,class_name=class_name,section=section,parent_id=parent.id,created_by=u.id,admission_date=date.fromisoformat(admission_date))); db.commit(); return redirect('/teacher/students')

@app.post('/teacher/students/{sid}/admission-date')
def update_student_admission_date(sid:int,request:Request,admission_date:str=Form(...),db:Session=Depends(get_db)):
    u=require_role(request,db,['teacher']); st=db.query(Student).filter_by(id=sid,active=1).first()
    if not st or not teacher_can(u,class_key(st)): raise HTTPException(403)
    d=date.fromisoformat(admission_date)
    if d>date.today(): raise HTTPException(400,'Admission date cannot be in the future')
    st.admission_date=d; db.commit(); return redirect('/teacher/students')

@app.post('/teacher/students/{sid}/deactivate-parent')
def deactivate_parent(sid:int,request:Request,db:Session=Depends(get_db)):
    u=require_role(request,db,['teacher']); s=db.query(Student).filter_by(id=sid).first()
    if not s or not teacher_can(u,class_key(s)): raise HTTPException(403)
    # Deactivate parent only when no other active student is linked.
    s.active=0
    siblings=db.query(Student).filter(Student.parent_id==s.parent_id,Student.id!=s.id,Student.active==1).count()
    if siblings==0: s.parent.active=0
    db.commit(); return redirect('/teacher/students')

@app.post('/teacher/attendance/register')
async def save_attendance_register(request:Request,db:Session=Depends(get_db)):
    u=require_role(request,db,['teacher'])
    form=await request.form(); chosen=str(form.get('class_key_value','')); day_value=str(form.get('day',''))
    if not teacher_can(u,chosen) or '-' not in chosen: raise HTTPException(403)
    d=date.fromisoformat(day_value)
    if d>date.today(): raise HTTPException(400,'Future attendance cannot be marked')
    cn,sec=chosen.split('-',1)
    students=db.query(Student).filter_by(class_name=cn,section=sec,active=1).filter((Student.admission_date==None)|(Student.admission_date<=d)).order_by(Student.name).all()
    for st in students:
        status=str(form.get(f'status_{st.id}',''))
        if status not in ['Present','Absent','Late','Leave']: raise HTTPException(400,f'Missing/invalid status for {st.name}')
        row=db.query(Attendance).filter_by(student_id=st.id,day=d).first()
        if row: row.status=status; row.marked_by=u.id
        else: db.add(Attendance(student_id=st.id,day=d,status=status,marked_by=u.id))
    db.commit()
    return redirect('/teacher/attendance?class_key='+quote(chosen)+'&month='+d.strftime('%Y-%m')+'&day='+d.isoformat())

@app.post('/teacher/attendance')
def mark_attendance(request:Request,student_id:int=Form(...),day:str=Form(...),status:str=Form(...),class_key_value:str=Form(''),db:Session=Depends(get_db)):
    u=require_role(request,db,['teacher']); s=db.query(Student).filter_by(id=student_id).first()
    if not s or not teacher_can(u,class_key(s)): raise HTTPException(403)
    if status not in ['Present','Absent','Late','Leave']: raise HTTPException(400)
    d=date.fromisoformat(day)
    if d>date.today() or (s.admission_date and d<s.admission_date): raise HTTPException(400,'Attendance date must be on or after admission date and not in the future')
    a=db.query(Attendance).filter_by(student_id=s.id,day=d).first()
    if a: a.status=status; a.marked_by=u.id
    else: db.add(Attendance(student_id=s.id,day=d,status=status,marked_by=u.id))
    db.commit(); selected=class_key_value if class_key_value==class_key(s) else class_key(s); return redirect('/teacher/attendance?class_key='+quote(selected)+'&month='+d.strftime('%Y-%m'))

@app.post('/teacher/results')
def add_result(request:Request,student_id:int=Form(...),exam:str=Form(...),subject:str=Form(...),marks:int=Form(...),max_marks:int=Form(100),remarks:str=Form(''),class_key_value:str=Form(''),db:Session=Depends(get_db)):
    u=require_role(request,db,['teacher']); s=db.query(Student).filter_by(id=student_id).first()
    if not s or not teacher_can(u,class_key(s)): raise HTTPException(403)
    if exam not in ['Periodic Test','Final Exam']: raise HTTPException(400,'Choose Periodic Test or Final Exam')
    if marks<0 or max_marks<=0 or marks>max_marks: raise HTTPException(400,'Invalid marks')
    session_name=academic_session_for(date.today())
    result=db.query(Result).filter_by(student_id=s.id,exam=exam,subject=subject.strip(),academic_session=session_name).first()
    if result:
        result.marks=marks; result.max_marks=max_marks; result.remarks=remarks; result.entered_by=u.id; result.published=0
    else:
        db.add(Result(student_id=s.id,exam=exam,subject=subject.strip(),marks=marks,max_marks=max_marks,remarks=remarks,entered_by=u.id,academic_session=session_name,published=0))
    db.commit(); selected=class_key_value if class_key_value==class_key(s) else class_key(s); return redirect('/teacher/results?class_key='+quote(selected))

@app.post('/teacher/results/publish')
def publish_results(request:Request,class_key_value:str=Form(...),exam:str=Form(...),db:Session=Depends(get_db)):
    u=require_role(request,db,['teacher'])
    if exam not in ['Periodic Test','Final Exam'] or not teacher_can(u,class_key_value) or '-' not in class_key_value: raise HTTPException(403)
    cn,sec=class_key_value.split('-',1); ids=[x.id for x in db.query(Student).filter_by(class_name=cn,section=sec,active=1).all()]
    rows=db.query(Result).filter(Result.student_id.in_(ids),Result.exam==exam,Result.academic_session==academic_session_for(date.today())).all() if ids else []
    if not rows: raise HTTPException(400,'No marks available to publish')
    for row in rows: row.published=1
    db.commit(); return redirect('/teacher/results?class_key='+quote(class_key_value))

@app.post('/teacher/results/unpublish')
def unpublish_results(request:Request,class_key_value:str=Form(...),exam:str=Form(...),db:Session=Depends(get_db)):
    u=require_role(request,db,['teacher'])
    if exam not in ['Periodic Test','Final Exam'] or not teacher_can(u,class_key_value) or '-' not in class_key_value: raise HTTPException(403)
    cn,sec=class_key_value.split('-',1); ids=[x.id for x in db.query(Student).filter_by(class_name=cn,section=sec,active=1).all()]
    rows=db.query(Result).filter(Result.student_id.in_(ids),Result.exam==exam,Result.academic_session==academic_session_for(date.today())).all() if ids else []
    for row in rows: row.published=0
    db.commit(); return redirect('/teacher/results?class_key='+quote(class_key_value))

@app.post('/teacher/notices')
def teacher_notice(request:Request,title:str=Form(...),body:str=Form(...),target_class:str=Form(...),db:Session=Depends(get_db)):
    u=require_role(request,db,['teacher'])
    if not teacher_can(u,target_class): raise HTTPException(403)
    db.add(Notice(title=title,body=body,target_class=target_class,created_by=u.id)); db.commit(); return redirect('/dashboard')

@app.post('/teacher/homework')
def add_homework(request:Request,class_key:str=Form(...),subject:str=Form(...),details:str=Form(...),due_date:str=Form(''),title:str=Form('Homework'),instructions:str=Form(''),attachment_url:str=Form(''),homework_type:str=Form('Practice'),db:Session=Depends(get_db)):
    u=require_role(request,db,['teacher']); cls=class_key
    if '-' not in cls: raise HTTPException(400,'Invalid class')
    class_name,section=cls.split('-',1)
    if not teacher_can(u,cls): raise HTTPException(403)
    if homework_type not in ['Practice','Assignment','Project','Reading','Revision']: raise HTTPException(400,'Invalid homework type')
    db.add(Homework(class_name=class_name,section=section,subject=subject,details=details,title=title,instructions=instructions,attachment_url=attachment_url,homework_type=homework_type,due_date=date.fromisoformat(due_date) if due_date else None,created_by=u.id)); db.commit(); return redirect('/dashboard')


@app.post('/notices/{nid}/delete')
def delete_notice(nid:int,request:Request,db:Session=Depends(get_db)):
    u=require_role(request,db,['admin','teacher'])
    n=db.query(Notice).filter_by(id=nid).first()
    if not n: raise HTTPException(404)
    if u.role=='admin':
        if n.target_class!='ALL': raise HTTPException(403)
    else:
        if n.created_by!=u.id or not teacher_can(u,n.target_class): raise HTTPException(403)
    db.delete(n); db.commit(); return redirect('/dashboard')

@app.post('/homework/{hid}/delete')
def delete_homework(hid:int,request:Request,db:Session=Depends(get_db)):
    u=require_role(request,db,['teacher'])
    h=db.query(Homework).filter_by(id=hid,created_by=u.id).first()
    if not h or not teacher_can(u,f'{h.class_name}-{h.section}'): raise HTTPException(404)
    db.delete(h); db.commit(); return redirect('/dashboard')


@app.post('/homework/{hid}/update')
def update_homework(hid:int,request:Request,title:str=Form(...),subject:str=Form(...),details:str=Form(...),instructions:str=Form(''),due_date:str=Form(''),attachment_url:str=Form(''),homework_type:str=Form('Practice'),db:Session=Depends(get_db)):
    u=require_role(request,db,['teacher'])
    h=db.query(Homework).filter_by(id=hid,created_by=u.id).first()
    if not h or not teacher_can(u,f'{h.class_name}-{h.section}'): raise HTTPException(404)
    if homework_type not in ['Practice','Assignment','Project','Reading','Revision']: raise HTTPException(400,'Invalid homework type')
    h.title=title; h.subject=subject; h.details=details; h.instructions=instructions; h.due_date=date.fromisoformat(due_date) if due_date else None; h.attachment_url=attachment_url; h.homework_type=homework_type
    db.commit(); return redirect('/dashboard')

@app.get('/teacher/attendance',response_class=HTMLResponse)
def attendance_page(request:Request,class_key:str='',month:str='',day:str='',db:Session=Depends(get_db)):
    u=current_user(request,db)
    if not u: return redirect('/login')
    if u.role!='teacher': raise HTTPException(403)
    allowed=[x.strip() for x in (u.assigned_classes or '').split(',') if x.strip()]
    chosen=class_key if class_key in allowed else (allowed[0] if allowed else '')
    try: year,mon=map(int,month.split('-')) if month else (date.today().year,date.today().month)
    except Exception: year,mon=date.today().year,date.today().month
    if not 1<=mon<=12: year,mon=date.today().year,date.today().month
    students=[]
    if chosen:
        cn,sec=chosen.split('-',1)
        students=db.query(Student).filter_by(class_name=cn,section=sec,active=1).order_by(Student.name).all()
    start=date(year,mon,1); end=date(year+1,1,1) if mon==12 else date(year,mon+1,1)
    holiday_dates=[h.holiday_date for h in db.query(Holiday).filter(Holiday.holiday_date<=date.today()).all()]
    rows=db.query(Attendance).filter(Attendance.day>=start,Attendance.day<end).all()
    previous_start=date(year,mon-1,1) if mon>1 else date(year-1,12,1)
    previous_end=start
    previous_rows=db.query(Attendance).filter(Attendance.day>=previous_start,Attendance.day<previous_end).all()
    academic_start=date(year if mon>=4 else year-1,4,1)
    academic_end=date(academic_start.year+1,4,1)
    annual_rows=db.query(Attendance).filter(Attendance.day>=academic_start,Attendance.day<academic_end).all()
    rowmap={(a.student_id,a.day):a.status for a in rows}
    summaries=[]
    for st in students:
        sr=[a for a in rows if a.student_id==st.id]
        eligible=[a for a in sr if a.status in ['Present','Absent','Late']]
        month_end=min(end-date.resolution,date.today()) if (year,mon)==(date.today().year,date.today().month) else end-date.resolution
        admission_start=st.admission_date or academic_start
        pct=attendance_percentage(sr,max(start,admission_start),month_end,holiday_dates)
        annual=[a for a in annual_rows if a.student_id==st.id and a.status in ['Present','Absent','Late']]
        annual_end=min(academic_end-date.resolution,date.today())
        annual_pct=attendance_percentage(annual,max(academic_start,admission_start),annual_end,holiday_dates)
        previous=[a for a in previous_rows if a.student_id==st.id and a.status in ['Present','Absent','Late']]
        previous_pct=attendance_percentage(previous,max(previous_start,admission_start),previous_end-date.resolution,holiday_dates)
        summaries.append({'student':st,'percentage':pct,'records':len(eligible),'previous_percentage':previous_pct,'previous_records':len(previous),'annual_percentage':annual_pct,'annual_records':len(annual)})
    selected_day=day if day and day.startswith(f'{year:04d}-{mon:02d}') else (date.today().isoformat() if (year,mon)==(date.today().year,date.today().month) else date(year,mon,1).isoformat())
    selected_date=date.fromisoformat(selected_day)
    register_students=[st for st in students if not st.admission_date or st.admission_date<=selected_date]
    return page(request,'attendance.html',user=u,classes=allowed,chosen=chosen,students=students,register_students=register_students,year=year,month=mon,month_value=f'{year:04d}-{mon:02d}',rowmap=rowmap,summaries=summaries,academic_session=academic_session_for(date(year,mon,1)),today=date.today().isoformat(),attendance_day=selected_day,day_status={st.id:rowmap.get((st.id,selected_date),'Unmarked') for st in register_students})

@app.get('/teacher/results',response_class=HTMLResponse)
def results_page(request:Request,class_key:str='',db:Session=Depends(get_db)):
    u=current_user(request,db)
    if not u: return redirect('/login')
    if u.role!='teacher': raise HTTPException(403)
    allowed=[x.strip() for x in (u.assigned_classes or '').split(',') if x.strip()]
    chosen=class_key if class_key in allowed else (allowed[0] if allowed else '')
    students=[]; results=[]
    if chosen:
        cn,sec=chosen.split('-',1)
        students=db.query(Student).filter_by(class_name=cn,section=sec,active=1).order_by(Student.name).all()
        ids=[x.id for x in students]
        results=db.query(Result).filter(Result.student_id.in_(ids),Result.academic_session==academic_session_for(date.today())).order_by(Result.exam,Result.subject).all() if ids else []
    published_exams={e: bool([r for r in results if r.exam==e] and all(r.published for r in results if r.exam==e)) for e in ['Periodic Test','Final Exam']}
    return page(request,'results.html',user=u,classes=allowed,chosen=chosen,students=students,results=results,published_exams=published_exams)

@app.post('/admission-enquiry')
def admission_enquiry(request:Request,parent_name:str=Form(...),student_name:str=Form(...),applying_class:str=Form(...),phone:str=Form(...),email:str=Form(''),message:str=Form(''),db:Session=Depends(get_db)):
    if len(phone.strip())<8: raise HTTPException(400,'Please enter a valid phone number')
    db.add(AdmissionEnquiry(parent_name=parent_name.strip(),student_name=student_name.strip(),applying_class=applying_class,phone=phone.strip(),email=email.strip(),message=message.strip()))
    db.commit()
    return redirect('/?enquiry=received#admission')

@app.get('/admin/enquiries',response_class=HTMLResponse)
def admin_enquiries(request:Request,db:Session=Depends(get_db)):
    u=current_user(request,db)
    if not u: return redirect('/login')
    if u.role!='admin': raise HTTPException(403)
    return page(request,'enquiries.html',user=u,enquiries=db.query(AdmissionEnquiry).order_by(AdmissionEnquiry.created_at.desc()).all())

@app.post('/admin/enquiries/{eid}/status')
def update_enquiry_status(eid:int,request:Request,status:str=Form(...),db:Session=Depends(get_db)):
    require_role(request,db,['admin'])
    if status not in ['New','Contacted','Visited','Admitted','Closed']: raise HTTPException(400)
    e=db.query(AdmissionEnquiry).filter_by(id=eid).first()
    if not e: raise HTTPException(404)
    e.status=status; db.commit(); return redirect('/admin/enquiries')

@app.post('/admin/events')
def add_event(request:Request,title:str=Form(...),details:str=Form(''),event_date:str=Form(...),event_type:str=Form('Event'),db:Session=Depends(get_db)):
    u=require_role(request,db,['admin'])
    db.add(SchoolEvent(title=title,details=details,event_date=date.fromisoformat(event_date),event_type=event_type,created_by=u.id)); db.commit(); return redirect('/dashboard#events')

@app.post('/admin/events/{eid}/delete')
def delete_event(eid:int,request:Request,db:Session=Depends(get_db)):
    require_role(request,db,['admin'])
    e=db.query(SchoolEvent).filter_by(id=eid).first()
    if not e: raise HTTPException(404)
    db.delete(e); db.commit(); return redirect('/dashboard#events')

@app.post('/admin/media/upload')
async def upload_media(request:Request,title:str=Form(...),caption:str=Form(''),media_type:str=Form(...),file:UploadFile=File(...),show_on_home:int=Form(1),db:Session=Depends(get_db)):
    require_role(request,db,['admin'])
    allowed={'image':{'image/jpeg','image/png','image/webp','image/gif'},'video':{'video/mp4','video/webm','video/quicktime'}}
    if media_type not in allowed or file.content_type not in allowed[media_type]: raise HTTPException(400,'Unsupported media format')
    data=await file.read()
    if not data or len(data)>30*1024*1024: raise HTTPException(400,'File must be under 30 MB')
    db.add(MediaAsset(title=title,caption=caption,media_type=media_type,mime_type=file.content_type,filename=file.filename or 'upload',data=data,show_on_home=1 if show_on_home else 0)); db.commit()
    return redirect('/admin/media')

@app.get('/admin/media',response_class=HTMLResponse)
def admin_media(request:Request,db:Session=Depends(get_db)):
    u=require_role(request,db,['admin']); assets=db.query(MediaAsset).order_by(MediaAsset.created_at.desc()).all()
    return page(request,'media_admin.html',user=u,assets=assets)

@app.get('/media/{mid}')
def media_file(mid:int,db:Session=Depends(get_db)):
    m=db.query(MediaAsset).filter_by(id=mid).first()
    if not m: raise HTTPException(404)
    return Response(content=m.data,media_type=m.mime_type,headers={'Cache-Control':'public, max-age=3600'})

@app.post('/admin/media/{mid}/toggle')
def toggle_media(mid:int,request:Request,db:Session=Depends(get_db)):
    require_role(request,db,['admin']); m=db.query(MediaAsset).filter_by(id=mid).first()
    if not m: raise HTTPException(404)
    m.show_on_home=0 if m.show_on_home else 1; db.commit(); return redirect('/admin/media')

@app.post('/admin/media/{mid}/delete')
def delete_media(mid:int,request:Request,db:Session=Depends(get_db)):
    require_role(request,db,['admin']); m=db.query(MediaAsset).filter_by(id=mid).first()
    if not m: raise HTTPException(404)
    db.delete(m); db.commit(); return redirect('/admin/media')

@app.get('/gallery',response_class=HTMLResponse)
def public_gallery(request:Request,db:Session=Depends(get_db)):
    assets=db.query(MediaAsset).order_by(MediaAsset.created_at.desc()).all()
    return page(request,'gallery.html',assets=assets)

@app.get('/public-disclosure',response_class=HTMLResponse)
def public_disclosure(request:Request,db:Session=Depends(get_db)):
    content={x.key:x.value for x in db.query(SiteContent).all()}
    return page(request,'disclosure.html',content=content)







@app.get('/health')
def health(): return {'status':'ok','app':'SmartSchool'}
