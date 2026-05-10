from app import app
import os
print(f"app.static_folder: {app.static_folder}")
carousel_dir = os.path.join(app.static_folder, 'images', 'hero_carousel')
print(f"carousel_dir: {carousel_dir}")
print(f"exists: {os.path.exists(carousel_dir)}")
if os.path.exists(carousel_dir):
    print(f"files: {os.listdir(carousel_dir)}")
