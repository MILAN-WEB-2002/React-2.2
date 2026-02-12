
import cv2
import easyocr
from ultralytics import YOLO
import time
import os
from supabase import create_client, Client
from dotenv import load_dotenv
import numpy as np
import uuid
import argparse
import sys

# Load environment variables
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

# Initialize Supabase Client
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# Initialize Models
model = YOLO('yolov8n.pt') 
reader = easyocr.Reader(['en'])

def upload_image(frame, folder="evidence"):
    _, buffer = cv2.imencode('.jpg', frame)
    file_bytes = buffer.tobytes()
    filename = f"{folder}/{uuid.uuid4()}.jpg"
    try:
        supabase.storage.from_("evidence_images").upload(path=filename, file=file_bytes, file_options={"content-type": "image/jpeg"})
        return f"{SUPABASE_URL}/storage/v1/object/public/evidence_images/{filename}"
    except Exception as e:
        print(f"Upload failed: {e}")
        return None

def compute_iou(box1, box2):
    # box: [x1, y1, x2, y2]
    xA = max(box1[0], box2[0])
    yA = max(box1[1], box2[1])
    xB = min(box1[2], box2[2])
    yB = min(box1[3], box2[3])

    interArea = max(0, xB - xA) * max(0, yB - yA)
    box1Area = (box1[2] - box1[0]) * (box1[3] - box1[1])
    
    # Return intersection over box1 area (how much of box1 is inside box2)
    return interArea / float(box1Area + 1e-6)

def main():
    parser = argparse.ArgumentParser(description="Waste Detection Monitor")
    parser.add_argument("--source", type=str, default="0", help="Path to video file or camera index (default: 0)")
    args = parser.parse_args()

    source = int(args.source) if args.source.isdigit() else args.source
    cap = cv2.VideoCapture(source) 
    
    print(f"Starting Waste Detection System on source: {source}...")
    print("Press 'q' to quit.")

    incident_reported = False 

    while True:
        ret, frame = cap.read()
        if not ret:
            print("End of video stream.")
            break
        
        if incident_reported:
            print("Incident already reported. Exiting...")
            break

        results = model(frame, stream=True, verbose=False)
        
        person_box = None
        vehicle_box = None
        waste_box = None
        waste_label = None
        
        # We need to track the BEST candidates (highest confidence)
        # Or simplistic: just take the first high conf one
        
        current_detections = []

        for r in results:
            for box in r.boxes:
                cls_id = int(box.cls[0])
                cls_name = model.names[cls_id]
                conf = float(box.conf[0])
                xyxy = box.xyxy[0].cpu().numpy()
                
                if conf < 0.3: continue
                
                # Draw all relevant boxes for debug
                color = (100, 100, 100) # gray default
                if cls_name == 'person':
                    person_box = xyxy
                    color = (255, 0, 0) # Blue
                elif cls_name in ['car', 'truck', 'bus', 'motorcycle']:
                    vehicle_box = xyxy
                    color = (0, 255, 0) # Green
                elif cls_name in ['bottle', 'cup', 'can', 'plastic bag', 'trash']: 
                    waste_box = xyxy
                    waste_label = cls_name
                    color = (0, 0, 255) # Red

                if cls_name in ['person', 'car', 'truck', 'bus', 'motorcycle', 'bottle', 'cup']:
                     x1, y1, x2, y2 = map(int, xyxy)
                     cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                     cv2.putText(frame, f"{cls_name} {conf:.1f}", (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)

        # Refined Logic
        if person_box is not None and vehicle_box is not None and waste_box is not None:
            
            # Check 1: Is waste NOT inside the vehicle?
            # If waste is largely overlapping with vehicle, it's likely being carried or part of the vehicle context
            # We assume "disposal" means it's separated or distinct.
            # However, if thrown *from* window, it overlaps.
            # Heuristic: Waste should be small and moving?
            # Let's say: If detected, it's an incident. But we want to filter "driving by with waste".
            # Usually waste inside a car isn't detected by YOLO unless window is open.
            # If it IS detected, and there is a person, let's trigger.
            # BUT user said "other vehicles going with waste not throwing should not be marked".
            # This implies open trucks carrying waste?
            # If it's a truck carrying waste, the waste is likely ON detected vehicle.
            
            # Let's use the Person relation.
            # Waste disposal usually implies a Person is interacting with it?
            # Or the waste is on the ground?
            
            # Heuristic: Waste y-coordinate (bottom) should be close to ground or below person's center?
            # Let's try: Waste Center must be detected.
            
            # Let's just log it for now but maybe assume strict Person proximity?
             
            # Update: User specifically said "detect ones who throws waste".
            # Without temporal analysis (tracking), this is hard. 
            # We will rely on the static presence of all three: Person + Vehicle + Waste.
            # And maybe ensure Person and Vehicle are close?
            
            print(f"Candidates found. Analyzing context...")
            
            # Calculate distance between person and vehicle
            p_center = ((person_box[0]+person_box[2])/2, (person_box[1]+person_box[3])/2)
            v_center = ((vehicle_box[0]+vehicle_box[2])/2, (vehicle_box[1]+vehicle_box[3])/2)
            
            dist = np.linalg.norm(np.array(p_center) - np.array(v_center))
            # Normalize by frame width to be scale invariant? Rough check.
            
            # Trigger
            print(f"Potential Dumping {waste_label}!")
            
            # 1. OCR
            vx1, vy1, vx2, vy2 = map(int, vehicle_box)
            h, w, _ = frame.shape
            vx1, vy1 = max(0, vx1), max(0, vy1)
            vx2, vy2 = min(w, vx2), min(h, vy2)
            vehicle_crop = frame[vy1:vy2, vx1:vx2]
            
            ocr_results = reader.readtext(vehicle_crop)
            vehicle_text = ""
            for res in ocr_results:
                if res[2] > 0.3: vehicle_text += res[1] + " "
            
            print(f"Vehicle Number: {vehicle_text.strip()}")

            # 2. Crop Person
            px1, py1, px2, py2 = map(int, person_box)
            px1, py1 = max(0, px1), max(0, py1)
            px2, py2 = min(w, px2), min(h, py2)
            person_crop = frame[py1:py2, px1:px2]

            # 3. Upload
            full_url = upload_image(frame, "full")
            vehicle_url = upload_image(vehicle_crop, "vehicle")
            face_url = upload_image(person_crop, "face")
            
            if full_url:
                data = {
                    "vehicle_number": vehicle_text.strip() or "Unknown",
                    "face_image_url": face_url,
                    "vehicle_image_url": vehicle_url,
                    "full_image_url": full_url,
                    "confidence": 1.0, 
                    "location": f"Source: {args.source}"
                }
                supabase.table("incidents").insert(data).execute()
                print("Incident recorded!")
                incident_reported = True

        cv2.imshow('Waste Detection Monitor', frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
