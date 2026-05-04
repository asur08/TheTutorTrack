import os
from PIL import Image

def convert_to_webp(directory):
    for root, dirs, files in os.walk(directory):
        for file in files:
            if file.lower().endswith(('.png', '.jpg', '.jpeg')):
                input_path = os.path.join(root, file)
                output_path = os.path.splitext(input_path)[0] + '.webp'
                print(f"Converting {input_path} to {output_path}")
                try:
                    with Image.open(input_path) as img:
                        img.save(output_path, 'WEBP')
                except Exception as e:
                    print(f"Failed to convert {input_path}: {e}")

if __name__ == "__main__":
    convert_to_webp('static/images')
    convert_to_webp('dashboard/public')
