import cv2
import time
import os
from gtts import gTTS
import pygame
import mediapipe as mp

camera_index = 0

# Objek VideoCapture
cap = cv2.VideoCapture(camera_index)
COOLDOWN_TIME = 2.5 
SPEECH_LANG = "en" 

GESTURES = {
    "PALM": ("hello everyone", "hello_everyone.mp3"),
    "INDEX": ("let me introduce myself", "let_me_introduce_myself.mp3"),
    "FOUR": ("my name is Darma", "my_name_is_darma.mp3"),
    "ROCK": ("I'm a mechatronics engineering student", "im_a_mechatronics_engineering_student.mp3"),
    "FIST": ("see you ", "see_u.mp3"),
    "PINKY": ("thank you", "THANK YOU.mp3"),
}

# ----------------- Menyiapkan Audio (Generasi TTS) -----------------
# Hanya membuat file audio jika belum ada
for _, (text, fname) in GESTURES.items():
    if not os.path.exists(fname):
        print(f"Generating audio for: {text}")
        try:
            # Menggunakan SPEECH_LANG yang baru ("en")
            tts = gTTS(text, lang=SPEECH_LANG)
            tts.save(fname)
        except Exception as e:
            print(f"Error generating TTS for {text}: {e}")
            
# Inisialisasi mixer Pygame untuk memutar audio
pygame.mixer.init()

def play_audio(fname):
    """Memuat dan memainkan file audio menggunakan Pygame mixer."""
    try:
        if not pygame.mixer.music.get_busy():
            pygame.mixer.music.load(fname)
            pygame.mixer.music.play()
    except pygame.error as e:
        # Menangkap error jika file audio gagal dimuat/diputar
        print(f"Error playing audio {fname}: {e}")

# ----------------- MediaPipe Setup -----------------
mp_hands = mp.solutions.hands
# Inisialisasi model Hands untuk deteksi dan pelacakan tangan tunggal
hands = mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.5, min_tracking_confidence=0.5)
mp_draw = mp.solutions.drawing_utils

# ----------------- Kamera Setup -----------------
cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
# Atur resolusi frame untuk performa yang lebih baik
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

# ----------------- Fungsi bantu -----------------
def fingers_status(lm, handedness_label):
    """Menentukan apakah setiap jari terbuka (True) atau tertutup (False)."""
    status = {}
    tips = [4, 8, 12, 16, 20] # Ujung jari (landmarks)
    pips = [3, 6, 10, 14, 18] # Sendi bawah (proximal/intermediate phalanges)

    # Logika jempol: berdasarkan posisi X relatif (kiri/kanan)
    if handedness_label == "Right":
        status["THUMB"] = lm[tips[0]].x < lm[pips[0]].x # Jempol kanan terbuka jika ujungnya di kiri sendi bawah
    else:
        status["THUMB"] = lm[tips[0]].x > lm[pips[0]].x # Jempol kiri terbuka jika ujungnya di kanan sendi bawah

    # Logika jari lain: berdasarkan posisi Y relatif (atas/bawah)
    status["INDEX"] = lm[tips[1]].y < lm[pips[1]].y
    status["MIDDLE"] = lm[tips[2]].y < lm[pips[2]].y
    status["RING"] = lm[tips[3]].y < lm[pips[3]].y
    status["PINKY"] = lm[tips[4]].y < lm[pips[4]].y
    return status

def detect_gesture(status):
    """Mendeteksi gerakan tangan berdasarkan status jari."""
    t = status
    count = sum([t["THUMB"], t["INDEX"], t["MIDDLE"], t["RING"], t["PINKY"]])

    if count == 0:
        return "FIST"
    if count == 5:
        return "PALM"
    # Angka 4: Semua jari selain jempol terbuka
    if (t["INDEX"] and t["MIDDLE"] and t["RING"] and t["PINKY"]) and not t["THUMB"]:
        return "FOUR"
    # Jari telunjuk: Hanya telunjuk terbuka
    if t["INDEX"] and not (t["MIDDLE"] or t["RING"] or t["PINKY"] or t["THUMB"]):
        return "INDEX"
    # Jari kelingking: Hanya kelingking terbuka
    if t["PINKY"] and not (t["INDEX"] or t["MIDDLE"] or t["RING"] or t["THUMB"]):
        return "PINKY"
    # Rock (index dan pinky)
    if t["INDEX"] and t["PINKY"] and not (t["MIDDLE"] or t["RING"]):
        return "ROCK"
    return None

def draw_text_with_outline(frame, text, pos, font, initial_scale, color, thickness, outline_color=(0, 0, 0), outline_thickness=3, padding_x=40):
    """Menulis teks dengan outline (stroke) agar terlihat jelas di semua latar belakang,
    dan menyesuaikan ukuran teks agar tidak melebihi batas lebar frame kamera.
    """
    h, w, _ = frame.shape
    current_scale = initial_scale
    start_x, start_y = pos
    
    # Dynamic scaling logic: Kurangi skala hingga teks muat di dalam lebar frame
    while True:
        # Dapatkan ukuran teks saat ini
        (text_width, text_height), baseline = cv2.getTextSize(text, font, current_scale, thickness + 1)
        
        # Periksa apakah teks muat di dalam batas (lebar frame - padding total)
        if (start_x + text_width) <= w - padding_x:
            break
        
        current_scale *= 0.95 # Kurangi skala sebesar 5%
        if current_scale < 0.5: # Batas aman agar teks tidak terlalu kecil
            current_scale = 0.5
            break
            
    # Gunakan skala akhir yang telah dihitung
    scale = current_scale

    # Gambar outline (stroke)
    for dx in range(-outline_thickness, outline_thickness + 1):
        for dy in range(-outline_thickness, outline_thickness + 1):
            if dx != 0 or dy != 0:
                cv2.putText(frame, text, (start_x + dx, start_y + dy), font, scale, outline_color, thickness)
    # Gambar teks utama
    cv2.putText(frame, text, (start_x, start_y), font, scale, color, thickness + 1)


# ----------------- Main Loop -----------------
last_detected = None
last_played = {}
display_text = ""

while True:
    ret, frame = cap.read()
    if not ret:
        print("Tidak bisa membuka kamera. Coba ganti CAM_INDEX di awal skrip.")
        break

    # Balik frame agar terasa lebih natural seperti cermin
    frame = cv2.flip(frame, 1)

    frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    res = hands.process(frame_rgb)

    gesture = None
    handedness_label = "Right"
    now = time.time()

    if res.multi_hand_landmarks and res.multi_handedness:
        # Asumsi hanya mendeteksi 1 tangan (indeks 0)
        hand_landmarks = res.multi_hand_landmarks[0]
        # Label tangan (Kanan/Kiri)
        handedness_label = res.multi_handedness[0].classification[0].label
        # Gambar landmarks dan koneksi
        mp_draw.draw_landmarks(frame, hand_landmarks, mp_hands.HAND_CONNECTIONS)

        # Deteksi gerakan
        status = fingers_status(hand_landmarks.landmark, handedness_label)
        gesture = detect_gesture(status)

        # Gambar kotak pembatas di sekitar tangan
        h, w, _ = frame.shape
        xs = [int(lm.x * w) for lm in hand_landmarks.landmark]
        ys = [int(lm.y * h) for lm in hand_landmarks.landmark]
        x1, y1, x2, y2 = min(xs), min(ys), max(xs), max(ys)
        cv2.rectangle(frame, (x1-10, y1-10), (x2+10, y2+10), (255, 0, 0), 2)

    
    # Logic untuk memicu audio dan teks
    if gesture and gesture in GESTURES:
        if now - last_played.get(gesture, 0) > COOLDOWN_TIME:
            # Gerakan terdeteksi dan cooldown sudah berlalu
            text, audio = GESTURES[gesture]
            display_text = text
            play_audio(audio)
            last_played[gesture] = now
        
        # Selalu update last_detected untuk cooldown-check berikutnya
        last_detected = gesture
    
    # Jika tidak ada gerakan terdeteksi, reset status
    elif gesture is None:
        # Jika tangan terdeteksi tetapi gerakan tidak dikenali, biarkan last_detected tetap,
        # tetapi jika tangan hilang sama sekali (res.multi_hand_landmarks kosong),
        # last_detected akan ter-reset pada frame berikutnya jika tangan muncul lagi.
        pass


    # Tampilkan teks hasil deteksi
    if display_text:
        # Memanggil fungsi yang sudah diperbarui. initial_scale 1.5 akan disesuaikan jika terlalu panjang.
        draw_text_with_outline(frame, display_text, (50, 80),
                               cv2.FONT_HERSHEY_SIMPLEX, 1.5,
                               (0, 255, 0), 3, outline_color=(0, 0, 0), outline_thickness=3)

    cv2.imshow("Hand Sign Language Detection", frame)

    # Keluar dari loop jika menekan 'q'
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

# Cleanup
cap.release()
cv2.destroyAllWindows()
