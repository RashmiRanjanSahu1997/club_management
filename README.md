# Bizapp Backend

This is the backend for the Bizapp project, built with Django and Django REST Framework.

## Prerequisites
- Python 3.8+
- pip (Python package manager)

## Setup Instructions

### 1. Clone the Repository
```bash
git clone <your-repo-url>
cd bizapp-backend
```

### 2. Create and Activate a Virtual Environment
```bash
python -m venv venv
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Environment Variables
Create a `.env` file in the `bizapp-backend` directory with the following variables:
```
SECRET_KEY=your_secret_key
DEBUG=True
ALLOWED_HOSTS=127.0.0.1,localhost
EMAIL_BACKEND=your_email_backend
EMAIL_HOST=your_email_host
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your_email_user
EMAIL_HOST_PASSWORD=your_email_password
DEFAULT_FROM_EMAIL=your_default_from_email
```

### 5. Database Migrations
The project uses Postgres. To set up the database, run:
```bash
# Create migrations for your app (e.g., users, clubs, common)
python manage.py makemigrations users 
python manage.py migrate
```

### 6. Create a Superuser (Admin)
```bash
python manage.py createsuperuser
```

### 7. Run the Development Server
```bash
python manage.py runserver
```

The API will be available at `https://bizapp-backend.testyourapp.online/`.

## Additional Notes
- The admin panel is available at `/admin/`.
- User-related API endpoints are under `/api/users/`.
- Media files are served from `/media/` in development.
- Static files are served from `/static/` in development.
- Do **not** commit your `.env` file or `db.sqlite3` to version control.

## Running Tests
```bash
python manage.py test
```

---
For further customization, see the `settings.py` file and the documentation for Django and Django REST Framework. 