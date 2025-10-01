from flask import Flask, render_template, Response, request, jsonify
import cv2
import serial
import time
import collections
from deepface import DeepFace
import speech_recognition as sr
import yt_dlp
import pygame
import os
import glob
import psutil
import datetime
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)



def init_db():
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        email TEXT UNIQUE,
        password TEXT
    )
    """)
    conn.commit()
    conn.close()

init_db()


SERIAL_PORT = "COM5"  
BAUD_RATE = 9600

try:
    arduino = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
    time.sleep(2)
    print(f"Connected to Arduino on {SERIAL_PORT}")
except serial.SerialException:
    print(f"Error: Could not connect to {SERIAL_PORT}")
    arduino = None  


camera = cv2.VideoCapture(0)
pygame.init()
pygame.mixer.init()

mood_music = {
    "happy": "Happy songs",
    "sad": "Sad songs",
    "angry": "Rock songs",
    "surprise": "Top trending songs",
    "fear": "Relaxing music",
    "disgust": "Chill beats",
    "neutral": "Soft pop songs"
}
music_playing = False
current_mood = "neutral"

import datetime


mood_log = []

def detect_mood():
    global current_mood
    emotions_detected = []
    start_time = time.time()

    while time.time() - start_time < 3:
        success, frame = camera.read()
        if not success:
            break
        try:
            result = DeepFace.analyze(frame, actions=['emotion'], enforce_detection=False)
            if result and isinstance(result, list):
                mood = result[0]['dominant_emotion']
                emotions_detected.append(mood)
        except Exception as e:
            print(f"DeepFace Error: {e}")

    if emotions_detected:
        most_common_mood = collections.Counter(emotions_detected).most_common(1)[0][0]
        current_mood = most_common_mood
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")  # Store timestamp

        
        mood_log.append({"time": timestamp, "mood": current_mood})

        print(f"Final Mood (3 sec avg): {current_mood} at {timestamp}")
        return current_mood
    else:
        print("No face detected consistently.")
        return "neutral"

def play_music_from_youtube(query):
    global music_playing

    pygame.mixer.quit() 
    pygame.mixer.init()  
    if os.path.exists("music.mp3"):
        try:
            os.remove("music.mp3")
            print("Old music file deleted.")
        except Exception as e:
            print(f"Error deleting old music file: {e}")
            return "Error deleting previous file."

    ydl_opts = {
        'format': 'bestaudio/best',
        'noplaylist': True,
        'quiet': True,
        'extractaudio': True,
        'outtmpl': 'music.%(ext)s',
        'ffmpeg_location': r'C:\ffmpeg\ffmpeg-2025-02-06-git-6da82b4485-full_build\bin',
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }],
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        search_query = f"ytsearch:{query} audio"
        try:
            info = ydl.extract_info(search_query, download=True)
            if 'entries' in info and len(info['entries']) > 0:
                video_title = info['entries'][0]['title']

                
                downloaded_files = glob.glob('music.*')
                if not downloaded_files:
                    print("Download failed: No music file found.")
                    return "Download failed."

                for file in downloaded_files:
                    if file.endswith('.mp3'):
                        os.rename(file, 'music.mp3')
                        break

                time.sleep(1)  

                pygame.mixer.init()
                pygame.mixer.music.load('music.mp3')
                pygame.mixer.music.play()
                music_playing = True

                print(f"Now Playing: {video_title}")
                return f"Now Playing: {video_title}"
            else:
                return "No music found."
        except Exception as e:
            print(f"Error: {e}")
            return "Music search failed."


def stop_music():
    global music_playing

    if pygame.mixer.music.get_busy():
        pygame.mixer.music.stop()
        pygame.mixer.quit()  
        pygame.mixer.init()  

    time.sleep(1) 
    def force_delete(file_path):
        for proc in psutil.process_iter(['pid', 'name']):
            try:
                for item in proc.open_files():
                    if file_path in item.path:
                        proc.terminate()  
                        time.sleep(1)  
            except Exception:
                continue  

        if os.path.exists(file_path):
            try:
                os.remove(file_path)
                print("Music file deleted successfully.")
            except Exception as e:
                print(f"Error deleting music file: {e}")

    force_delete("music.mp3")

    music_playing = False
    return "Music stopped."

def voice_command():
    recognizer = sr.Recognizer()
    with sr.Microphone() as source:
        print("Listening for a song or command...")
        recognizer.adjust_for_ambient_noise(source)
        try:
            audio = recognizer.listen(source, timeout=5)
            command = recognizer.recognize_google(audio).lower()
            print(f"User said: {command}")

            if "play" in command:
                for mood in mood_music.keys():
                    if mood in command:
                        return play_music_from_youtube(mood_music[mood])  
                
                return play_music_from_youtube(command.replace("play", "").strip())  

            elif any(word in command for word in ["stop", "pause"]):
                pygame.mixer.music.pause()
                return "Music paused."

            elif any(word in command for word in ["resume", "continue"]):
                pygame.mixer.music.unpause()
                return "Music resumed."

            return "Command not recognized."

        except sr.UnknownValueError:
            return "Could not understand the command."
        except sr.RequestError:
            return "Voice recognition request failed."
            
@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/change_light', methods=['POST'])
def change_light():
    
    global current_mood
    current_mood = detect_mood()
    mood_to_color = {
        "happy": "G",  
        "sad": "B",    
        "angry": "R",  
        "surprise": "B", 
        "fear": "R",   
        "disgust": "G",
        "neutral": "W" 
    }
    color_code = mood_to_color.get(current_mood, "W")

    if arduino:
        arduino.write(color_code.encode())
        print(f"Sent color: {color_code} for mood: {current_mood}")
        return jsonify({"mood": current_mood, "color": color_code})

    return jsonify({"error": "Arduino not connected"})
@app.route('/get_mood_log', methods=['GET'])
def get_mood_log():
    return jsonify(mood_log)


@app.route('/normal_light', methods=['POST'])
def normal_light():
    global current_mood
    current_mood = "neutral"
    if arduino:
        arduino.write(b'W')  
        return jsonify({"message": "Light reset to normal"})
    return jsonify({"error": "Arduino not connected"})

@app.route('/close_cam', methods=['POST'])
def close_cam():
    global camera
    if camera.isOpened():
        camera.release()
        print("Webcam Closed")
    return jsonify({"message": "Webcam closed"})

@app.route('/open_cam', methods=['POST'])
def open_cam():
    global camera
    if not camera.isOpened(): 
        camera.open(0)
        print("Webcam Opened")
    return jsonify({"message": "Webcam opened"})

def generate_frames():
    global camera
    while True:
        if not camera.isOpened():
            time.sleep(0.5)  
            continue
        
        success, frame = camera.read()
        if not success:
            continue 

        font = cv2.FONT_HERSHEY_SIMPLEX
        cv2.putText(frame, f"Mood: {current_mood}", (50, 50), font, 1, (0, 255, 0), 2, cv2.LINE_AA)
        _, buffer = cv2.imencode('.jpg', frame)
        frame_bytes = buffer.tobytes()
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
        
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "GET":
        return render_template('2signup.html')  

    data = request.json  
    username = data.get("username")
    email = data.get("email")
    password = data.get("password")

    if not username or not email or not password:
        return jsonify({"message": "All fields are required"}), 400

    hashed_password = generate_password_hash(password)

    try:
        conn = sqlite3.connect("users.db")
        cursor = conn.cursor()
        cursor.execute("INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                       (username, email, hashed_password))
        conn.commit()
        conn.close()
        return jsonify({"message": "Signup successful"}), 201
    except sqlite3.IntegrityError:
        return jsonify({"message": "Username or email already exists"}), 400


@app.route("/login", methods=["POST"])
def login():
    data = request.json
    username = data.get("username")
    password = data.get("password")

    if not username or not password:
        return jsonify({"message": "All fields are required"}), 400

    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute("SELECT password FROM users WHERE username = ?", (username,))
    user = cursor.fetchone()
    conn.close()

    if user and check_password_hash(user[0], password):
        return jsonify({"redirect": "/main"})
    else:
        return jsonify({"message": "Invalid username or password"}), 401

@app.route("/main")
def main_page():
    return render_template("main.html")      


@app.route('/play_music', methods=['POST'])
def play_music():
    return jsonify({"message": voice_command()})

@app.route('/stop_music', methods=['POST'])
def stop_music_route():
    return jsonify({"message": stop_music()})


@app.route('/')
def index():
    return render_template("1index.html")


if __name__ == "__main__":
    app.run(debug=True, use_reloader=False)