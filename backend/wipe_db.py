import sys
import os
sys.path.append(r'c:\Users\LENOVO\Desktop\Projet DG\backend')
from app.database import engine, Base, SessionLocal
from app.models import *
from app.main import _seed_initial_data

with engine.begin() as conn:
    for table in reversed(Base.metadata.sorted_tables):
        conn.execute(table.delete())

_seed_initial_data()
print('Database wiped and re-seeded successfully!')
