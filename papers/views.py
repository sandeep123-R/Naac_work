from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db import connection
import json
from xhtml2pdf import pisa
import datetime
from django.template.loader import get_template
from django.http import HttpResponse
import os
import json
import uuid
from django.conf import settings

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
# --- HELPER: Updates 'last_seen' ---
# FIXED: Changed 'WHERE email' to 'WHERE user_id'



# Define the folder path
DATA_DIR = os.path.join(settings.BASE_DIR, 'paper_data')

# Create the folder if it doesn't exist
if not os.path.exists(DATA_DIR):
    os.makedirs(DATA_DIR)
def update_activity(login_id):
    with connection.cursor() as cursor:
        cursor.execute("UPDATE users SET last_seen = NOW() WHERE user_id = %s", [login_id])
# ================= 1. LOGIN VIEW (SECURED) =================
def login_view(request):
    if 'user_login_id' in request.session:
        # If already logged in, we might need logic to redirect based on existing role
        # For simplicity, we redirect to landing, but a better app would check session['role']
        return redirect('landing')

    if request.method == 'POST':
        user_id = request.POST.get('user_id')
        password = request.POST.get('password')
        role = request.POST.get('role')

        with connection.cursor() as cursor:
            # Fetch user details
            cursor.execute(
                "SELECT id, user_id, full_name, designation, department FROM users WHERE user_id = %s AND password = %s", 
                [user_id, password]
            )
            user = cursor.fetchone()

            if user:
                db_id = user[0]
                u_id = user[1]
                u_name = user[2]
                u_designation = user[3]
                u_dept = user[4]

                # --- 1. ADMIN (PRINCIPAL) LOGIN ---
                if role == 'admin':
                    # Strict Check: Must contain 'Principal' or specific Admin ID
                    if "Principal" not in u_designation and "PRINCIPAL" not in u_designation:
                         messages.error(request, "Access Denied: You are not authorized as Administrator.")
                         return redirect('login')
                    
                    # Success
                    request.session['user_login_id'] = u_id
                    request.session['role'] = 'admin'
                    return redirect('admin_dashboard')

                # --- 2. HOD LOGIN ---
                elif role == 'hod':
                    if "HoD" not in u_designation and "HOD" not in u_designation:
                        messages.error(request, "Access Denied: You are not authorized as HOD.")
                        return redirect('login')
                    
                    request.session['user_login_id'] = u_id
                    request.session['role'] = 'hod'
                    return redirect('hod_dashboard')

                # --- 3. FACULTY LOGIN ---
                else:
                    request.session['user_login_id'] = u_id
                    request.session['role'] = 'faculty'
                    return redirect('landing')

            else:
                messages.error(request, "Invalid Credentials")
                return redirect('login')

    return render(request, 'login.html')
# ================= 2. LANDING / PROFILE VIEW =================


def landing_view(request):
    # --- 1. AUTHENTICATION ---
    user_id_session = request.session.get('user_login_id')
    if not user_id_session:
        return redirect('login')
    
    current_login_id = str(user_id_session).strip() # e.g. "2008"

    # --- 2. FIND ALL VALID IDs FOR THIS USER ---
    # We need to find the System ID (e.g. 8) that matches Login ID (e.g. 2008)
    valid_ids = {current_login_id} 

    with connection.cursor() as cursor:
        # Fetch the internal 'id' from the database
        cursor.execute("SELECT id, full_name, user_id, mobile, designation, department FROM users WHERE user_id = %s", [current_login_id])
        user_row = cursor.fetchone()
        
        if not user_row:
             return redirect('logout')
        
        # Add the System ID (e.g. "8") to our search list
        if user_row[0]:
            valid_ids.add(str(user_row[0]).strip())

        # Setup Profile Data
        profile = {
            'name': user_row[1],
            'id': user_row[2],
            'mobile': user_row[3],
            'designation': user_row[4],
            'department': user_row[5]
        }

    # ==========================================
    #    FETCH PAPERS USING "BRIDGE" LOGIC
    # ==========================================
    final_list = []
    
    # Create SQL placeholder string: "%s, %s"
    id_placeholders = ', '.join(['%s'] * len(valid_ids))
    id_params = list(valid_ids)

    with connection.cursor() as cursor:
        # --- SOURCE A: General Papers (Database) ---
        # Checks if paper belongs to "2008" OR "8"
        query_a = f"""
            SELECT id, course_code, created_at 
            FROM course_history 
            WHERE user_email IN ({id_placeholders}) 
        """
        cursor.execute(query_a, id_params)
        general_rows = cursor.fetchall()

        for row in general_rows:
            final_list.append([
                row[0],          # 0: ID
                row[1],          # 1: Title
                row[2],          # 2: Date
                'general',       # 3: Type
                0,               # 4: is_uploaded
                ''               # 5: pdf_file
            ])

        # --- SOURCE B: Maths Papers (Database) ---
        query_b = f"""
            SELECT id, title, date, pdf_file 
            FROM maths_papers 
            WHERE user_id IN ({id_placeholders})
        """
        cursor.execute(query_b, id_params)
        maths_rows = cursor.fetchall()

        for row in maths_rows:
            final_list.append([
                row[0],          # 0: ID
                row[1],          # 1: Title
                row[2],          # 2: Date
                'uploaded',      # 3: Type
                1,               # 4: is_uploaded
                row[3]           # 5: pdf_file
            ])

    # --- SOURCE C: Mid Papers (JSON Files) ---
    if os.path.exists(DATA_DIR):
        for filename in os.listdir(DATA_DIR):
            if filename.endswith('.json'):
                try:
                    filepath = os.path.join(DATA_DIR, filename)
                    with open(filepath, 'r') as f:
                        data = json.load(f)
                        
                        # Check against ALL valid IDs
                        file_uid = str(data.get('user_id', '')).strip()
                        file_login = str(data.get('login_id', '')).strip()
                        
                        # If file ID matches "2008" OR "8", show it
                        if file_uid in valid_ids or file_login in valid_ids:
                            
                            # Construct Title
                            course = data.get('course_title', 'Mid Paper')
                            set_no = data.get('set_no', '1')
                            display_title = f"{course} (Mid Set {set_no})"

                            try:
                                date_obj = datetime.datetime.strptime(data.get('date_created', ''), "%Y-%m-%d %H:%M:%S")
                            except:
                                date_obj = datetime.datetime.now()

                            final_list.append([
                                data.get('id', 0),  
                                display_title,      
                                date_obj,           
                                'mid',              
                                0,                  
                                ''                  
                            ])
                except Exception:
                    continue

    # --- 4. SORT & RENDER ---
    # Sort by Date (Newest first)
    final_list.sort(key=lambda x: x[2], reverse=True)

    context = {
        'profile': profile,
        'paper_count': len(final_list),
        'papers': final_list
    }
    
    return render(request, 'landing.html', context)


# ================= 3. CREATE PAPER =================
def create_paper_view(request):
    if 'user_login_id' not in request.session:
        return redirect('login')
    
    current_id = request.session['user_login_id']
    update_activity(current_id)

    if request.method == "POST":
        data = request.POST.dict()
        course_code = data.get('course_code', 'UNKNOWN')
        json_data = json.dumps(data) 

        with connection.cursor() as cursor:
            # Storing 'current_id' (e.g. 2001) in the history table
            cursor.execute(
                "INSERT INTO course_history (user_email, course_code, paper_data) VALUES (%s, %s, %s)",
                [current_id, course_code, json_data]
            )
        return render(request, 'pdf_template.html', {'data': data})

    return render(request, 'index.html')

# ================= 4. DASHBOARD (ADMIN VIEW) =================
def dashboard_view(request):
    if 'user_login_id' not in request.session:
        return redirect('login')
    
    current_id = request.session['user_login_id']
    update_activity(current_id)

    with connection.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM course_history")
        total_system_papers = cursor.fetchone()[0]

        # FIXED: Changed 'u.email' to 'u.user_id'
        cursor.execute("""
            SELECT u.full_name, u.user_id, u.last_seen,
            TIMESTAMPDIFF(MINUTE, u.last_seen, NOW()) as mins_ago,
            COUNT(h.id) as total_papers
            FROM users u
            LEFT JOIN course_history h ON u.user_id = h.user_email
            GROUP BY u.id, u.full_name, u.user_id, u.last_seen
            ORDER BY u.last_seen DESC
        """)
        all_users_raw = cursor.fetchall()

        online_count = 0
        user_list = []
        for u in all_users_raw:
            mins = u[3] if u[3] is not None else 9999
            if mins < 0: mins = 0
            
            status = "Offline"
            if mins < 1:
                online_count += 1
                status = "Online"
            
            user_list.append({
                'name': u[0],
                'email': u[1], # displaying ID as "email" in dashboard for now
                'last_seen': u[2],
                'mins_ago': mins,
                'paper_count': u[4],
                'status': status
            })

        # FIXED: Changed 'u.email' to 'u.user_id'
        cursor.execute("""
            SELECT u.full_name, h.course_code, h.created_at, h.id, h.paper_data 
            FROM course_history h
            JOIN users u ON h.user_email = u.user_id
            ORDER BY h.created_at DESC
        """)
        recent_papers = cursor.fetchall()

    context = {
        'total_papers': total_system_papers,
        'online_now': online_count,
        'user_list': user_list,
        'recent_papers': recent_papers,
        'current_user': request.session.get('user_name', current_id)
    }
    return render(request, 'dashboard.html', context)

# ================= 5. VIEW PAPER & LOGOUT =================
def view_paper(request, paper_id):
    if 'user_login_id' not in request.session:
        return redirect('login')

    # --- CHECK 1: FILES SYSTEM (Contains MID Papers AND BBA SEM Papers) ---
    filepath = os.path.join(DATA_DIR, f"{paper_id}.json")
    
    if os.path.exists(filepath):
        with open(filepath, 'r') as f:
            data = json.load(f)

        # === LOGIC FOR BBA (SEMESTER FORMAT) ===
        # Even though this is a file, we treat it as a SEMESTER paper
        if data.get('paper_type') == 'BBA_SEM':
            # This template looks like the Final Semester Paper (with 11 questions)
            return render(request, 'bba_template.html', {'data': data, 'paper_id': paper_id})
        
        # === LOGIC FOR STANDARD MID EXAMS ===
        # If it's not BBA, it defaults to the standard Mid Paper format
        return render(request, 'mid_paper_pdf.html', {'data': data})

    # --- CHECK 2: DATABASE (Standard Semester Papers) ---
    with connection.cursor() as cursor:
        cursor.execute("SELECT paper_data FROM course_history WHERE id = %s", [paper_id])
        row = cursor.fetchone()
    
    if row and row[0]:
        saved_data = json.loads(row[0])
        return render(request, 'pdf_template.html', {'data': saved_data})
    
    messages.error(request, "Paper not found.")
    return redirect('landing')
def edit_paper_view(request, paper_id):
    # 1. Security Check
    if 'user_login_id' not in request.session:
        return redirect('login')

    current_id = request.session['user_login_id']

    # 2. IF USER CLICKS "GENERATE" (SAVE CHANGES)
    if request.method == "POST":
        data = request.POST.dict()
        course_code = data.get('course_code', 'UNKNOWN')
        json_data = json.dumps(data) 

        with connection.cursor() as cursor:
            # --- THE MAGIC PART: UPDATE INSTEAD OF INSERT ---
            cursor.execute("""
                UPDATE course_history 
                SET course_code = %s, paper_data = %s, created_at = NOW() 
                WHERE id = %s AND user_email = %s
            """, [course_code, json_data, paper_id, current_id])
            
        return render(request, 'pdf_template.html', {'data': data})

    # 3. IF USER JUST CLICKED "EDIT" (LOAD FORM)
    with connection.cursor() as cursor:
        cursor.execute("SELECT paper_data FROM course_history WHERE id = %s", [paper_id])
        row = cursor.fetchone()
    
    if row:
        saved_data = json.loads(row[0])
        # We pass 'editing_mode': True so the template knows to change the URL
        return render(request, 'index.html', {'data': saved_data, 'editing_mode': True, 'paper_id': paper_id})
    else:
        return redirect('landing')
    



def profile_view(request):
    return render(request, 'profile.html')



def generate_mid_paper(request):
    # 1. Security Check: Redirect to login if session is missing
    if 'user_login_id' not in request.session:
        return redirect('login')
    
    # 2. Get the current User ID from the session
    current_id = request.session['user_login_id']
    set_no = request.GET.get('set', '1') 

    if request.method == 'POST':
        # 3. Capture all data from the form
        # This includes 'assessment_name' that you typed in the input box
        paper_data = request.POST.dict()

        # 4. Add System Info (ID, Date, Set Name)
        unique_id = str(uuid.uuid4())
        paper_data['id'] = unique_id
        paper_data['set_no'] = set_no
        
        # Date fix
        paper_data['date_created'] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # --- FIX: Removed the line that was overwriting your assessment name ---
        # The code now uses the 'assessment_name' from paper_data (what you typed)
        
        # --- IMPORTANT UPDATE: Save the User ID ---
        # This tags the paper with the faculty member who created it
        paper_data['user_id'] = current_id 

        # 5. Save to File
        filename = f"{unique_id}.json"
        filepath = os.path.join(DATA_DIR, filename)

        with open(filepath, 'w') as f:
            json.dump(paper_data, f, indent=4)

        # 6. Redirect to the PDF View immediately
        return redirect('view_paper', paper_id=unique_id)

    # Ensure this points to 'mid_paper_form.html'
    return render(request, 'mid_paper_form.html', {'set_no': set_no})
def logout_view(request):
    request.session.flush()
    return redirect('login')


# ---------------------------------------------------
# 1. HOD DASHBOARD: Lists Faculty & Their Specific Papers
# ---------------------------------------------------
def hod_dashboard(request):
    if 'user_login_id' not in request.session:
        return redirect('login')
    
    current_id = request.session['user_login_id']
    
    with connection.cursor() as cursor:
        # A. Identify the HOD and their Department
        cursor.execute("""
            SELECT full_name, department, designation 
            FROM users WHERE user_id = %s
        """, [current_id])
        hod_row = cursor.fetchone()
        
        if not hod_row: return redirect('login')
        
        hod_name, hod_dept, hod_desig = hod_row

        # B. Find Faculty ONLY in that specific Department
        cursor.execute("""
            SELECT user_id, full_name, designation, mobile 
            FROM users 
            WHERE TRIM(department) = TRIM(%s)
            ORDER BY user_id ASC
        """, [hod_dept])
        faculty_rows = cursor.fetchall()

    department_data = []
    
    for faculty in faculty_rows:
        # 1. Get Faculty's Login ID (e.g. "2001")
        fac_login_id = str(faculty[0]).strip()
        
        # 2. Need to find their System ID too! (Missing in your code)
        valid_fac_ids = {fac_login_id}
        
        # Quick query to get system ID for this specific faculty member
        with connection.cursor() as cursor:
            cursor.execute("SELECT id FROM users WHERE user_id = %s", [fac_login_id])
            sys_row = cursor.fetchone()
            if sys_row:
                valid_fac_ids.add(str(sys_row[0]).strip())

        # 3. Fetch papers using BOTH IDs
        id_placeholders = ', '.join(['%s'] * len(valid_fac_ids))
        id_params = list(valid_fac_ids)
        
        with connection.cursor() as cursor:
             # Fixed Query using IN (...)
            query = f"""
                SELECT id, course_title, course_code, created_at, paper_data 
                FROM course_history 
                WHERE user_email IN ({id_placeholders}) 
                ORDER BY created_at DESC
            """
            cursor.execute(query, id_params)
            raw_papers = cursor.fetchall()
        processed_papers = []
        for p in raw_papers:
            p_id = p[0]   # This is the Unique Paper ID (e.g., 55)
            title = p[1]
            code = p[2]
            date = p[3]
            data = p[4]   # This contains the file path OR the JSON text

            # Logic: Is it a File (Mid Exam) or Generated Text (Sem Exam)?
            is_file = False
            file_url = "#"
            
            if data and isinstance(data, str) and data.lower().endswith(('.pdf', '.docx', '.doc', '.png', '.jpg')):
                is_file = True
                file_url = f"/media/{data}"
            
            processed_papers.append({
                'id': p_id,          # <--- The Critical Link
                'title': title,
                'code': code,
                'date': date,
                'data': data,
                'is_file': is_file,
                'file_url': file_url
            })

        department_data.append({
            'id': f_id,
            'name': faculty[1],
            'designation': faculty[2],
            'mobile': faculty[3],
            'paper_count': len(processed_papers),
            'papers': processed_papers
        })

    context = {
        'hod_name': hod_name,
        'department': hod_dept,
        'faculty_list': department_data
    }
    
    return render(request, 'hod_dashboard.html', context)


# ---------------------------------------------------
# 2. PRINT PAPER VIEW: Retrieves the Exact Paper by ID
# ---------------------------------------------------
# ==========================================
# 2. PRINT PAPER VIEW (THE FIX)
# ==========================================
def print_paper(request, paper_id):
    with connection.cursor() as cursor:
        # Fetch the JSON data string from the database
        cursor.execute("""
            SELECT paper_data 
            FROM course_history 
            WHERE id = %s
        """, [paper_id])
        row = cursor.fetchone()

    if not row:
        return HttpResponse("Error: Paper not found.")

    # This is the raw text string (e.g., '{"course_code": "DSAI", ...}')
    json_string = row[0]

    try:
        # Check if it is already a dictionary (just in case)
        if isinstance(json_string, dict):
            context = json_string
        else:
            context = json.loads(json_string)
            
    except Exception as e:
        return HttpResponse(f"Error reading paper data: {e}")
    
    # Render the SAME template used by faculty
    # Make sure 'paper.html' is the exact name of your faculty template
    return render(request, 'pdf_template.html', context)
def hod_login_view(request):
    # If already logged in, check role and redirect
    if 'user_login_id' in request.session:
        return redirect('hod_dashboard')

    if request.method == 'POST':
        login_id_input = request.POST.get('user_id')
        password_input = request.POST.get('password')

        with connection.cursor() as cursor:
            # Fetch User Details including Designation
            cursor.execute(
                "SELECT id, user_id, full_name, designation FROM users WHERE user_id = %s AND password = %s", 
                [login_id_input, password_input]
            )
            user = cursor.fetchone()

            if user:
                designation = user[3] if user[3] else ""
                
                # --- STRICT HOD CHECK ---
                if "HoD" in designation or "Head" in designation:
                    # Success: Log them in
                    request.session['db_id'] = user[0]
                    request.session['user_login_id'] = user[1]
                    request.session['user_name'] = user[2]
                    return redirect('hod_dashboard')
                else:
                    # Found user, but NOT an HOD
                    messages.error(request, "Access Denied: You are not an HOD.")
            else:
                # User not found or wrong password
                messages.error(request, "Invalid HOD ID or Password.")

    return render(request, 'hod_login.html')

# In papers/views.py

def upload_pdf_view(request):
    if request.method == 'POST' and request.FILES.get('pdf_file'):
        user_id = request.session.get('user_login_id')
        title = request.POST.get('title')
        uploaded_file = request.FILES['pdf_file']

        # Save the file using Django's FileSystemStorage
        from django.core.files.storage import FileSystemStorage
        fs = FileSystemStorage()
        filename = fs.save(uploaded_file.name, uploaded_file)
        file_url = fs.url(filename) # Gets '/media/filename.pdf'

        # Insert into the NEW 'maths_papers' table
        with connection.cursor() as cursor:
            cursor.execute("""
                INSERT INTO maths_papers (user_id, title, pdf_file, date)
                VALUES (%s, %s, %s, NOW())
            """, [user_id, title, filename]) # Storing just the filename

        messages.success(request, "Maths Paper Uploaded Successfully!")
        return redirect('landing') # Go back to dashboard

    return render(request, 'upload_pdf_form.html')



from django.shortcuts import render, redirect
from django.db import connection
import os
import json
from django.conf import settings

DATA_DIR = os.path.join(settings.BASE_DIR, 'paper_data') 

def admin_dashboard(request):
    # 1. Security Check
    if request.session.get('role') != 'admin':
        return redirect('login')
    
    current_user_id = request.session.get('user_login_id')

    # --- STEP 1: CREATE ID MAP (THE BRIDGE) ---
    # Maps System ID (e.g. 4) -> Faculty ID (e.g. 2001)
    
    finder_map = {}       
    final_counts = {}     

    with connection.cursor() as cursor:
        # Fetch Admin Info
        cursor.execute("SELECT full_name, designation, mobile, user_id FROM users WHERE user_id = %s", [current_user_id])
        admin_row = cursor.fetchone()

        # FETCH ALL USERS 
        cursor.execute("SELECT id, user_id, full_name, designation, department, mobile FROM users ORDER BY department, designation")
        all_users = cursor.fetchall()

        for u in all_users:
            sys_id = str(u[0]).strip()   # "4"
            fac_id = str(u[1]).strip()   # "2001"
            
            # Map both IDs to the Faculty ID
            finder_map[sys_id] = fac_id
            finder_map[fac_id] = fac_id
            
            # Initialize count
            final_counts[fac_id] = 0

    # --- STEP 2: COUNT DATABASE PAPERS (STRICT MODE) ---
    # We look ONLY at the 'user_email' column. 
    # We do NOT scan other columns (like Paper ID) to avoid false positives.
    
    with connection.cursor() as cursor:
        try:
            # Query strictly the user column
            cursor.execute("SELECT user_email, COUNT(*) FROM course_history GROUP BY user_email")
            db_rows = cursor.fetchall()
            
            for row in db_rows:
                stored_id = str(row[0]).strip() # e.g. "4" or "2001"
                count = row[1]
                
                # Check if this ID belongs to a faculty member
                if stored_id in finder_map:
                    real_owner = finder_map[stored_id]
                    final_counts[real_owner] += count
        except Exception as e:
            print(f"DB Error: {e}")

    # --- STEP 3: COUNT FILE PAPERS (JSON) ---
    if os.path.exists(DATA_DIR):
        for filename in os.listdir(DATA_DIR):
            if filename.endswith(".json"):
                try:
                    with open(os.path.join(DATA_DIR, filename), 'r') as f:
                        data = json.load(f)
                        
                        # Check strictly user_id or login_id fields
                        uid_a = str(data.get('user_id', '')).strip()
                        uid_b = str(data.get('login_id', '')).strip()
                        
                        if uid_a in finder_map:
                            final_counts[finder_map[uid_a]] += 1
                        elif uid_b in finder_map:
                            final_counts[finder_map[uid_b]] += 1
                except:
                    pass

    # --- STEP 4: PREPARE DATA FOR HTML ---
    departments = {}
    total_depts = 0
    total_faculty = len(all_users)
    total_papers_all = 0

    for u in all_users:
        name = u[2] or "Unknown"
        desig = u[3] or ""
        dept = u[4] or "General"
        mobile = u[5] or "-"
        fac_id = str(u[1]).strip() # "2001"

        # Get the count
        p_count = final_counts.get(fac_id, 0)
        total_papers_all += p_count

        if dept not in departments:
            departments[dept] = {
                'name': dept,
                'hod_name': 'No HOD Assigned',
                'hod_mobile': '-',
                'hod_papers': 0,
                'members': []
            }
            total_depts += 1

        if "hod" in desig.lower():
            departments[dept]['hod_name'] = name
            departments[dept]['hod_mobile'] = mobile
            departments[dept]['hod_papers'] = p_count
        else:
            if "principal" not in desig.lower():
                departments[dept]['members'].append({
                    'name': name,
                    'designation': desig,
                    'paper_count': p_count
                })

    admin_profile = {
        'name': admin_row[0] if admin_row else "Administrator",
        'designation': admin_row[1] if admin_row else "Principal",
        'mobile': admin_row[2] if admin_row else "-",
        'email': "principal@pbsc.ac.in",
        'id': admin_row[3] if admin_row else current_user_id
    }

    context = {
        'admin_profile': admin_profile,
        'departments': list(departments.values()),
        'total_depts': total_depts,
        'total_faculty': total_faculty,
        'total_papers': total_papers_all
    }

    return render(request, 'admin_dashboard.html', context)


# --- BBA SEMESTER PAPER VIEWS ---

def create_bba_paper(request):
    """ Renders the empty BBA form with 11 questions """
    if 'user_login_id' not in request.session:
        return redirect('login')
    return render(request, 'create_bba_paper.html')

def generate_bba_paper(request):
    """ Saves the BBA paper data to a JSON file """
    if request.method == 'POST':
        # 1. Capture ALL form data (This automatically grabs q11a, q11b, etc.)
        paper_data = request.POST.dict()
        
        # 2. Add System Info
        unique_id = str(uuid.uuid4())
        paper_data['id'] = unique_id
        paper_data['paper_type'] = 'BBA_SEM' # Tag it as BBA
        paper_data['date_created'] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        paper_data['user_id'] = request.session['user_login_id']

        # 3. Save to File
        filename = f"{unique_id}.json"
        filepath = os.path.join(DATA_DIR, filename)

        try:
            with open(filepath, 'w') as f:
                json.dump(paper_data, f, indent=4)
        except Exception as e:
            print(f"Error saving file: {e}")
            
        # 4. Redirect to the View Page (Your template handles showing Q11 if it exists)
        return redirect('view_paper', paper_id=unique_id)

    return redirect('create_bba_paper')

def edit_bba_paper(request, paper_id):
    """ Allows editing of an existing BBA paper """
    if 'user_login_id' not in request.session:
        return redirect('login')

    filepath = os.path.join(DATA_DIR, f"{paper_id}.json")
    
    # CASE 1: SAVING CHANGES
    if request.method == 'POST':
        paper_data = request.POST.dict()
        
        # Restore critical IDs that aren't in the form
        paper_data['id'] = paper_id
        paper_data['paper_type'] = 'BBA_SEM'
        paper_data['user_id'] = request.session['user_login_id']
        paper_data['date_created'] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S") 
        
        with open(filepath, 'w') as f:
            json.dump(paper_data, f, indent=4)
            
        return redirect('view_paper', paper_id=paper_id)

    # CASE 2: LOADING THE FORM
    if os.path.exists(filepath):
        with open(filepath, 'r') as f:
            data = json.load(f)
        
        # Load the 'create_bba_paper.html' with the existing data
        return render(request, 'create_bba_paper.html', {
            'data': data, 
            'editing_mode': True, 
            'paper_id': paper_id
        })
    else:
        return redirect('landing')
    
