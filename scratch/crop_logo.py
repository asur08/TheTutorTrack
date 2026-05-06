from PIL import Image
import os

def crop_logo(input_path, output_path):
    img = Image.open(input_path)
    # Convert to RGBA if not already
    img = img.convert("RGBA")
    
    # Get the bounding box of non-zero (non-transparent) pixels
    # Since it might have white background, let's treat white as transparent if needed
    # But usually user logos have white background if they are not PNGs.
    # Let's check if it's transparent.
    
    # Simple check for background color (assuming top-left pixel is background)
    bg_color = img.getpixel((0, 0))
    
    # Create a mask for non-background pixels
    # If the background is white (255, 255, 255, 255)
    if bg_color[0] > 240 and bg_color[1] > 240 and bg_color[2] > 240:
        # It's white background. Let's find the bounding box of non-white pixels.
        # This is a bit complex with PIL.
        # Alternative: use getbbox() on the alpha channel if it exists.
        
        # For now, let's just use getbbox on a grayscale version with threshold
        gray = img.convert("L")
        # Invert so logo is white and background is black
        inverted = gray.point(lambda x: 0 if x > 240 else 255)
        bbox = inverted.getbbox()
        if bbox:
            img = img.crop(bbox)
            # Make the white background transparent
            datas = img.getdata()
            newData = []
            for item in datas:
                if item[0] > 240 and item[1] > 240 and item[2] > 240:
                    newData.append((255, 255, 255, 0))
                else:
                    newData.append(item)
            img.putdata(newData)
            img.save(output_path, "PNG")
            print(f"Cropped and saved to {output_path}")
        else:
            print("Could not find bounding box")
    else:
        # Use alpha channel
        bbox = img.getbbox()
        if bbox:
            img = img.crop(bbox)
            img.save(output_path, "PNG")
            print(f"Cropped and saved to {output_path}")
        else:
            img.save(output_path, "PNG")
            print("No bounding box found, saved as is")

if __name__ == "__main__":
    input_p = "/Users/lakshmi/.gemini/antigravity/brain/89324756-18c5-496f-92c9-0de4d3ea70cb/media__1778059476019.png"
    output_p = "/Users/lakshmi/Documents/GitHub/TutorTrack AI/static/images/logo_v3.png"
    crop_logo(input_p, output_p)
