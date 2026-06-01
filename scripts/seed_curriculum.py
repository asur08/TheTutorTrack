import os
import sys
from dotenv import load_dotenv

load_dotenv()

# Add parent directory to path so we can import from app
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from app import app, db, CurriculumMaster  # noqa: E402

# NCERT Data Structure
CURRICULUM_DATA = [
    # Mathematics
    {"subject": "Mathematics", "level": "Class 11", "chapter": "Sets"},
    {"subject": "Mathematics", "level": "Class 11", "chapter": "Relations and Functions"},
    {"subject": "Mathematics", "level": "Class 11", "chapter": "Trigonometric Functions"},
    {"subject": "Mathematics", "level": "Class 11", "chapter": "Principle of Mathematical Induction"},
    {"subject": "Mathematics", "level": "Class 11", "chapter": "Complex Numbers and Quadratic Equations"},
    {"subject": "Mathematics", "level": "Class 12", "chapter": "Relations and Functions"},
    {"subject": "Mathematics", "level": "Class 12", "chapter": "Inverse Trigonometric Functions"},
    {"subject": "Mathematics", "level": "Class 12", "chapter": "Matrices"},
    {"subject": "Mathematics", "level": "Class 12", "chapter": "Determinants"},
    {"subject": "Mathematics", "level": "Class 12", "chapter": "Continuity and Differentiability"},
    
    # Physics
    {"subject": "Physics", "level": "Class 11", "chapter": "Physical World"},
    {"subject": "Physics", "level": "Class 11", "chapter": "Units and Measurements"},
    {"subject": "Physics", "level": "Class 11", "chapter": "Motion in a Straight Line"},
    {"subject": "Physics", "level": "Class 11", "chapter": "Laws of Motion"},
    {"subject": "Physics", "level": "Class 12", "chapter": "Electric Charges and Fields"},
    {"subject": "Physics", "level": "Class 12", "chapter": "Electrostatic Potential and Capacitance"},
    {"subject": "Physics", "level": "Class 12", "chapter": "Current Electricity"},
    
    # Chemistry
    {"subject": "Chemistry", "level": "Class 11", "chapter": "Some Basic Concepts of Chemistry"},
    {"subject": "Chemistry", "level": "Class 11", "chapter": "Structure of Atom"},
    {"subject": "Chemistry", "level": "Class 11", "chapter": "Classification of Elements"},
    {"subject": "Chemistry", "level": "Class 12", "chapter": "The Solid State"},
    {"subject": "Chemistry", "level": "Class 12", "chapter": "Solutions"},
    {"subject": "Chemistry", "level": "Class 12", "chapter": "Electrochemistry"},
    
    # Biology
    {"subject": "Biology", "level": "Class 11", "chapter": "The Living World"},
    {"subject": "Biology", "level": "Class 11", "chapter": "Biological Classification"},
    {"subject": "Biology", "level": "Class 12", "chapter": "Reproduction in Organisms"},
    {"subject": "Biology", "level": "Class 12", "chapter": "Sexual Reproduction in Flowering Plants"},
    
    # Economics
    {"subject": "Economics", "level": "Class 11", "chapter": "Indian Economic Development"},
    {"subject": "Economics", "level": "Class 11", "chapter": "Statistics for Economics"},
    {"subject": "Economics", "level": "Class 12", "chapter": "Introductory Microeconomics"},
    {"subject": "Economics", "level": "Class 12", "chapter": "Introductory Macroeconomics"},
    
    # Accountancy
    {"subject": "Accountancy", "level": "Class 11", "chapter": "Theory Base of Accounting"},
    {"subject": "Accountancy", "level": "Class 11", "chapter": "Recording of Transactions"},
    {"subject": "Accountancy", "level": "Class 12", "chapter": "Accounting for Partnership Firms"},
    {"subject": "Accountancy", "level": "Class 12", "chapter": "Company Accounts"},
    
    # Business Studies
    {"subject": "Business Studies", "level": "Class 11", "chapter": "Foundations of Business"},
    {"subject": "Business Studies", "level": "Class 11", "chapter": "Finance and Trade"},
    {"subject": "Business Studies", "level": "Class 12", "chapter": "Principles and Functions of Management"},
    {"subject": "Business Studies", "level": "Class 12", "chapter": "Business Finance and Marketing"},
]

def seed_database():
    print("🌱 Seeding curriculum_master table using SQLAlchemy...")
    with app.app_context():
        db.create_all()
        
        count = 0
        for item in CURRICULUM_DATA:
            # parse class_level as integer
            level_str = item['level'] # e.g. "Class 11"
            level = 11 if '11' in level_str else 12
            
            # Check if this chapter already exists
            existing = CurriculumMaster.query.filter_by(
                subject=item['subject'],
                class_level=level,
                chapter_name=item['chapter']
            ).first()
            
            if not existing:
                cm = CurriculumMaster(
                    subject=item['subject'],
                    class_level=level,
                    chapter_name=item['chapter']
                )
                db.session.add(cm)
                count += 1
                
        db.session.commit()
        print(f"✅ Successfully inserted {count} new chapters.")

if __name__ == "__main__":
    seed_database()