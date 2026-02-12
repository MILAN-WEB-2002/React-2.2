import cv2
import easyocr
from ultralytics import YOLO
import time
import os
from supabase import create_client, Client
from dotenv import load_dotenv
import numpy as np
import uuid
import subprocess
import shutil
import datetime

# Load environment variables
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

# Initialize Supabase Client
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# Initialize Models
model = YOLO('yolov8n.pt') 
reader = easyocr.Reader(['en'])

TEMP_DIR = "temp_processing"
if not os.path.exists(TEMP_DIR):
    os.makedirs(TEMP_DIR)

def upload_file(local_path, bucket, folder="evidence"):
    filename = f"{folder}/{os.path.basename(local_path)}"
    try:
        with open(local_path, 'rb') as f:
            file_bytes = f.read()
            # Determine content type
            content_type = "video/mp4" if local_path.endswith(".mp4") else "image/jpeg"
            supabase.storage.from_(bucket).upload(path=filename, file=file_bytes, file_options={"content-type": content_type})
            return f"{SUPABASE_URL}/storage/v1/object/public/{bucket}/{filename}"
    except Exception as e:
        print(f"Upload failed: {e}")
        return None

def extract_clip(video_path, start_time, duration=5, output_path="clip.mp4"):
    # ffmpeg -ss <start> -i <input> -t <duration> -c:v copy -c:a copy <output>
    # Note: -ss before -i is faster seeking
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(max(0, start_time)),
        "-i", video_path,
        "-t", str(duration),
        "-c:v", "libx264", # Re-encode to ensure compatibility
        "-c:a", "aac",
        output_path
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return output_path

def process_video(video_record):
    video_id = video_record['id']
    video_url = video_record['video_url']
    filename = video_record['filename']
    
    print(f"Processing video {video_id}: {filename}")
    
    # Update status to processing
    supabase.table("video_uploads").update({"status": "processing"}).eq("id", video_id).execute()
    
    # Download video
    local_video_path = os.path.join(TEMP_DIR, filename)
    try:
        # Download from URL (using requests or supabase storage download)
        # Since it's a public URL, we can use requests, but supabase lib is better if private.
        # However, `video_url` is public.
        import requests
        response = requests.get(video_url, stream=True)
        if response.status_code == 200:
            with open(local_video_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
        else:
            raise Exception("Failed to download video")
            
        cap = cv2.VideoCapture(local_video_path)
        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if fps == 0: fps = 30 # Default fallback
        
        frame_count = 0
        incidents_found = 0
        
        while True:
            ret, frame = cap.read()
            if not ret: break
            
            frame_count += 1
            current_time = frame_count / fps
            
            # Run detection every N frames to save time? Or every frame?
            # Let's do every 5th frame for speed, but detailed enough.
            if frame_count % 5 != 0: continue

            # Update progress every 30 frames (~1 sec of video)
            if frame_count % 30 == 0:
                progress_pct = int((frame_count / total_frames) * 100)
                try:
                    supabase.table("video_uploads").update({"progress": progress_pct}).eq("id", video_id).execute()
                    print(f"Processing progress: {progress_pct}%")
                except Exception as e:
                    print(f"Error updating progress: {e}")
            
            results = model(frame, verbose=False)
            r = results[0]
            
            person_box = None
            vehicle_box = None
            waste_box = None
            waste_label = None
            current_detections = []
            
            for box in r.boxes:
                cls_id = int(box.cls[0])
                cls_name = model.names[cls_id]
                conf = float(box.conf[0])
                xyxy = box.xyxy[0].cpu().numpy()
                    
                if conf < 0.1: continue # Lowered confidence threshold
                
                current_detections.append(cls_name) # Add this list init before loop

                if cls_name == 'person': person_box = xyxy
                elif cls_name in ['car', 'truck', 'bus', 'motorcycle']: vehicle_box = xyxy
                elif cls_name in ['bottle', 'cup', 'can', 'plastic bag', 'trash', 'potted plant', 'handbag', 'backpack', 'suitcase', 'book', 'paper', 'cardboard']: 
                    waste_box = xyxy
                    waste_label = cls_name
            
            # Debug print every 30 frames
            if frame_count % 30 == 0:
                print(f"Frame {frame_count}: Found {list(set(current_detections))}")

            # logic from monitor.py

            # logic from monitor.py
            # Relaxed Heuristics: Waste + (Person OR Vehicle)
            if waste_box is not None and (person_box is not None or vehicle_box is not None):
                # Heuristics
                # p_center = ... (Skip distance calculation for now as it wasn't used efficiently)
                
                print(f"Incident detected at {current_time:.2f}s")
                
                # Report INCIDENT
                # 1. OCR (on original frame)
                vehicle_text = "Unknown"
                vehicle_url = None
                
                if vehicle_box is not None:
                    vx1, vy1, vx2, vy2 = map(int, vehicle_box)
                    h, w, _ = frame.shape
                    vx1, vy1 = max(0, vx1), max(0, vy1)
                    vx2, vy2 = min(w, vx2), min(h, vy2)
                    vehicle_crop = frame[vy1:vy2, vx1:vx2]
                    
                    ocr_results = reader.readtext(vehicle_crop)
                    v_text_temp = ""
                    for res in ocr_results:
                        if res[2] > 0.3: v_text_temp += res[1] + " "
                    if v_text_temp: vehicle_text = v_text_temp
                    
                    vehicle_img_path = os.path.join(TEMP_DIR, f"vehicle_{uuid.uuid4()}.jpg")
                    cv2.imwrite(vehicle_img_path, vehicle_crop)
                    vehicle_url = upload_file(vehicle_img_path, "evidence_images", "vehicle")

                # 2. Extract Clip (5 seconds: 2.5s before, 2.5s after)
                clip_start = max(0, current_time - 2.5)
                clip_filename = f"clip_{uuid.uuid4()}.mp4"
                clip_local_path = os.path.join(TEMP_DIR, clip_filename)
                
                extract_clip(local_video_path, clip_start, duration=5, output_path=clip_local_path)
                
                # 3. Upload Evidences
                # Save static images locally first
                full_img_path = os.path.join(TEMP_DIR, f"full_{uuid.uuid4()}.jpg")
                cv2.imwrite(full_img_path, frame)
                full_url = upload_file(full_img_path, "evidence_images", "full")
                
                # Person Crop
                face_url = None
                if person_box is not None:
                    px1, py1, px2, py2 = map(int, person_box)
                    px1, py1 = max(0, px1), max(0, py1)
                    px2, py2 = min(w, px2), min(h, py2)
                    person_crop = frame[py1:py2, px1:px2]
                    person_img_path = os.path.join(TEMP_DIR, f"person_{uuid.uuid4()}.jpg")
                    cv2.imwrite(person_img_path, person_crop)
                    face_url = upload_file(person_img_path, "evidence_images", "face")
                
                clip_url = upload_file(clip_local_path, "videos", "clips")
                
                data = {
                    "vehicle_number": vehicle_text.strip() or "Unknown",
                    "face_image_url": face_url,
                    "vehicle_image_url": vehicle_url,
                    "full_image_url": full_url,
                    "video_clip_url": clip_url,
                    "confidence": 1.0, 
                    "location": f"Upload: {filename}",
                    "source_video_upload_id": video_id
                }
                supabase.table("incidents").insert(data).execute()
                incidents_found += 1
                
                # Skip forward to avoid duplicate detections for same event
                # Skip 5 seconds of frames
                frames_to_skip = int(5 * fps)
                # cap.set(cv2.CAP_PROP_POS_FRAMES, frame_count + frames_to_skip) 
                # This might be tricky with the loop, let's just create a skip counter
                # Or just update frame_count
                for _ in range(frames_to_skip):
                     ret, _ = cap.read()
                     if not ret: break
                     frame_count += 1
                # continue outer loop
        
        cap.release()
        
        # Mark video as completed
        supabase.table("video_uploads").update({
            "status": "completed", 
            "processed_at": datetime.datetime.now().isoformat()
        }).eq("id", video_id).execute()
        
        print(f"Finished processing {filename}. Incidents found: {incidents_found}")
        
    except Exception as e:
        print(f"Error processing video {video_id}: {e}")
        supabase.table("video_uploads").update({
            "status": "error",
            "error_message": str(e)
        }).eq("id", video_id).execute()
    finally:
        if os.path.exists(local_video_path):
            try:
                os.remove(local_video_path)
            except:
                pass

def main():
    print("Starting Video Upload Processor...")
    while True:
        try:
            # Poll for pending uploads
            print("Checking for pending uploads...")
            response = supabase.table("video_uploads").select("*").eq("status", "pending").limit(1).execute()
            uploads = response.data
            
            if uploads:
                process_video(uploads[0])
            else:
                # Sleep a bit
                time.sleep(5)
                
        except Exception as e:
            print(f"Polling error: {e}")
            time.sleep(5)

if __name__ == "__main__":
    main()
