from PIL import Image
import os

def crop_logo(input_path, output_path):
    img = Image.open(input_path)
    img = img.convert("RGBA")
    
    # Simple check for background color (assuming top-left pixel is background)
    bg_color = img.getpixel((0, 0))
    
    # If the background is white/checkerboard (which is what we see in the preview)
    # Actually, the preview shows checkerboard which means transparent.
    # Let's just use getbbox on alpha.
    
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
        img.save(output_path, "PNG")
        print(f"Cropped and saved to {output_path}")
    else:
        img.save(output_path, "PNG")
        print("No bounding box found, saved as is")

if __name__ == "__main__":
    # Update with the new image path
    input_p = "/Users/lakshmi/.gemini/antigravity/brain/89324756-18c5-496f-92c9-0de4d3ea70cb/logo_v4_icon_right_1778061212563.png"
    output_p = "/Users/lakshmi/Documents/GitHub/TutorTrack AI/static/images/logo_v4.png"
    crop_logo(input_p, output_p)
