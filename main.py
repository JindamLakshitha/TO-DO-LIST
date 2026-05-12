from flask import Flask, render_template, redirect, url_for, request, session, jsonify
from datetime import datetime, date
from werkzeug.security import generate_password_hash, check_password_hash
import json
import os

app = Flask(__name__)
app.secret_key = "your_secret_key_here_change_this"

# Data files
USERS_FILE = 'users.json'
TASKS_FILE = 'tasks.json'

def load_users():
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, 'r') as f:
            return json.load(f)
    return []

def save_users(users):
    with open(USERS_FILE, 'w') as f:
        json.dump(users, f, indent=2)

def load_tasks():
    if os.path.exists(TASKS_FILE):
        with open(TASKS_FILE, 'r') as f:
            return json.load(f)
    return {}

def save_tasks(tasks):
    with open(TASKS_FILE, 'w') as f:
        json.dump(tasks, f, indent=2)

# Initialize data
users = load_users()
all_tasks = load_tasks()

week_days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
months = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
          'September', 'October', 'November', 'December']

def get_current_date():
    now = datetime.now()
    return {
        'day': now.day,
        'month': now.month,
        'year': now.year,
        'weekday': week_days[now.weekday()],
        'month_name': months[now.month - 1],
        'formatted': f'{now.day} {months[now.month-1]} {now.year}, {week_days[now.weekday()]}'
    }

def check_overdue_items(tasks, current_date_info):
    """Check and mark overdue items"""
    today = date(current_date_info['year'], current_date_info['month'], current_date_info['day'])
    for task in tasks:
        due = date(task['due_date']['year'], task['due_date']['month'], task['due_date']['day'])
        task['overdue'] = due < today and not task.get('completed', False)
    return tasks

@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        
        existing_users = load_users()
        for user in existing_users:
            if user["username"] == username:
                return "Username already exists!"
        
        existing_users.append({
            "username": username,
            "password": generate_password_hash(password)
        })
        save_users(existing_users)
        return redirect("/login")
    
    return render_template("signup.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        
        existing_users = load_users()
        for user in existing_users:
            if user["username"] == username and check_password_hash(user["password"], password):
                session["user"] = username
                return redirect("/")
        
        return "Login failed - Invalid username or password"
    
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

@app.route('/', methods=['GET', 'POST'])
def home():
    if "user" not in session:
        return redirect("/login")
    
    username = session["user"]
    tasks = all_tasks.get(username, [])
    current_date_info = get_current_date()
    
    if request.method == 'POST':
        new_item_content = request.form['newItem']
        new_item_duedate = request.form['duedate']
        
        # Handle time input
        new_item_time = request.form.get('duetime', '23:59')
        
        date_is = new_item_duedate.split("-")
        due_year = int(date_is[0])
        due_month = int(date_is[1])
        due_day = int(date_is[2])
        
        new_item_id = max([t['id'] for t in tasks] + [0]) + 1
        
        new_item = {
            'id': new_item_id,
            'content': new_item_content,
            'due_date': {
                'year': due_year,
                'month': due_month,
                'day': due_day
            },
            'due_time': new_item_time,
            'completed': False,
            'created_at': datetime.now().isoformat()
        }
        
        tasks.append(new_item)
        tasks = check_overdue_items(tasks, current_date_info)
        all_tasks[username] = tasks
        save_tasks(all_tasks)
        
        return redirect(url_for('home'))
    
    tasks = check_overdue_items(tasks, current_date_info)
    all_tasks[username] = tasks
    save_tasks(all_tasks)
    
    return render_template('index.html', 
                         list_items=tasks, 
                         today=current_date_info['formatted'], 
                         leng=len(tasks))

@app.route('/delete-item', methods=['POST'])
def delete_item():
    if "user" not in session:
        return redirect("/login")
    
    username = session["user"]
    tasks = all_tasks.get(username, [])
    
    task_id = int(request.form['checkbox'])
    tasks = [t for t in tasks if t['id'] != task_id]
    
    all_tasks[username] = tasks
    save_tasks(all_tasks)
    return redirect('/')

@app.route('/toggle-complete', methods=['POST'])
def toggle_complete():
    if "user" not in session:
        return jsonify({'error': 'Not logged in'}), 401
    
    username = session["user"]
    tasks = all_tasks.get(username, [])
    
    data = request.get_json()
    task_id = data.get('task_id')
    
    for task in tasks:
        if task['id'] == task_id:
            task['completed'] = not task.get('completed', False)
            break
    
    all_tasks[username] = tasks
    save_tasks(all_tasks)
    return jsonify({'success': True})

@app.route('/api/check-alarms')
def check_alarms():
    """API endpoint to check for tasks that need alarms"""
    if "user" not in session:
        return jsonify([])
    
    username = session["user"]
    tasks = all_tasks.get(username, [])
    now = datetime.now()
    
    alarms = []
    for task in tasks:
        if task.get('completed', False):
            continue
            
        due_date = task['due_date']
        due_time = task.get('due_time', '23:59')
        
        try:
            task_datetime = datetime(
                due_date['year'], 
                due_date['month'], 
                due_date['day'],
                int(due_time.split(':')[0]),
                int(due_time.split(':')[1])
            )
            
            # Check if task is due within the next minute
            time_diff = (task_datetime - now).total_seconds()
            if 0 <= time_diff <= 60:  # Due within the next minute
                alarms.append({
                    'id': task['id'],
                    'content': task['content'],
                    'due_time': due_time,
                    'due_date': f"{due_date['day']}/{due_date['month']}/{due_date['year']}"
                })
        except Exception as e:
            print(f"Error checking alarm for task {task.get('id', 'unknown')}: {e}")
            pass
    
    return jsonify(alarms)

# ✅ FIXED: Added this missing endpoint for snooze functionality
@app.route('/api/check-task-status', methods=['POST'])
def check_task_status():
    """Check if a task is still pending (for snooze functionality)"""
    if "user" not in session:
        return jsonify({'error': 'Not logged in'}), 401
    
    username = session["user"]
    tasks = all_tasks.get(username, [])
    data = request.get_json()
    task_id = data.get('task_id')
    
    for task in tasks:
        if task['id'] == task_id:
            return jsonify({'completed': task.get('completed', False)})
    
    return jsonify({'completed': True})  # Task not found, treat as completed

if __name__ == '__main__':
    app.run(debug=True)