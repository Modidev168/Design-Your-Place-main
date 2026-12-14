# 🏠 Design Your Place

A complete Interior Design Web Application built using Python and Django.  
This project allows clients to select design packages and get assigned professional designers by the admin.

---
## 🚀 Features

- 🔐 User Authentication (Login & Registration)
- 👤 Role-Based Access (Admin, Designer, Client)
- 🎨 Portfolio Section with Categories:
  - Living Room
  - Bedroom
  - Child Room
  - Study Room
  - Bathroom
  - Kitchen
  - Store Room
- 📦 Package Selection System
- 👨‍🎨 Designer Assignment by Admin
- 🔄 Forget Password Functionality

---

## 🛠️ Technologies Used

- Python
- Django
- HTML
- CSS
- JavaScript
- SQLite

---


---

## 💻 How to Run This Project

1. Clone the repository:
   git clone https://github.com/Modidev168/Design-Your-Place-main.git

2. Navigate to project folder:
   cd Design-Your-Place

3. Install dependencies:
   pip install -r requirements.txt

4. Apply migrations and run the server:

   ```sh
   python manage.py migrate
   python manage.py runserver
   ```

Local development uses SQLite by default. To use an existing PostgreSQL database, set
`DB_NAME` and `DB_PASSWORD` in `.env`. Set `DB_USER`, `DB_HOST`, and `DB_PORT` if
your connection differs from `postgres@127.0.0.1:5432`.

For deployment, set `DJANGO_DEBUG=false`, a unique `DJANGO_SECRET_KEY`, and a
comma-separated list of hostnames in `DJANGO_ALLOWED_HOSTS`.

---

## 🎯 Project Purpose

This project was developed as a final year BCA project to demonstrate practical implementation of Django web development concepts including authentication, database handling, and role-based system design.

---

## Test booking and payment

Add your Razorpay Test Mode credentials to the local `.env` file.

```dotenv
RAZORPAY_KEY_ID=your_test_key_id
RAZORPAY_KEY_SECRET=your_test_key_secret
```

Enable automatic capture in the Razorpay dashboard and restart Django. Sign in as a client, open a package, and choose **Book Now**. Submit the form and pay the 50% deposit through Razorpay Test Mode. **My Bookings** shows the confirmation after capture, and **Payment History** shows the Razorpay reference. Use **Resume Payment** for an unfinished checkout or **Check Payment Status** if you closed the page after paying.

Cancellation changes the booking status. Handle any refund through Razorpay.
## Password reset email

Set your Gmail address and application password in the local `.env` file before using password reset.

```dotenv
EMAIL_HOST_USER=you@example.com
EMAIL_HOST_PASSWORD=your_app_password
```


Route private media requests through Django when deploying. Configure your web server
to pass `/media/ai_rooms/`, `/media/identity_cards/`, and `/media/photos/` to
Django so the account access checks apply to current and legacy files.
