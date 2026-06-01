import os
from PIL import Image

def convert_to_webp(directory):
    print(f"Scanning {directory} for images to optimize...")
    converted_count = 0
    for root, dirs, files in os.walk(directory):
        for file in files:
            if file.lower().endswith(('.png', '.jpg', '.jpeg')) and not file.lower().endswith('.webp'):
                input_path = os.path.join(root, file)
                output_path = os.path.splitext(input_path)[0] + '.webp'
                
                # Check if webp already exists and is newer
                if os.path.exists(output_path):
                    continue

                try:
                    with Image.open(input_path) as img:
                        # Convert to RGB if necessary (e.g. for RGBA PNGs)
                        if img.mode in ('RGBA', 'P'):
                            img = img.convert('RGB')
                        img.save(output_path, 'WEBP', quality=85)
                    converted_count += 1
                    print(f"✅ Converted: {input_path} -> {output_path}")
                except Exception as e:
                    print(f"❌ Failed to convert {input_path}: {e}")
    print(f"Done. Converted {converted_count} images.")

if __name__ == "__main__":
    # Optimize key image directories
    target_dirs = ['static/images', 'static/img', 'static/screenshots']
    for d in target_dirs:
        if os.path.exists(d):
            convert_to_webp(d)
        else:
            print(f"Skipping {d} (not found).")
