import os
import uuid
from datetime import datetime
from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity

from app.database import Base, engine, SessionLocal
from app.models import User, UserRole, Student, Diploma, Speciality, DiplomaTemplate
from app.security import verify_password, hash_password

app = Flask(__name__)
CORS(app)

# Configuration Flask-JWT
app.config["JWT_SECRET_KEY"] = os.getenv("SECRET_KEY", "09d25e094faa6ca2556c818166b7a9563b93f7099f6f0f4caa6cf63b88e8d3e7")
jwt = JWTManager(app)

# Database Session Management
@app.before_request
def create_session():
    request.db = SessionLocal()

@app.teardown_request
def shutdown_session(response_or_exc):
    db = getattr(request, 'db', None)
    if db is not None:
        db.close()
    return response_or_exc

@app.route("/api/v1/auth/login", methods=["POST"])
def login():
    data = request.json
    email = data.get("email")
    password = data.get("password")
    
    user = request.db.query(User).filter(User.email == email, User.is_active == True).first()
    if not user or not verify_password(password, user.password_hash):
        return jsonify({"detail": "Identifiants incorrects"}), 401
        
    user.last_login = datetime.utcnow()
    request.db.commit()
    
    access_token = create_access_token(identity={"sub": user.id, "role": user.role.value})
    
    return jsonify({
        "access_token": access_token,
        "user_id": user.id,
        "role": user.role.value,
        "full_name": f"{user.first_name} {user.last_name}"
    })

if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    app.run(host="0.0.0.0", port=8000, debug=True)
