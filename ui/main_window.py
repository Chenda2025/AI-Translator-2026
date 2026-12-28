# ui/main_window.py
# -*- coding: utf-8 -*-
"""Khmer AI Video Dubber Pro - Interactive Timeline Editor (Real TTS & Draggable)"""

import os
import json
import shutil
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, QPoint
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, 
    QFileDialog, QProgressBar, QComboBox, QLineEdit, 
    QSlider, QSizePolicy, QTableWidget, QTableWidgetItem, QScrollArea,
    QHeaderView, QAbstractItemView
)

from engine.worker import DubWorker
from config.settings import load_settings, save_settings


# ==========================================
# CLASS: Draggable Audio Clip for Timeline
# ==========================================
class DraggableClip(QLabel):
    def __init__(self, text, parent, row_index, update_callback):
        super().__init__(text, parent)
        self.row_index = row_index
        self.update_callback = update_callback
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("background-color: #8b5cf6; border-radius: 5px; color: white; font-weight: bold; font-size: 10px;")
        self.dragging = False
        self.drag_start_pos = QPoint()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.dragging = True
            self.drag_start_pos = event.globalPosition().toPoint() - self.pos()
            self.setCursor(Qt.ClosedHandCursor)
            self.raise_()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.dragging:
            parent_widget = self.parentWidget()
            new_x = event.globalPosition().toPoint().x() - self.drag_start_pos.x()
            new_x = max(0, min(new_x, parent_widget.width() - self.width()))
            self.move(new_x, self.y())
            event.accept()

    def mouseReleaseEvent(self, event):
        if self.dragging and event.button() == Qt.LeftButton:
            self.dragging = False
            self.setCursor(Qt.ArrowCursor)
            if self.update_callback:
                self.update_callback(self, self.row_index, self.x())
            event.accept()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Khmer AI Dubber Pro UI")
        self.resize(1400, 950)

        self.video_path = None
        self.worker = None
        self.last_output_video = ""
        self.logo_path = ""
        self.video_queue = []
        self.queue_index = 0
        self.batch_running = False

        self.player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.audio_output.setVolume(1.0)
        self.player.setAudioOutput(self.audio_output)

        self._build_ui()
        self._apply_style()
        
        self.settings_data = load_settings()
        self.load_ui_settings()

    # ==================== UI BUILDING ====================
    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QHBoxLayout(root)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        sidebar = QWidget()
        sidebar.setFixedWidth(320)
        sidebar.setObjectName("sidebar")
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(20, 20, 20, 20)
        sidebar_layout.setSpacing(15)

        self.video_container = QWidget()
        self.video_container.setFixedHeight(250)
        self.video_container.setObjectName("videoContainer")
        video_layout = QVBoxLayout(self.video_container)
        video_layout.setContentsMargins(0, 0, 0, 0)
        
        self.video_widget = QVideoWidget()
        self.player.setVideoOutput(self.video_widget)
        self.video_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        video_layout.addWidget(self.video_widget)
        sidebar_layout.addWidget(self.video_container)

        self.path_label = QLabel("No video selected")
        self.path_label.setObjectName("filenameLabel")
        sidebar_layout.addWidget(self.path_label)

        ctrl_layout = QHBoxLayout()
        self.play_btn = QPushButton("▶")
        self.play_btn.clicked.connect(self.player.play)
        self.pause_btn = QPushButton("⏸")
        self.pause_btn.clicked.connect(self.player.pause)
        self.stop_btn = QPushButton("⏹")
        self.stop_btn.clicked.connect(self.player.stop)

        self.volume_slider = QSlider(Qt.Horizontal)
        self.volume_slider.setValue(100)
        self.volume_slider.valueChanged.connect(lambda v: self.audio_output.setVolume(v/100))

        ctrl_layout.addWidget(self.play_btn)
        ctrl_layout.addWidget(self.pause_btn)
        ctrl_layout.addWidget(self.stop_btn)
        ctrl_layout.addWidget(self.volume_slider)
        sidebar_layout.addLayout(ctrl_layout)

        sidebar_layout.addWidget(QLabel("Workspace Tools", objectName="sectionTitle"))
        
        tools_layout = QHBoxLayout()
        self.load_video_btn = QPushButton("Load Video")
        self.load_video_btn.clicked.connect(self.select_video)
        self.load_bgm_btn = QPushButton("Load BGM")
        self.load_bgm_btn.clicked.connect(self.select_logo) 
        tools_layout.addWidget(self.load_video_btn)
        tools_layout.addWidget(self.load_bgm_btn)
        sidebar_layout.addLayout(tools_layout)

        self.logo_label = QLabel("No logo selected")
        self.logo_label.setObjectName("smallLabel")
        sidebar_layout.addWidget(self.logo_label)

        self.badge_label = QLabel("BOI AI 🎬")
        self.badge_label.setObjectName("badgeLabel")
        sidebar_layout.addStretch()
        sidebar_layout.addWidget(self.badge_label)

        main_layout.addWidget(sidebar)

        content = QWidget()
        content.setObjectName("contentArea")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(20, 20, 20, 20)
        content_layout.setSpacing(15)

        subtitle_header = QHBoxLayout()
        subtitle_header.addWidget(QLabel("Subtitle Data", objectName="bigSectionTitle"))
        
        btn_layout = QHBoxLayout()
        self.add_btn = QPushButton("+ Add Text")
        self.edit_btn = QPushButton("✏️ Edit")
        self.delete_btn = QPushButton("🗑️ Delete")
        self.delete_btn.setObjectName("dangerButton")
        
        btn_layout.addWidget(self.add_btn)
        btn_layout.addWidget(self.edit_btn)
        btn_layout.addWidget(self.delete_btn)
        btn_layout.addSpacing(20)
        
        btn_layout.addWidget(QLabel("Set all voices to:"))
        self.set_male_btn = QPushButton("Male")
        self.set_male_btn.setObjectName("maleBtn")
        self.set_female_btn = QPushButton("Female")
        self.set_female_btn.setObjectName("femaleBtn")
        btn_layout.addWidget(self.set_male_btn)
        btn_layout.addWidget(self.set_female_btn)
        
        subtitle_header.addLayout(btn_layout)
        content_layout.addLayout(subtitle_header)

        self.subtitle_table = QTableWidget()
        self.subtitle_table.setColumnCount(6)
        self.subtitle_table.setHorizontalHeaderLabels([
            "#", "START", "END", "KHMER TEXT (EDITABLE)", "VOICE PROFILE", "AUDIO STATUS"
        ])
        self.subtitle_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.subtitle_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.subtitle_table.setFixedHeight(280) 
        content_layout.addWidget(self.subtitle_table)

        timeline_header = QHBoxLayout()
        timeline_header.addWidget(QLabel("Timeline Editor", objectName="bigSectionTitle"))
        
        timeline_tools = QHBoxLayout()
        timeline_tools.addWidget(QLabel("ZOOM:"))
        self.zoom_slider = QSlider(Qt.Horizontal)
        self.zoom_slider.setFixedWidth(120)
        timeline_tools.addWidget(self.zoom_slider)
        
        timeline_tools.addSpacing(30)
        self.lang_select = QComboBox()
        self.lang_select.addItems(["Khmer", "English"])
        timeline_tools.addWidget(self.lang_select)
        
        self.transcribe_btn = QPushButton("✨ Transcribe")
        self.transcribe_btn.setObjectName("greenBtn")
        self.transcribe_btn.clicked.connect(self.start_dub)
        timeline_tools.addWidget(self.transcribe_btn)
        
        self.gen_audio_btn = QPushButton("Generate Selected Audio")
        self.gen_audio_btn.setObjectName("secondaryButton")
        self.gen_audio_btn.clicked.connect(self.generate_selected_audio)
        timeline_tools.addWidget(self.gen_audio_btn)
        
        timeline_header.addLayout(timeline_tools)
        content_layout.addLayout(timeline_header)

        self.timeline_scroll = QScrollArea()
        self.timeline_scroll.setWidgetResizable(True)
        self.timeline_scroll.setFixedHeight(280)
        
        self.timeline_canvas = QWidget()
        self.timeline_canvas.setObjectName("timelineCanvas")
        tl_layout = QVBoxLayout(self.timeline_canvas)
        tl_layout.setContentsMargins(0, 0, 0, 0)
        tl_layout.setSpacing(5)
        
        self.ruler = QWidget()
        self.ruler.setFixedHeight(25)
        self.ruler.setObjectName("timelineRuler")
        ruler_layout = QHBoxLayout(self.ruler)
        ruler_layout.setContentsMargins(0, 0, 0, 0)
        for i in range(0, 300, 20):
            lbl = QLabel(f"{i}s")
            lbl.setFixedWidth(50)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setStyleSheet("color: #8892b0; font-size: 10px;")
            ruler_layout.addWidget(lbl)
        ruler_layout.addStretch()
        tl_layout.addWidget(self.ruler)

        self.tracks_container = QWidget()
        tracks_layout = QVBoxLayout(self.tracks_container)
        tracks_layout.setContentsMargins(0, 0, 0, 0)
        tracks_layout.setSpacing(2)
        
        def create_track_row(label):
            row = QWidget()
            row.setFixedHeight(45)
            row.setObjectName("trackRow")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            
            label_lbl = QLabel(label)
            label_lbl.setFixedWidth(60)
            label_lbl.setStyleSheet("color: #e6f1ff; font-weight: 600; font-size: 12px;")
            row_layout.addWidget(label_lbl)
            
            clip_area = QWidget()
            clip_area.setFixedHeight(45)
            clip_area.setStyleSheet("background: #16213e; border-radius: 4px; border: 1px solid #1e293b;")
            clip_layout = QHBoxLayout(clip_area)
            clip_layout.setContentsMargins(0, 0, 0, 0)
            clip_layout.setSpacing(0)
            
            absolute_container = QWidget(clip_area)
            absolute_container.setGeometry(0, 0, 6000, 45)
            
            row_layout.addWidget(clip_area)
            tracks_layout.addWidget(row)
            return row, absolute_container

        self.track_row_T1, self.timeline_T1 = create_track_row("T1")
        self.track_row_A1, self.timeline_A1 = create_track_row("A1")
        self.track_row_A2, self.timeline_A2 = create_track_row("A2")

        bgm_clip = DraggableClip("BGM.wav", self.timeline_A2, row_index=-1, update_callback=None)
        bgm_clip.setFixedSize(500, 30)
        bgm_clip.setStyleSheet("background-color: #3b82f6; border-radius: 5px; color: white; font-weight: bold; font-size: 10px;")
        bgm_clip.move(0, 7)

        tl_layout.addWidget(self.tracks_container)
        tl_layout.addStretch()

        self.timeline_scroll.setWidget(self.timeline_canvas)
        content_layout.addWidget(self.timeline_scroll)

        self.progress = QProgressBar()
        self.progress.setFixedHeight(10)
        self.progress.setValue(0)
        content_layout.addWidget(self.progress)

        bottom_layout = QHBoxLayout()
        self.out_dir = QLineEdit(str(Path("outputs").absolute()))
        self.out_dir.setReadOnly(True)
        bottom_layout.addWidget(QLabel("Output:"))
        bottom_layout.addWidget(self.out_dir)
        self.open_folder_btn = QPushButton("📂 Open Output")
        self.open_folder_btn.clicked.connect(self.open_output_folder)
        bottom_layout.addWidget(self.open_folder_btn)
        self.download_btn = QPushButton("⬇ Download Final")
        self.download_btn.clicked.connect(self.download_final_video)
        bottom_layout.addWidget(self.download_btn)
        content_layout.addLayout(bottom_layout)
        main_layout.addWidget(content)

    # ==================== STYLESHEET ====================
    def _apply_style(self):
        self.setStyleSheet("""
        QMainWindow { background-color: #0b1320; }
        #sidebar { background-color: #0f172a; border-right: 1px solid #1e293b; }
        #contentArea { background-color: #0b1320; }
        QLabel#filenameLabel { color: #8be9fd; font-size: 14px; font-weight: bold; margin-top: 5px; }
        QLabel#sectionTitle { color: #8892b0; font-size: 12px; font-weight: bold; margin-top: 10px; }
        QLabel#bigSectionTitle { color: #e6f1ff; font-size: 16px; font-weight: 800; }
        QLabel#badgeLabel { color: #ccd6f6; font-size: 20px; font-weight: 900; padding: 10px; background: #112240; border-radius: 10px; }
        QPushButton { background-color: #1a2b3c; border: 1px solid #334155; border-radius: 8px; color: #e6f1ff; padding: 8px 12px; font-weight: 600; font-size: 13px; }
        QPushButton:hover { background-color: #233554; border-color: #64ffda; }
        QPushButton#greenBtn { background-color: #10b981; border: none; color: white; }
        QPushButton#greenBtn:hover { background-color: #34d399; }
        QPushButton#dangerButton { background-color: #dc2626; border: none; }
        QPushButton#dangerButton:hover { background-color: #f87171; }
        QPushButton#maleBtn { background-color: #8b5cf6; border: none; color: white; padding: 5px 15px;}
        QPushButton#femaleBtn { background-color: #ec4899; border: none; color: white; padding: 5px 15px;}
        QTableWidget { background-color: #16213e; border: 1px solid #1e293b; border-radius: 10px; color: #ccd6f6; gridline-color: #1e293b; }
        QTableWidget::item { padding: 8px; }
        QHeaderView::section { background-color: #0f172a; color: #8892b0; border: none; padding: 8px; font-weight: bold; }
        #videoContainer { background-color: #000000; border-radius: 12px; border: 2px solid #1e293b; overflow: hidden; }
        #timelineCanvas { background-color: #16213e; border-radius: 10px; border: 1px solid #1e293b; }
        #timelineRuler { background-color: #0f172a; border-bottom: 1px solid #1e293b; }
        #trackRow { border-bottom: 1px solid #1e293b; }
        QSlider::groove:horizontal { height: 4px; background: #1e293b; border-radius: 2px; }
        QSlider::handle:horizontal { background: #64ffda; width: 12px; margin: -4px 0; border-radius: 6px; }
        QProgressBar { border: none; border-radius: 5px; background: #1e293b; }
        QProgressBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8b5cf6, stop:1 #64ffda); border-radius: 5px; }
        QLineEdit { background: #16213e; border: 1px solid #1e293b; border-radius: 6px; padding: 5px; color: white; }
        """)

    # ==================== CORE LOGIC ====================
    def log(self, msg):
        print(f"[LOG] {msg}")

    def select_video(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select video", "", "Video (*.mp4 *.mov *.mkv *.avi *.webm)"
        )
        if path:
            self.video_path = path
            self.path_label.setText(Path(path).name)
            self.player.setSource(QUrl.fromLocalFile(path))

    def select_logo(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Logo/BGM", "", "Image/Audio Files (*.png *.jpg *.jpeg *.wav *.mp3)"
        )
        if path:
            self.logo_path = path
            self.logo_label.setText(Path(path).name)

    # ==========================================
    # 🌟 UPDATE TIMELINE WITH REAL DATA (FIXED PATH)
    # ==========================================
    def update_timeline_with_audio(self):
        json_path = Path("outputs/segments_khmer.json")
        if not json_path.exists():
            self.log("⏳ No subtitle JSON found. Skipping timeline update.")
            return

        for child in self.timeline_A1.children():
            if isinstance(child, DraggableClip):
                child.deleteLater()

        data = json.loads(json_path.read_text(encoding="utf-8"))
        self.log(f"🎬 JSON loaded successfully. Found {len(data)} segments.")
        
        tts_dir = Path("outputs") / "tts_segments"
        found_audio = 0
        
        for i, seg in enumerate(data):
            # 1. Find the actual MP3 file generated by the Backend
            audio_file = tts_dir / f"seg_{i:04d}.mp3"
            
            if not audio_file.exists():
                self.log(f"⚠️ MISSING AUDIO FILE: {audio_file}")
                continue
            found_audio += 1
            
            try:
                start_sec = float(seg.get("start", 0))
                end_sec = float(seg.get("end", 20))
            except:
                continue
            
            duration_sec = end_sec - start_sec
            if duration_sec <= 0: duration_sec = 2
            
            start_x = int(start_sec * 20)
            width = int(duration_sec * 20)

            clip = DraggableClip(
                f"Seg {i+1}", 
                self.timeline_A1, 
                row_index=i, 
                update_callback=self.sync_subtitle_table_from_timeline
            )
            clip.setFixedSize(width, 30)
            clip.move(start_x, 7)
            
            btn = self.subtitle_table.cellWidget(i, 5)
            if btn:
                btn.setText("✅ MP3")
        
        if found_audio > 0:
            self.log(f"✅ Successfully loaded {found_audio} audio clips into timeline.")
        else:
            self.log("❌ ERROR: Found 0 audio files to load. Check TTS generation.")

    def sync_subtitle_table_from_timeline(self, clip, row_index, new_x):
        if row_index < 0:
            return
        new_start = new_x / 20.0
        duration = clip.width() / 20.0
        new_end = new_start + duration
        
        self.subtitle_table.item(row_index, 1).setText(f"{new_start:.2f}")
        self.subtitle_table.item(row_index, 2).setText(f"{new_end:.2f}")
        self.log(f"Updated Seg {row_index+1}: Start {new_start:.2f}s, End {new_end:.2f}s")

    def load_subtitles(self):
        path = Path("outputs/segments_khmer.json")
        if not path.exists():
            return
        data = json.loads(path.read_text(encoding="utf-8"))
        self.subtitle_table.setRowCount(len(data))
        for row, seg in enumerate(data):
            self.subtitle_table.setItem(row, 0, QTableWidgetItem(str(row+1)))
            self.subtitle_table.setItem(row, 1, QTableWidgetItem(str(seg.get("start", ""))))
            self.subtitle_table.setItem(row, 2, QTableWidgetItem(str(seg.get("end", ""))))
            
            khmer_text = seg.get("khmer_text") or seg.get("translated_text") or ""
            text_item = QTableWidgetItem(khmer_text)
            text_item.setFlags(text_item.flags() | Qt.ItemIsEditable)
            self.subtitle_table.setItem(row, 3, text_item)
            
            voice_combobox = QComboBox()
            voice_combobox.addItems(["Male (Piseth)", "Female (Sreymom)"])
            self.subtitle_table.setCellWidget(row, 4, voice_combobox)
            
            aud_btn = QPushButton("⏳ Pending")
            aud_btn.setStyleSheet("background: #1e293b; border: none; color: #8892b0;")
            self.subtitle_table.setCellWidget(row, 5, aud_btn)

        self.update_timeline_with_audio()

    def start_dub(self):
        if not self.video_path:
            self.log("Please select a video first!")
            return
        self.log("🚀 Starting Khmer Dub...")
        self.save_ui_settings()
        self.worker = DubWorker(self.video_path, self._make_worker_options())
        self.worker.log_signal.connect(self.log)
        self.worker.progress_signal.connect(self.progress.setValue)
        self.worker.done_signal.connect(self._done)
        self.worker.start()

    def _done(self, output):
        self.last_output_video = output or ""
        if self.last_output_video and os.path.exists(self.last_output_video):
            self.log("✅ Done: " + self.last_output_video)
            self.progress.setValue(100)
            self.player.setSource(QUrl.fromLocalFile(self.last_output_video))
            self.player.play()
            self.load_subtitles() # Render Timeline again
        else:
            self.log("❌ Generation failed. No video output produced.")
        
        self.transcribe_btn.setEnabled(True)

    # ==========================================
    # 🎬 GENERATE SELECTED AUDIO LOGIC (FIXED BTN)
    # ==========================================
    def generate_selected_audio(self):
        if not self.video_path:
            self.log("សូមជ្រើសវីដេអូសិន")
            return
        
        rows = self.subtitle_table.rowCount()
        data = []
        for row in range(rows):
            start_item = self.subtitle_table.item(row, 1)
            end_item = self.subtitle_table.item(row, 2)
            text_item = self.subtitle_table.item(row, 3)
            if start_item and end_item and text_item:
                data.append({
                    "start": start_item.text(),
                    "end": end_item.text(),
                    "khmer_text": text_item.text(),
                })
        
        Path("outputs").mkdir(parents=True, exist_ok=True)
        json_path = Path("outputs/segments_khmer.json")
        json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        self.log("✅ រក្សាទុកពេលវេលាថ្មីទៅក្នុង JSON រួចរាល់")

        self.save_ui_settings()
        self.transcribe_btn.setEnabled(False)
        self.progress.setValue(0)
        self.log("🎬 ចាប់ផ្ដើមបង្កើតសំឡេងឡើងវិញតាមពេលវេលាថ្មី...")
        
        options = self._make_worker_options()
        options["skip_transcribe"] = True
        options["skip_translate"] = True
        options["use_saved_segments"] = True
        
        self.worker = DubWorker(self.video_path, options)
        self.worker.log_signal.connect(self.log)
        self.worker.progress_signal.connect(self.progress.setValue)
        self.worker.done_signal.connect(self._done)
        self.worker.start()

    def _make_worker_options(self):
        return {
            "output_dir": self.out_dir.text(),
            "selected_voice": "km-KH-PisethNeural", 
            "logo_path": self.logo_path,
            "burn_subtitles": True,
        }

    def open_output_folder(self):
        folder = self.out_dir.text()
        if os.path.exists(folder):
            os.startfile(folder)

    def download_final_video(self):
        if not self.last_output_video or not os.path.exists(self.last_output_video):
            self.log("No final video found")
            return
        save_path, _ = QFileDialog.getSaveFileName(self, "Save Video", "dubbed_video.mp4", "MP4 (*.mp4)")
        if save_path:
            shutil.copy2(self.last_output_video, save_path)
            self.log("✅ Saved to: " + save_path)

    def save_ui_settings(self):
        try:
            save_settings({
                "video_path": self.video_path,
                "logo_path": self.logo_path,
            })
        except: pass

    def load_ui_settings(self):
        try:
            data = self.settings_data or {}
            self.video_path = data.get("video_path")
            if self.video_path and os.path.exists(self.video_path):
                self.path_label.setText(Path(self.video_path).name)
                self.player.setSource(QUrl.fromLocalFile(self.video_path))
            self.logo_path = data.get("logo_path", "")
            if self.logo_path:
                self.logo_label.setText(Path(self.logo_path).name)
        except: pass

    def closeEvent(self, event):
        self.save_ui_settings()
        self.player.stop()
        event.accept()