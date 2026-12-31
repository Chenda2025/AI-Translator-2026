(function () {
    'use strict';

    const STORAGE_KEY = 'aiVideoProLang';
    const DEFAULT_LANG = 'en';

    // Explicit key-based translations for Dashboard, Story Studio, Subtitle Studio, Settings
    const DICT = {
        en: {
            // Brand & Sidebar
            'brand.subtitle': 'Unified Studio',
            'profile.role': 'Creator Workspace',
            'search.placeholder': 'Filter tools...',
            'nav.group.overview': 'Overview',
            'nav.group.ai_studio': 'AI Studio',
            'nav.group.audio_dub': 'Dubbing & Audio',
            'nav.group.utilities': 'Video & Text Utilities',
            'nav.home': 'Dashboard Home',
            'nav.translate': 'Video Translation',
            'nav.story': 'Story & Prompts',
            'nav.recap': 'Movie Recap',
            'nav.subtitle': 'Voice to Subtitle',
            'nav.dub': 'Video Dubber',
            'nav.tts': 'TTS Tool',
            'nav.sync': 'Lip Sync Tool',
            'nav.extract': 'Extract Text',
            'nav.split': 'Split Tool',
            'nav.youtube': 'YouTube Downloader',
            'sidebar.gemini_model': 'Gemini Model',
            'sidebar.settings': 'Settings & Gemini',
            'sidebar.language': 'Language',

            // Dashboard Home
            'hero.eyebrow': 'All-in-One Creator Workspace',
            'hero.title': 'AI Video Pro Dashboard',
            'stat.extract': 'Texts Extracted',
            'stat.tts': 'Audio Generated',
            'stat.videos': 'Videos Processed',
            'stat.youtube': 'YouTube Downloads',
            'home.tools_heading': 'Available Studio Tools',
            'filter.all': 'All Tools (3)',
            'filter.ai_studio': 'AI Studio',
            'filter.audio_dub': 'Dubbing & Audio',
            'filter.utilities': 'Utilities',
            'card.open_tool': 'Open Tool',

            // Tool Descriptions
            'tool.translate.title': 'AI Video Translation',
            'tool.translate.sub': 'Auto-transcribe, translate (KM / EN / ZH / TH / VI), mute original audio, dub AI voice & export MP4',
            'tool.story.title': 'AI Story & Visual Prompts',
            'tool.story.sub': 'Generate stories, Master Prompts & 10s Video Extend chains from YouTube, TikTok, or video',
            'tool.recap.title': 'AI Movie Recap & Analysis',
            'tool.recap.sub': 'Deep story analysis, plot explanations, and ready-to-voice movie recap scripts',
            'tool.subtitle.title': 'Voice to Subtitle (CapCut)',
            'tool.subtitle.sub': 'Convert voice, audio, or video into accurate timestamped SRT/VTT subtitles for CapCut',
            'tool.dub.title': 'Video Dubber',
            'tool.dub.sub': 'Dub Khmer voice over any video with timeline sync, voiceover & audio effects',
            'tool.tts.title': 'Text to Speech',
            'tool.tts.sub': 'Convert Khmer or multilingual text into natural AI voiceover audio',
            'tool.sync.title': 'Lip Sync & Audio Sync',
            'tool.sync.sub': 'Adjust audio delay, speed, and lip sync so voice aligns tightly with video',
            'tool.extract.title': 'Extract Text',
            'tool.extract.sub': 'Extract Chinese or spoken text from any video with accurate timestamps',
            'tool.split.title': 'Split Text to JSON',
            'tool.split.sub': 'Split long scripts into short chunks or JSON segments for TTS and dubbing',
            'tool.youtube.title': 'YouTube Downloader',
            'tool.youtube.sub': 'Download YouTube videos cleanly as MP4 up to 1080p/4K using yt-dlp',

            // Settings Dialog
            'settings.title': 'Settings',
            'settings.api_key': 'Gemini API Key',
            'settings.api_key_placeholder': 'AIza...',
            'settings.api_key_hint': 'Saved securely in local config.json.',
            'settings.model_label': 'Gemini Model',
            'settings.voice_label': 'Default Narrator Voice',
            'settings.voxcpm_title': 'VoxCPM 2 Voice Server',
            'settings.voxcpm_endpoint': 'API Endpoint URL',
            'settings.voxcpm_mode': 'Execution Mode',
            'settings.test_voice': 'Test',
            'settings.test_gemini': 'Test',
            'settings.cancel': 'Cancel',
            'settings.save': 'Save',

            // Subtitle Studio
            'sub.strip_desc': 'Convert voice or video into accurate timestamped subtitles for CapCut',
            'sub.step1': 'Source',
            'sub.step2': 'Process',
            'sub.step3': 'Export SRT',
            'sub.step1_heading': 'Step 1: Choose Audio or Video Source',
            'sub.step2_heading': 'Step 2: Configure Subtitle Format',
            'sub.drop_audio_title': 'Click or drag & drop an audio file',
            'sub.drop_audio_sub': 'Supports MP3, WAV, M4A, AAC, FLAC, OGG (max 200MB)',
            'sub.drop_video_title': 'Click or drag & drop a video file',
            'sub.drop_video_sub': 'Audio will be extracted automatically from your video',
            'sub.link_label': 'YouTube or TikTok Video URL',
            'sub.check_btn': 'Check',
            'sub.remove_btn': 'Remove',
            'sub.audio_lang': 'Original Audio Language',
            'sub.sub_mode': 'Subtitle Mode',
            'sub.pacing_mode': 'Sentence Pacing (CapCut)',
            'sub.generate_btn': 'Generate CapCut Subtitles',
            'sub.processing_title': 'Transcribing & aligning subtitles...',
            'sub.processing_sub': 'AI is listening and generating accurate timestamps...',
            'sub.done_badge': 'Subtitles Generated',
            'sub.reset_btn': 'New File',
            'sub.search_placeholder': 'Search subtitles...',
            'sub.add_row': 'Add Row',
            'sub.copy_all': 'Copy All',

            // Story Studio
            'story.strip_desc': 'Generate Master Prompts, 10s Video Extend Chains & Bilingual Voiceovers (EN & KH)',
            'story.step1': 'Source',
            'story.step2': 'Generate',
            'story.step3': 'Scenes & Voice',
            'story.step1_heading': 'Video Source',
            'story.step2_heading': 'Prompt Settings',
            'story.link_label': 'YouTube (Shorts / Videos) or TikTok URL',
            'story.link_hint': 'Paste a link for AI to analyze and build a seamless 10s Extend Prompt chain.',
            'story.drop_title': 'Click or drag & drop a video file',
            'story.drop_sub': 'Select a video file from your computer',
            'story.topic_label': 'Enter your story idea, outline, or source text',
            'story.topic_placeholder': 'Example: African wildlife documentary about survival in the dry season...',
            'story.duration_label': 'Duration',
            'story.mode_label': 'Format',
            'story.tone_label': 'Style',
            'story.target_label': 'AI Model',
            'story.notes_label': 'Notes',
            'story.optional_tag': 'Optional',
            'story.notes_placeholder': 'Add story length, pacing, or ending notes...',
            'story.generate_btn': 'Generate',
            'story.mode.extend': '10s Extend Chain',
            'story.mode.visual': 'Scene Prompts + Full Story',
            'story.mode.shorts': 'Viral Shorts (60s)',
            'story.mode.novel': 'Novel Chapters & Plot',
            'story.tone.cinematic': 'Cinematic & Epic',
            'story.tone.mystery': 'Mystery & Thriller',
            'story.tone.action': 'Action & High-Energy',
            'story.tone.emotional': 'Emotional',
            'story.tone.humor': 'Humorous & Viral',
            'story.tone.fantasy': 'Fantasy & Sci-Fi',
            'story.target.flow': 'Flow AI / FLUX.1',
            'story.target.all': 'All Models (Flow · Runway · Kling)',
            'story.target.runway': 'Runway Gen-3 Alpha',
            'story.target.kling': 'Kling AI 1.5 / 2.0',
            'story.target.luma': 'Luma / Hailuo MiniMax',
            'story.target.sora': 'OpenAI Sora / Pika 2.0',
            'story.target.midjourney': 'Midjourney v6.1',
            'story.processing_title': 'Generating Prompts...',
            'story.processing_hint': 'Building Master Prompt & 10s Extend Chain',
            'story.progress_label': 'Progress',
            'story.processing_sub': 'Preparing AI pipeline...',
            'story.stage1': 'Analyze Source',
            'story.stage2': 'Write Prompts',
            'story.stage3': 'Finalize',
            'story.auto_retry_note': 'Auto-retries automatically if Gemini is busy',
            'story.res_ready': 'Ready',
            'story.res_scenes': 'Scenes',
            'story.btn_dubber': 'Video Dubber',
            'story.btn_new': 'New',
            'story.toolbar_copy': 'Copy',
            'story.toolbar_export': 'Export',
            'story.btn_copy_master': 'Master Prompt',
            'story.btn_copy_chain': '10s Chain',
            'story.master_desc': 'Use this Master Prompt to lock cinematography, color grading, and lighting across every 10s clip:',
            'story.per_scene_vo': 'Per-Scene Voiceover',
            'story.default_lang': 'Voice Language:',
            'story.tts_heading': 'Generate Full Story Narration (Khmer & English TTS)',
            'story.tts_lang_label': 'Select Voice Language',
            'story.tts_engine_label': 'Voice Engine',
            'story.tts_speed_label': 'Speed',
            'story.tts_gen_btn': 'Generate Full Story Audio',
            'story.moral_title': 'Moral Lesson & Key Takeaway:',

            // Movie Recap Studio
            'recap.badge_title': 'AI Movie Recap',
            'recap.step1': 'Source',
            'recap.step2': 'Analyze',
            'recap.step3': 'Script & Voice',
            'recap.input_heading': 'Source & Settings',
            'recap.tab_video': 'Video / Audio',
            'recap.tab_text': 'Text / Script',
            'recap.drop_title': 'Click or drag & drop video / audio',
            'recap.drop_sub': 'Supports up to 2GB media files',
            'recap.text_label': 'Paste story text, subtitles, or transcript',
            'recap.text_placeholder': 'Paste plot summary, SRT, or transcript for AI to analyze and recap...',
            'recap.model_label': 'AI Model',
            'recap.tone_label': 'Style',
            'recap.tone.engaging': 'Engaging (YouTube)',
            'recap.tone.dramatic': 'Suspense & Thriller',
            'recap.tone.philosophical': 'Deep & Philosophical',
            'recap.tone.humorous': 'Fun & Humorous',
            'recap.tone.fast_paced': 'Fast & Short (Reels)',
            'recap.notes_label': 'Notes',
            'recap.notes_placeholder': 'e.g. Focus on the main character, explain the ending clearly...',
            'recap.analyze_btn': 'Analyze & Recap',
            'recap.uploading': 'Uploading & preparing data...',
            'recap.alert_no_file': 'Please select a video or audio file first!',
            'recap.alert_no_text': 'Please enter story text or transcript first!',
            'recap.results_heading': 'Analysis & Recap Script',
            'recap.status_waiting': 'Ready',
            'recap.done_badge': 'Completed',
            'recap.empty_title': 'No analysis yet',
            'recap.empty_sub': 'Upload a video/audio file or paste a transcript on the left, then click Analyze & Recap.',
            'recap.chip_meaning': 'Story Meaning',
            'recap.chip_timeline': 'Scene Timeline',
            'recap.chip_voice': 'Khmer Voiceover',
            'recap.copy_script': 'Copy Script',
            'recap.copied_toast': 'Script copied to clipboard!',
            'recap.tab_overview': 'Story & Meaning',
            'recap.tab_timeline': 'Scene Timeline',
            'recap.tab_script': 'Script & Voice',
            'recap.meaning_title': 'Story Meaning & Subtext',
            'recap.moral_title': 'Moral Lesson',
            'recap.characters_title': 'Key Characters',
            'recap.twists_title': 'Plot Twists',
            'recap.script_title': 'Full Recap Script',
            'recap.script_placeholder': 'Movie recap script...',
            'recap.tts_title': 'Khmer TTS Voiceover',
            'recap.gen_voice_btn': 'Generate Voice',
            'recap.audio_ready': 'Voiceover Ready',

            // AI Video Translation Studio
            'tr.badge_title': 'AI Video Translation',
            'tr.step1': 'Video',
            'tr.step2': 'Translate',
            'tr.step3': 'AI Dub',
            'tr.step4': 'Export MP4',
            'tr.source_heading': 'Video Source',
            'tr.tab_upload': 'Upload Video',
            'tr.tab_url': 'YouTube / TikTok URL',
            'tr.drop_title': 'Click or drag & drop video file',
            'tr.drop_sub': 'Original audio will be muted and replaced with AI voice',
            'tr.url_label': 'YouTube or TikTok Video URL',
            'tr.url_note': 'System automatically downloads video, transcribes speech, translates, dubs AI voice, and exports MP4.',
            'tr.settings_heading': 'Translation Settings',
            'tr.mute_orig_badge': 'Mute Original',
            'tr.keep_bgm_badge': 'Keep BGM & SFX',
            'tr.audio_mix_label': 'Background Sound',
            'tr.mix.keep_bgm': 'Keep BGM & SFX (Replace Speaker)',
            'tr.mix.duck_original': 'Soft Original Audio (Voiceover)',
            'tr.mix.mute_original': 'Mute Original (Voice Only)',
            'tr.source_lang': 'Source Language',
            'tr.target_lang': 'Translate To',
            'tr.lang.auto': 'Auto-Detect',
            'tr.lang.km': 'Khmer (ខ្មែរ)',
            'tr.lang.en': 'English',
            'tr.lang.zh': 'Chinese (中文)',
            'tr.lang.th': 'Thai (ไทย)',
            'tr.lang.vi': 'Vietnamese (Tiếng Việt)',
            'tr.voice_label': 'AI Voice (Multi-Speaker)',
            'tr.voice_auto': 'Auto Multi',
            'tr.voice_female': 'Female',
            'tr.voice_male': 'Male',
            'tr.age_label': 'Voice Age (Child / Adult / Elder)',
            'tr.age.auto': 'Auto Detect Age (Child / Adult / Elder)',
            'tr.age.child': 'Child / Young (ក្មេង)',
            'tr.age.adult': 'Adult (ពេញវ័យ)',
            'tr.age.elder': 'Elder / Mature (ចាស់)',
            'tr.engine_label': 'Voice Engine',
            'tr.engine.edge': 'Edge TTS (Fast + Age Shaping)',
            'tr.engine.voxcpm': 'VoxCPM 2 (Human-like / Voice Clone)',
            'tr.voxcpm_clone_title': 'VoxCPM 2 Voice Clone Sample (Optional, 15–30s)',
            'tr.style_label': 'Speaking Style (Cambodian Tone)',
            'tr.style.natural': 'Casual Daily Khmer (Natural)',
            'tr.style.storytelling': 'Storytelling / Movie Recap',
            'tr.style.polite': 'Polite / Respectful',
            'tr.style.fun': 'Fun / TikTok Energetic',
            'tr.speed_label': 'Voice Speed',
            'tr.studio_master': 'Studio Warmth',
            'tr.studio_master_sub': 'Natural EQ & voice',
            'tr.burn_subs': 'Burn Subtitles',
            'tr.burn_subs_sub': 'Render captions on MP4',
            'tr.dual_subs': 'Dual Subtitles',
            'tr.dual_subs_sub': 'Original + Translated',
            'tr.start_btn': 'Translate Video',
            'tr.processing_title': 'Translating & Dubbing Video...',
            'tr.processing_hint': 'Transcribing, translating, synthesizing AI voice, and rendering MP4',
            'tr.dl_mp4': 'Download Translated MP4',
            'tr.dl_mp3': 'Download Dubbed Audio (MP3)',
            'tr.editor_heading': 'Translation Timeline',
            'tr.redub_btn': 'Re-Dub & Export',
            'tr.err_no_source': 'Please upload a video file or enter a YouTube / TikTok URL first.',
            'tr.done_toast': 'Video translated & dubbed successfully!',

            // YouTube Downloader Studio
            'yt.badge_title': 'Video Downloader',
            'yt.step1': 'Paste URL',
            'yt.step2': 'Select Quality',
            'yt.step3': 'Download MP4',
            'yt.input_heading': 'Video Source',
            'yt.mode_single': 'Single Video',
            'yt.mode_batch': 'Multiple (Batch)',
            'yt.url_label': 'YouTube, TikTok, or Facebook URL',
            'yt.url_placeholder': 'Paste YouTube, TikTok, or Facebook link...',
            'yt.batch_label': 'Multiple Links (1 URL per line — YouTube, TikTok, Facebook)',
            'yt.batch_placeholder': 'https://www.tiktok.com/@.../video/...\nhttps://www.facebook.com/reel/...\nhttps://www.youtube.com/watch?v=...',
            'yt.paste_btn': 'Paste',
            'yt.clear_btn': 'Clear',
            'yt.check_btn': 'Fetch',
            'yt.quality_heading': 'Video Quality',
            'yt.quality_auto_hint': 'Check a link to see exact available resolutions, or pick a target quality below.',
            'yt.download_btn': 'Download MP4',
            'yt.download_all_btn': 'Download All MP4',
            'yt.download_zip': 'Download All (ZIP)',
            'yt.preview_heading': 'Preview & Export',
            'yt.status_ready': 'Ready',
            'yt.status_fetching': 'Checking...',
            'yt.status_downloading': 'Downloading...',
            'yt.status_done': 'Completed',
            'yt.empty_title': 'Paste a YouTube, TikTok, or Facebook link to start',
            'yt.empty_sub': 'Preview thumbnail, duration, and available resolutions before downloading crisp H.264 MP4.',
            'yt.chip_hd': 'Up to 4K / 1080p',
            'yt.chip_mp4': 'H.264 MP4 + AAC',
            'yt.chip_fast': 'Anti-403 Engine',
            'yt.downloading_title': 'Downloading Video...',
            'yt.downloading_sub': 'Fetching best video + original audio and muxing clean MP4',
            'yt.ready_badge': 'MP4 Ready to Save',
            'yt.save_btn': 'Save MP4 File',
            'yt.another_btn': 'Download Another',
            'yt.recent_heading': 'Recent Downloads',
            'yt.err_no_url': 'Please enter a valid YouTube, TikTok, or Facebook URL first.',
            'yt.err_no_batch': 'Please paste at least one YouTube, TikTok, or Facebook URL.'
        },
        km: {
            // Brand & Sidebar
            'brand.subtitle': 'ស្ទូឌីយោរួម',
            'profile.role': 'កន្លែងការងារអ្នកបង្កើត',
            'search.placeholder': 'ស្វែងរកឧបករណ៍...',
            'nav.group.overview': 'ទិដ្ឋភាពទូទៅ',
            'nav.group.ai_studio': 'ស្ទូឌីយោ AI',
            'nav.group.audio_dub': 'បញ្ចូលសំឡេង & អូឌីយ៉ូ',
            'nav.group.utilities': 'ឧបករណ៍វីដេអូ & អត្ថបទ',
            'nav.home': 'ផ្ទាំងដើម Dashboard',
            'nav.translate': 'បកប្រែវីដេអូ AI',
            'nav.story': 'សាច់រឿង & Prompts',
            'nav.recap': 'សម្រាយរឿង AI',
            'nav.subtitle': 'សំឡេងជា Subtitle',
            'nav.dub': 'បញ្ចូលសំឡេងវីដេអូ',
            'nav.tts': 'អត្ថបទជាសំឡេង (TTS)',
            'nav.sync': 'តម្រឹមមាត់ (Lip Sync)',
            'nav.extract': 'ស្រង់អត្ថបទពីវីដេអូ',
            'nav.split': 'បំបែកអត្ថបទ JSON',
            'nav.youtube': 'ទាញយក YouTube',
            'sidebar.gemini_model': 'ម៉ូដែល Gemini',
            'sidebar.settings': 'ការកំណត់ & Gemini',
            'sidebar.language': 'ភាសា',

            // Dashboard Home
            'hero.eyebrow': 'កន្លែងការងារបង្កើតវីដេអូគ្រប់ជ្រុងជ្រោយ',
            'hero.title': 'ផ្ទាំងគ្រប់គ្រង AI Video Pro',
            'stat.extract': 'អត្ថបទបានស្រង់',
            'stat.tts': 'សំឡេងបានបង្កើត',
            'stat.videos': 'វីដេអូបានដំណើរការ',
            'stat.youtube': 'វីដេអូ YouTube បានទាញយក',
            'home.tools_heading': 'ឧបករណ៍ស្ទូឌីយោទាំងអស់',
            'filter.all': 'ឧបករណ៍ទាំងអស់ (3)',
            'filter.ai_studio': 'ស្ទូឌីយោ AI',
            'filter.audio_dub': 'បញ្ចូលសំឡេង & អូឌីយ៉ូ',
            'filter.utilities': 'ឧបករណ៍ជំនួយ',
            'card.open_tool': 'បើកឧបករណ៍',

            // Tool Descriptions
            'tool.translate.title': 'បកប្រែវីដេអូ AI (Video Translation)',
            'tool.translate.sub': 'ស្រង់សំឡេង បកប្រែពហុភាសា (ខ្មែរ/អង់គ្លេស/ចិន/ថៃ/វៀតណាម) បិទសំឡេងដើម បញ្ចូលសំឡេង AI & នាំចេញ MP4',
            'tool.story.title': 'បង្កើតសាច់រឿង & Visual Prompts',
            'tool.story.sub': 'បង្កើតសាច់រឿង Master Prompt និង 10s Video Extend ពី YouTube / TikTok ឬវីដេអូ',
            'tool.recap.title': 'វិភាគ និងសម្រាយរឿង AI',
            'tool.recap.sub': 'វិភាគសាច់រឿងស៊ីជម្រៅ បកស្រាយអត្ថន័យ និងបង្កើតស្គ្រីបសម្រាយរឿង',
            'tool.subtitle.title': 'បម្លែងសំឡេងជា Subtitle (CapCut)',
            'tool.subtitle.sub': 'បម្លែងសំឡេងនិយាយជា Subtitle មាន Timestamp ត្រឹមត្រូវ សម្រាប់ Import ចូល CapCut',
            'tool.dub.title': 'បញ្ចូលសំឡេងខ្មែរលើវីដេអូ',
            'tool.dub.sub': 'បញ្ចូលសំឡេងខ្មែរលើវីដេអូ ជាមួយ Timeline Sync, Voiceover & Effects',
            'tool.tts.title': 'បម្លែងអត្ថបទជាសំឡេង (TTS)',
            'tool.tts.sub': 'បម្លែងអត្ថបទខ្មែរ ឬភាសាផ្សេងៗទៅជាសំឡេងនិយាយបែបធម្មជាតិ',
            'tool.sync.title': 'តម្រឹមសំឡេង & មាត់ (Lip Sync)',
            'tool.sync.sub': 'កែសម្រួល Audio Delay និងល្បឿនសំឡេងឱ្យត្រូវគ្នានឹងមាត់តួអង្គក្នុងវីដេអូ',
            'tool.extract.title': 'ស្រង់អត្ថបទពីវីដេអូ',
            'tool.extract.sub': 'ស្រង់អត្ថបទភាសាចិន ឬភាសាផ្សេងៗចេញពីវីដេអូដោយមាន Timestamp',
            'tool.split.title': 'បំបែកអត្ថបទជា JSON',
            'tool.split.sub': 'បំបែកអត្ថបទវែងជាបំណែកខ្លីៗ ឬ JSON សម្រាប់ TTS និងការបញ្ចូលសំឡេង',
            'tool.youtube.title': 'ទាញយកវីដេអូ YouTube',
            'tool.youtube.sub': 'ទាញយកវីដេអូ YouTube ជា MP4 កម្រិតច្បាស់ដល់ 1080p / 4K តាម yt-dlp',

            // Settings Dialog
            'settings.title': 'ការកំណត់ប្រព័ន្ធ',
            'settings.api_key': 'Gemini API Key',
            'settings.api_key_placeholder': 'បញ្ចូល Gemini API Key',
            'settings.api_key_hint': 'រក្សាទុកក្នុង config.json ដោយសុវត្ថិភាព។',
            'settings.model_label': 'ម៉ូដែល Gemini',
            'settings.voice_label': 'សំឡេងអ្នកអានសម្រាយរឿង',
            'settings.voxcpm_title': 'ម៉ាស៊ីនសំឡេង VoxCPM 2',
            'settings.voxcpm_endpoint': 'តំណភ្ជាប់ API Endpoint',
            'settings.voxcpm_mode': 'របៀបដំណើរការ',
            'settings.test_voice': 'តេស្ត',
            'settings.test_gemini': 'តេស្ត',
            'settings.cancel': 'បោះបង់',
            'settings.save': 'រក្សាទុក',

            // Subtitle Studio
            'sub.strip_desc': 'បម្លែងសំឡេង ឬវីដេអូជា Subtitle មាន Timestamp ច្បាស់សម្រាប់ CapCut',
            'sub.step1': 'ប្រភព',
            'sub.step2': 'ដំណើរការ',
            'sub.step3': 'ទាញយក SRT',
            'sub.step1_heading': 'ជំហានទី១៖ ជ្រើសរើសសំឡេង ឬវីដេអូ',
            'sub.step2_heading': 'ជំហានទី២៖ កំណត់ទម្រង់ Subtitle',
            'sub.drop_audio_title': 'ចុចទីនេះ ឬអូសទម្លាក់ឯកសារសំឡេង',
            'sub.drop_audio_sub': 'គាំទ្រ MP3, WAV, M4A, AAC, FLAC, OGG (អតិបរមា 200MB)',
            'sub.drop_video_title': 'ចុចទីនេះ ឬអូសទម្លាក់ឯកសារវីដេអូ',
            'sub.drop_video_sub': 'ប្រព័ន្ធនឹងស្រង់សំឡេងចេញពីវីដេអូដោយស្វ័យប្រវត្តិ',
            'sub.link_label': 'តំណភ្ជាប់ YouTube ឬ TikTok Video',
            'sub.check_btn': 'ពិនិត្យ',
            'sub.remove_btn': 'ដកចេញ',
            'sub.audio_lang': 'ភាសានៃសំឡេងដើម',
            'sub.sub_mode': 'ទម្រង់ Subtitle',
            'sub.pacing_mode': 'ប្រវែងឃ្លា (CapCut)',
            'sub.generate_btn': 'បង្កើត CapCut Subtitle',
            'sub.processing_title': 'កំពុងដំណើរការបម្លែងសំឡេង...',
            'sub.processing_sub': 'AI កំពុងស្តាប់ និងកំណត់ Timestamp ម៉ោង-វិនាទី...',
            'sub.done_badge': 'បង្កើត Subtitle ជោគជ័យ',
            'sub.reset_btn': 'បង្កើតថ្មី',
            'sub.search_placeholder': 'ស្វែងរក Subtitle...',
            'sub.add_row': 'បន្ថែមជួរ',
            'sub.copy_all': 'ចម្លងទាំងអស់',

            // Story Studio
            'story.strip_desc': 'បង្កើត Master Prompt, 10s Video Extend Chain និងសំឡេងនិយាយ (ខ្មែរ & English)',
            'story.step1': 'ប្រភព',
            'story.step2': 'បង្កើត',
            'story.step3': 'ឈុត & សំឡេង',
            'story.step1_heading': 'ប្រភពវីដេអូ',
            'story.step2_heading': 'ការកំណត់ Prompt',
            'story.link_label': 'តំណភ្ជាប់ YouTube (Shorts / Videos) ឬ TikTok URL',
            'story.link_hint': 'បិទភ្ជាប់ Link ដើម្បីឱ្យ AI វិភាគសាច់រឿង និងបម្លែងជា 10s Extend Prompts ស្វ័យប្រវត្តិ។',
            'story.drop_title': 'ចុចទីនេះ ឬអូសទម្លាក់វីដេអូ (Drag & Drop)',
            'story.drop_sub': 'ជ្រើសរើសឯកសារវីដេអូពីកុំព្យូទ័ររបស់អ្នក',
            'story.topic_label': 'បញ្ចូលគំនិតសាច់រឿង គ្រោងរឿង ឬអត្ថបទដើម',
            'story.topic_placeholder': 'ឧទាហរណ៍៖ រឿងឯកសារជីវិតសត្វព្រៃអាហ្វ្រិក ការតស៊ូរស់នៅរបស់សត្វក្របីព្រៃ និងសត្វតោ...',
            'story.duration_label': 'រយៈពេល',
            'story.mode_label': 'ទម្រង់',
            'story.tone_label': 'រចនាប័ទ្ម',
            'story.target_label': 'ម៉ូដែល AI',
            'story.notes_label': 'កំណត់ចំណាំ',
            'story.optional_tag': 'ស្រេចចិត្ត',
            'story.notes_placeholder': 'បន្ថែមប្រវែងសាច់រឿង ឈុតឆាក ឬចុងបញ្ចប់...',
            'story.generate_btn': 'បង្កើត',
            'story.mode.extend': 'ខ្សែវីដេអូ 10s តៗគ្នា (10s Extend)',
            'story.mode.visual': 'Prompt តាមឈុត + សាច់រឿងពេញ',
            'story.mode.shorts': 'ស្គ្រីបវីដេអូខ្លី TikTok / Shorts (60s)',
            'story.mode.novel': 'សាច់រឿងប្រលោមលោក & ជំពូក',
            'story.tone.cinematic': 'ភាពយន្តខ្នាតធំ (Cinematic)',
            'story.tone.mystery': 'អាថ៌កំបាំង & រន្ធត់ (Mystery)',
            'story.tone.action': 'សកម្មភាព & ញាប់ (Action)',
            'story.tone.emotional': 'មនោសញ្ចេតនា & កម្សត់ (Emotional)',
            'story.tone.humor': 'កំប្លែង & ទាក់ទាញ (Humorous)',
            'story.tone.fantasy': 'វេទមន្ត & អនាគត (Fantasy / Sci-Fi)',
            'story.target.flow': 'Flow AI / FLUX.1 (រូបភាពប្រាកដនិយម)',
            'story.target.all': 'គ្រប់ម៉ូដែល (Flow · Runway · Kling)',
            'story.target.runway': 'Runway Gen-3 Alpha (វីដេអូ 10s)',
            'story.target.kling': 'Kling AI 1.5 / 2.0 (វីដេអូ 10s)',
            'story.target.luma': 'Luma / Hailuo MiniMax',
            'story.target.sora': 'OpenAI Sora / Pika 2.0',
            'story.target.midjourney': 'Midjourney v6.1 (រូបភាព 8K)',
            'story.processing_title': 'កំពុងបង្កើត Prompt...',
            'story.processing_hint': 'កំពុងរៀបចំ Master Prompt & 10s Extend Chain',
            'story.progress_label': 'វឌ្ឍនភាព',
            'story.processing_sub': 'កំពុងរៀបចំប្រព័ន្ធ...',
            'story.stage1': 'វិភាគប្រភព',
            'story.stage2': 'សរសេរ Prompt',
            'story.stage3': 'រៀបចំលទ្ធផល',
            'story.auto_retry_note': 'ប្រព័ន្ធនឹងព្យាយាមឡើងវិញដោយស្វ័យប្រវត្តិ បើ Gemini មមាញឹក',
            'story.res_ready': 'រួចរាល់',
            'story.res_scenes': 'ឈុត',
            'story.btn_dubber': 'បញ្ចូលសំឡេងវីដេអូ',
            'story.btn_new': 'ថ្មី',
            'story.toolbar_copy': 'ចម្លង',
            'story.toolbar_export': 'នាំចេញ',
            'story.btn_copy_master': 'Master Prompt',
            'story.btn_copy_chain': '10s Chain',
            'story.master_desc': 'ប្រើ Master Prompt នេះសម្រាប់កំណត់ Cinematography, Color Grading, និងពន្លឺរួម ដើម្បីឱ្យរាល់ Clip ១០ វិនាទីមាន Style ដូចគ្នា៖',
            'story.per_scene_vo': 'សំឡេងនិយាយតាម Scene នីមួយៗ',
            'story.default_lang': 'ភាសាសំឡេង៖',
            'story.tts_heading': 'បង្កើតសំឡេងអានសាច់រឿង (Khmer & English TTS)',
            'story.tts_lang_label': 'ជ្រើសរើសភាសាសំឡេង',
            'story.tts_engine_label': 'ជ្រើសរើសសំឡេង (Voice Engine)',
            'story.tts_speed_label': 'ល្បឿន',
            'story.tts_gen_btn': 'បង្កើតសំឡេងសាច់រឿងពេញលេញ',
            'story.moral_title': 'មេរៀនជីវិត និងសារអប់រំ៖',

            // Movie Recap Studio
            'recap.badge_title': 'សម្រាយរឿង AI',
            'recap.step1': 'ប្រភព',
            'recap.step2': 'វិភាគ',
            'recap.step3': 'ស្គ្រីប & សំឡេង',
            'recap.input_heading': 'ប្រភព & ការកំណត់',
            'recap.tab_video': 'វីដេអូ / សំឡេង',
            'recap.tab_text': 'អត្ថបទ / ស្គ្រីប',
            'recap.drop_title': 'ចុច ឬអូសទម្លាក់វីដេអូ / សំឡេង',
            'recap.drop_sub': 'គាំទ្រឯកសារទំហំដល់ 2GB',
            'recap.text_label': 'បិទភ្ជាប់អត្ថបទសាច់រឿង ឬ Subtitle',
            'recap.text_placeholder': 'បញ្ចូលដំណើររឿង សេចក្តីសង្ខេប ឬ Subtitle ដើម្បីឱ្យ AI វិភាគ និងសម្រាយ...',
            'recap.model_label': 'ម៉ូដែល AI',
            'recap.tone_label': 'រចនាប័ទ្ម',
            'recap.tone.engaging': 'ទាក់ទាញ ជក់ចិត្ត (YouTube)',
            'recap.tone.dramatic': 'រំភើប អាថ៌កំបាំង (Thriller)',
            'recap.tone.philosophical': 'ទស្សនវិជ្ជា ស៊ីជម្រៅ',
            'recap.tone.humorous': 'កំប្លែង សប្បាយ',
            'recap.tone.fast_paced': 'ខ្លីលឿន (TikTok / Reels)',
            'recap.notes_label': 'កំណត់ចំណាំ',
            'recap.notes_placeholder': 'ឧ. សង្កត់ធ្ងន់លើតួឯក ពន្យល់ចុងបញ្ចប់ឱ្យក្បោះក្បាយ...',
            'recap.analyze_btn': 'វិភាគ & សម្រាយរឿង',
            'recap.uploading': 'កំពុងផ្ទុកឡើង និងរៀបចំទិន្នន័យ...',
            'recap.alert_no_file': 'សូមជ្រើសរើសឯកសារវីដេអូ ឬសំឡេងជាមុនសិន!',
            'recap.alert_no_text': 'សូមបញ្ចូលអត្ថបទសាច់រឿងជាមុនសិន!',
            'recap.results_heading': 'លទ្ធផលវិភាគ & ស្គ្រីបសម្រាយរឿង',
            'recap.status_waiting': 'រួចរាល់',
            'recap.done_badge': 'វិភាគជោគជ័យ',
            'recap.empty_title': 'មិនទាន់មានទិន្នន័យវិភាគនៅឡើយទេ',
            'recap.empty_sub': 'ជ្រើសរើសវីដេអូ ឬបញ្ចូលអត្ថបទនៅខាងឆ្វេង រួចចុច វិភាគ & សម្រាយរឿង។',
            'recap.chip_meaning': 'អត្ថន័យសាច់រឿង',
            'recap.chip_timeline': 'ឈុតតាមនាទី',
            'recap.chip_voice': 'សំឡេងអានខ្មែរ',
            'recap.copy_script': 'ចម្លងស្គ្រីប',
            'recap.copied_toast': 'បានចម្លងស្គ្រីបដោយជោគជ័យ!',
            'recap.tab_overview': 'សាច់រឿង & អត្ថន័យ',
            'recap.tab_timeline': 'ឈុតតាមនាទី',
            'recap.tab_script': 'ស្គ្រីប & សំឡេង',
            'recap.meaning_title': 'ការបកស្រាយអត្ថន័យស៊ីជម្រៅ',
            'recap.moral_title': 'មេរៀនជីវិត & ការអប់រំ',
            'recap.characters_title': 'តួអង្គសំខាន់ៗ',
            'recap.twists_title': 'ចំណុចរបត់ & អាថ៌កំបាំង',
            'recap.script_title': 'ស្គ្រីបសម្រាយរឿងពេញលេញ',
            'recap.script_placeholder': 'ស្គ្រីបសម្រាយរឿង...',
            'recap.tts_title': 'បង្កើតសំឡេងអានខ្មែរ (TTS)',
            'recap.gen_voice_btn': 'បង្កើតសំឡេង',
            'recap.audio_ready': 'សំឡេងរួចរាល់',

            // AI Video Translation Studio
            'tr.badge_title': 'បកប្រែវីដេអូ AI',
            'tr.step1': 'វីដេអូ',
            'tr.step2': 'បកប្រែ',
            'tr.step3': 'បញ្ចូលសំឡេង',
            'tr.step4': 'នាំចេញ MP4',
            'tr.source_heading': 'ប្រភពវីដេអូ',
            'tr.tab_upload': 'បង្ហោះវីដេអូ',
            'tr.tab_url': 'តំណ YouTube / TikTok',
            'tr.drop_title': 'ចុច ឬអូសទម្លាក់ឯកសារវីដេអូ',
            'tr.drop_sub': 'សំឡេងដើមនឹងត្រូវបិទ ហើយជំនួសដោយសំឡេងបកប្រែ AI',
            'tr.url_label': 'តំណភ្ជាប់វីដេអូ YouTube ឬ TikTok',
            'tr.url_note': 'ប្រព័ន្ធនឹងទាញយកវីដេអូ ស្រង់សំឡេង បកប្រែ បញ្ចូលសំឡេង AI និងនាំចេញ MP4 ដោយស្វ័យប្រវត្តិ។',
            'tr.settings_heading': 'ការកំណត់ការបកប្រែ',
            'tr.mute_orig_badge': 'បិទសំឡេងដើម',
            'tr.keep_bgm_badge': 'រក្សាភ្លេង & សំឡេងរំញោច',
            'tr.audio_mix_label': 'សំឡេងផ្ទៃខាងក្រោយ',
            'tr.mix.keep_bgm': 'រក្សាភ្លេង & SFX (ប្តូរតែអ្នកនិយាយ)',
            'tr.mix.duck_original': 'បន្ថយសំឡេងដើមតិចៗ (Voiceover)',
            'tr.mix.mute_original': 'បិទសំឡេងដើមទាំងអស់ (Voice Only)',
            'tr.source_lang': 'ភាសាដើម',
            'tr.target_lang': 'បកប្រែទៅជា',
            'tr.lang.auto': 'ស្គាល់ស្វ័យប្រវត្តិ',
            'tr.lang.km': 'ភាសាខ្មែរ (ខ្មែរ)',
            'tr.lang.en': 'ភាសាអង់គ្លេស (English)',
            'tr.lang.zh': 'ភាសាចិន (中文)',
            'tr.lang.th': 'ភាសាថៃ (ไทย)',
            'tr.lang.vi': 'ភាសាវៀតណាម (Tiếng Việt)',
            'tr.voice_label': 'សំឡេង AI (ស្វ័យប្រវត្តិច្រើនតួ)',
            'tr.voice_auto': 'ស្វ័យប្រវត្តិ',
            'tr.voice_female': 'ស្រី',
            'tr.voice_male': 'ប្រុស',
            'tr.age_label': 'វ័យសំឡេង (ក្មេង / ពេញវ័យ / ចាស់)',
            'tr.age.auto': 'ស្គាល់វ័យស្វ័យប្រវត្តិ (ក្មេង / ពេញវ័យ / ចាស់)',
            'tr.age.child': 'សំឡេងក្មេង (Child)',
            'tr.age.adult': 'សំឡេងពេញវ័យ (Adult)',
            'tr.age.elder': 'សំឡេងចាស់ (Elder)',
            'tr.engine_label': 'ម៉ាស៊ីនសំឡេង (Voice Engine)',
            'tr.engine.edge': 'Edge TTS (លឿន + កែវ័យសំឡេង)',
            'tr.engine.voxcpm': 'VoxCPM 2 (ដូចមនុស្សពិត / ក្លូនសំឡេង)',
            'tr.voxcpm_clone_title': 'សំឡេងគំរូសម្រាប់ក្លូន VoxCPM 2 (15–30 វិនាទី)',
            'tr.style_label': 'រចនាប័ទ្មនិយាយ (វប្បធម៌ខ្មែរ)',
            'tr.style.natural': 'សន្ទនាធម្មជាតិ (ខ្មែរប្រចាំថ្ងៃ)',
            'tr.style.storytelling': 'និទានរឿង / សម្រាយរឿងជក់ចិត្ត',
            'tr.style.polite': 'សុភាពរាបសារ / ផ្លូវការ',
            'tr.style.fun': 'កំប្លែង សប្បាយ (TikTok)',
            'tr.speed_label': 'ល្បឿនសំឡេង',
            'tr.studio_master': 'សំឡេងស្ទូឌីយោ',
            'tr.studio_master_sub': 'EQ កក់ក្តៅ & ច្បាស់ធម្មជាតិ',
            'tr.burn_subs': 'ដាក់ Subtitle លើវីដេអូ',
            'tr.burn_subs_sub': 'បង្ហាញអក្សរជាប់ក្នុង MP4',
            'tr.dual_subs': 'Subtitle ២ ភាសា',
            'tr.dual_subs_sub': 'ភាសាដើម + ភាសាបកប្រែ',
            'tr.start_btn': 'បកប្រែវីដេអូ',
            'tr.processing_title': 'កំពុងបកប្រែ និងបញ្ចូលសំឡេងវីដេអូ...',
            'tr.processing_hint': 'កំពុងស្រង់អត្ថបទ បកប្រែ បង្កើតសំឡេង AI និងនាំចេញ MP4',
            'tr.dl_mp4': 'ទាញយកវីដេអូបកប្រែ MP4',
            'tr.dl_mp3': 'ទាញយកសំឡេងបកប្រែ (MP3)',
            'tr.editor_heading': 'តារាងបកប្រែតាមនាទី',
            'tr.redub_btn': 'បញ្ចូលសំឡេងឡើងវិញ',
            'tr.err_no_source': 'សូមបង្ហោះឯកសារវីដេអូ ឬបញ្ចូលតំណភ្ជាប់ YouTube / TikTok ជាមុនសិន។',
            'tr.done_toast': 'បកប្រែ និងបញ្ចូលសំឡេងវីដេអូដោយជោគជ័យ!',

            // YouTube Downloader Studio
            'yt.badge_title': 'ទាញយកវីដេអូ (YT · TikTok · FB)',
            'yt.step1': 'បិទភ្ជាប់តំណ',
            'yt.step2': 'ជ្រើសរើសគុណភាព',
            'yt.step3': 'ទាញយក MP4',
            'yt.input_heading': 'ប្រភពវីដេអូ',
            'yt.mode_single': 'វីដេអូមួយ (Single)',
            'yt.mode_batch': 'ច្រើនវីដេអូ (Batch)',
            'yt.url_label': 'តំណភ្ជាប់ YouTube, TikTok ឬ Facebook',
            'yt.url_placeholder': 'បិទភ្ជាប់តំណ YouTube, TikTok ឬ Facebook...',
            'yt.batch_label': 'បិទភ្ជាប់តំណច្រើន (១ តំណក្នុង ១ បន្ទាត់ — YouTube, TikTok, Facebook)',
            'yt.batch_placeholder': 'https://www.tiktok.com/@.../video/...\nhttps://www.facebook.com/reel/...\nhttps://www.youtube.com/watch?v=...',
            'yt.paste_btn': 'បិទភ្ជាប់',
            'yt.clear_btn': 'សម្អាត',
            'yt.check_btn': 'ពិនិត្យ',
            'yt.quality_heading': 'គុណភាពវីដេអូ',
            'yt.quality_auto_hint': 'ចុចពិនិត្យដើម្បីមើលកម្រិតភាពច្បាស់ដែលមាន ឬជ្រើសរើសគុណភាពខាងក្រោម។',
            'yt.download_btn': 'ទាញយក MP4',
            'yt.download_all_btn': 'ទាញយកទាំងអស់ (MP4)',
            'yt.download_zip': 'ទាញយកទាំងអស់ (ZIP)',
            'yt.preview_heading': 'មើលជាមុន & រក្សាទុក',
            'yt.status_ready': 'រួចរាល់',
            'yt.status_fetching': 'កំពុងពិនិត្យ...',
            'yt.status_downloading': 'កំពុងទាញយក...',
            'yt.status_done': 'ទាញយកជោគជ័យ',
            'yt.empty_title': 'បិទភ្ជាប់តំណ YouTube, TikTok ឬ Facebook ដើម្បីចាប់ផ្តើម',
            'yt.empty_sub': 'មើលរូបភាព ថិរវេលា និងកម្រិតភាពច្បាស់ជាមុន រួចទាញយកជាវីដេអូ MP4 ច្បាស់ស្អាត។',
            'yt.chip_hd': 'រហូតដល់ 4K / 1080p',
            'yt.chip_mp4': 'H.264 MP4 + AAC',
            'yt.chip_fast': 'ប្រព័ន្ធ Anti-403',
            'yt.downloading_title': 'កំពុងទាញយកវីដេអូ...',
            'yt.downloading_sub': 'កំពុងទាញយករូបភាព និងសំឡេងដើម រួចបញ្ចូលជាឯកសារ MP4',
            'yt.ready_badge': 'វីដេអូ MP4 រួចរាល់',
            'yt.save_btn': 'រក្សាទុកឯកសារ MP4',
            'yt.another_btn': 'ទាញយកវីដេអូផ្សេងទៀត',
            'yt.recent_heading': 'ការទាញយកថ្មីៗ',
            'yt.err_no_url': 'សូមបញ្ចូលតំណភ្ជាប់ YouTube, TikTok ឬ Facebook ជាមុនសិន។',
            'yt.err_no_batch': 'សូមបិទភ្ជាប់តំណ YouTube, TikTok ឬ Facebook យ៉ាងតិច ១។'
        }
    };

    // Bidirectional phrase pairs [English, Khmer, ...optionalOriginalAliases]
    // Covers all 10 templates (Dubber, Recap, Extract, TTS, Split, Sync, YouTube, Story, Subtitle, Index)
    const PHRASE_PAIRS = [
        // Common navigation & actions
        ['Dashboard', 'ផ្ទាំងដើម', 'ផ្ទាំងដើម (Dashboard)'],
        ['Back to Dashboard', 'ត្រឡប់ទៅផ្ទាំងដើម'],
        ['Home', 'ផ្ទាំងដើម'],
        ['Settings', 'ការកំណត់'],
        ['Save', 'រក្សាទុក'],
        ['Cancel', 'បោះបង់'],
        ['Close', 'បិទ'],
        ['Remove', 'ដកចេញ'],
        ['Delete', 'លុប'],
        ['Edit', 'កែសម្រួល'],
        ['Copy', 'ចម្លង'],
        ['Copy All', 'ចម្លងទាំងអស់'],
        ['Download', 'ទាញយក'],
        ['Reset', 'កំណត់ឡើងវិញ'],
        ['Refresh', 'ផ្ទុកឡើងវិញ'],
        ['Check', 'ពិនិត្យ', 'ពិនិត្យ (Check)'],
        ['Ready', 'រួចរាល់'],
        ['Preview', 'មើលជាមុន'],
        ['Clear All', 'សម្អាតទាំងអស់'],
        ['Export', 'នាំចេញ'],
        ['Analyze', 'វិភាគ'],
        ['Speed', 'ល្បឿន', 'ល្បឿន (Speed)'],
        ['Language', 'ភាសា'],
        ['Video Dubber', 'បញ្ចូលសំឡេងវីដេអូ'],
        ['Story Studio', 'ស្ទូឌីយោសាច់រឿង'],
        ['Voice Subtitle', 'សំឡេងជា Subtitle'],
        ['Recap Studio', 'ស្ទូឌីយោសម្រាយរឿង'],

        // Extract Text Tool
        ['Extract Chinese Text from Video', 'ស្រង់អត្ថបទចិនចេញពីវីដេអូ'],
        ['Upload video to extract Chinese text using Whisper', 'បង្ហោះវីដេអូដើម្បីស្រង់អត្ថបទដោយប្រើ Whisper AI'],
        ['Click to upload video file', 'ចុចដើម្បីជ្រើសរើសឯកសារវីដេអូ'],
        ['or drag and drop (MP4, MOV, AVI, MKV)', 'ឬអូសទម្លាក់ទីនេះ (MP4, MOV, AVI, MKV)'],
        ['Chinese', 'ភាសាចិន'],
        ['Khmer', 'ភាសាខ្មែរ'],
        ['English', 'ភាសាអង់គ្លេស'],
        ['Auto Detect', 'ស្គាល់ភាសាស្វ័យប្រវត្តិ'],
        ['Model Size', 'ទំហំម៉ូដែល'],
        ['Tiny (Fast)', 'Tiny (លឿនបំផុត)'],
        ['Base', 'Base (ធម្មតា)'],
        ['Small', 'Small (តូច)'],
        ['Medium', 'Medium (មធ្យម)'],
        ['Large (Accurate)', 'Large (ច្បាស់បំផុត)'],
        ['Output Format', 'ទម្រង់លទ្ធផល'],
        ['Segments (with timestamps)', 'តាមបំណែក (មាន Timestamp)'],
        ['Paragraph (single text)', 'កថាខណ្ឌ (អត្ថបទតែមួយ)'],
        ['🎤 TTS JSON (text only)', '🎤 TTS JSON (អត្ថបទសុទ្ធ)'],
        ['Extract', 'ស្រង់អត្ថបទ'],
        ['Extracted Text', 'អត្ថបទដែលបានស្រង់'],

        // TTS Tool
        ['Text to Speech Tool', 'ឧបករណ៍បម្លែងអត្ថបទជាសំឡេង (TTS)'],
        ['Convert text to natural Khmer voice with timestamps', 'បម្លែងអត្ថបទទៅជាសំឡេងខ្មែរធម្មជាតិដោយមាន Timestamp'],
        ['Simple Mode', 'របៀបសាមញ្ញ'],
        ['Timeline Mode (with timestamps)', 'របៀប Timeline (មាន Timestamp)'],
        ['Upload a JSON file with segments, or a text file to auto-split into segments.', 'បង្ហោះឯកសារ JSON ឬឯកសារអត្ថបទ ដើម្បីបំបែកជាបំណែកស្វ័យប្រវត្តិ។'],
        ['Upload JSON or Text file', 'បង្ហោះឯកសារ JSON ឬអត្ថបទ'],
        ['Voice Type & Model', 'ប្រភេទសំឡេង & ម៉ូដែល'],
        ['0.8x (Slow)', '0.8x (យឺត)'],
        ['1.0x (Normal)', '1.0x (ធម្មតា)'],
        ['1.15x (Fast)', '1.15x (លឿនបន្តិច)'],
        ['1.2x (Faster)', '1.2x (លឿន)'],
        ['1.5x (Very Fast)', '1.5x (លឿនខ្លាំង)'],
        ['Generate Speech', 'បង្កើតសំឡេង'],
        ['Generated Audio', 'សំឡេងដែលបានបង្កើត'],
        ['Download MP3', 'ទាញយក MP3'],
        ['Timing JSON', 'ទាញយក Timing JSON'],

        // Split Tool
        ['Split Text to JSON Tool', 'ឧបករណ៍បំបែកអត្ថបទជា JSON'],
        ['Split text into JSON format for TTS', 'បំបែកអត្ថបទទៅជាទម្រង់ JSON សម្រាប់ TTS'],
        ['Click to upload text file (.txt)', 'ចុចដើម្បីបង្ហោះឯកសារអត្ថបទ (.txt)'],
        ['or drag and drop', 'ឬអូសទម្លាក់ទីនេះ'],
        ['Or paste your text here:', 'ឬបិទភ្ជាប់អត្ថបទរបស់អ្នកនៅទីនេះ៖'],
        ['Split Mode', 'របៀបបំបែក'],
        ['Auto (by sentence)', 'ស្វ័យប្រវត្តិ (តាមប្រយោគ)'],
        ['By character count', 'តាមចំនួនតួអក្សរ'],
        ['By word count', 'តាមចំនួនពាក្យ'],
        ['No split (one chunk)', 'មិនបំបែក (មួយបំណែក)'],
        ['Max length', 'ប្រវែងអតិបរមា'],
        ['Split', 'បំបែក'],
        ['Split Text', 'បំបែកអត្ថបទ'],
        ['JSON Output', 'លទ្ធផល JSON'],

        // Sync Tool
        ['Video Sync Tool - Lip Sync', 'ឧបករណ៍តម្រឹមសំឡេងវីដេអូ (Lip Sync)'],
        ['Analyze and adjust audio to match character lip movement', 'វិភាគ និងកែសម្រួលសំឡេងឲ្យត្រូវគ្នានឹងមាត់តួអង្គ'],
        ['Cleanup Old Files', 'សម្អាតឯកសារចាស់ៗ'],
        ['Sync Controls', 'ការគ្រប់គ្រងការតម្រឹម'],
        ['Audio Delay (ms)', 'ការពន្យារសំឡេង (ms)'],
        ['Speed Adjust', 'កែល្បឿន'],
        ['Pitch Shift', 'កម្រិតសំឡេង (Pitch)'],
        ['Apply Sync', 'អនុវត្តការតម្រឹម'],
        ['Analysis Result', 'លទ្ធផលវិភាគ'],
        ['Audio Waveform', 'រលកសំឡេង'],
        ['Sync Complete!', 'តម្រឹមសំឡេងជោគជ័យ!'],
        ['Download Video', 'ទាញយកវីដេអូ'],

        // YouTube Downloader
        ['YouTube Downloader', 'ទាញយកវីដេអូ YouTube'],
        ['Download YouTube videos in MP4, up to 1080p', 'ទាញយកវីដេអូ YouTube ជា MP4 កម្រិតច្បាស់ដល់ 1080p'],
        ['Video URL', 'តំណភ្ជាប់វីដេអូ'],
        ['Video Found', 'រកឃើញវីដេអូ'],
        ['Video Quality', 'គុណភាពវីដេអូ', 'Quality (គុណភាពវីដេអូ)'],
        ['💎 1080p (Full HD)', '💎 1080p (Full HD - ច្បាស់ត្រជាក់ភ្នែក)'],
        ['🌟 4K Ultra HD (2160p)', '🌟 4K Ultra HD (2160p - ច្បាស់បំផុត)'],
        ['🚀 Best Quality Available', '🚀 គុណភាពខ្ពស់បំផុតដែលមាន', '🚀 Best Quality Available (គុណភាពខ្ពស់បំផុតដែលមាន)'],
        ['Download MP4', 'ទាញយក MP4'],
        ['Downloading...', 'កំពុងទាញយក...'],
        ['Save Video', 'រក្សាទុកវីដេអូ'],
        ['Download Another', 'ទាញយកវីដេអូផ្សេងទៀត'],

        // Movie Recap Studio
        ['AI Story Analysis & Movie Recap Studio', 'ស្ទូឌីយោវិភាគសាច់រឿង & សម្រាយរឿង AI'],
        ['Deep Story Analysis • Audience Insights • Movie Recap Scripts', 'វិភាគសាច់រឿងស៊ីជម្រៅ • ពន្យល់អត្ថន័យដល់អ្នកទស្សនា • បង្កើតស្គ្រីបសម្រាយរឿង'],
        ['Video / Audio', 'វីដេអូ / Audio'],
        ['Text / Transcript', 'អត្ថបទ / Transcript'],
        ['Paste story text, subtitles, or transcript', 'បិទភ្ជាប់អត្ថបទសាច់រឿង / Subtitles / Transcript'],
        ['Recap Style (Tone)', 'ស្ទីលសម្រាយ (Tone)'],
        ['Engaging (YouTube)', 'ទាក់ទាញ ជក់ចិត្ត (YouTube)'],
        ['Suspense & Mystery (Thriller)', 'រំភើប អាថ៌កំបាំង (Thriller)'],
        ['Deep & Philosophical', 'ទស្សនវិជ្ជា ស៊ីជម្រៅ'],
        ['Fun & Humorous', 'កំប្លុកកំប្លែង សប្បាយ'],
        ['Fast & Short (TikTok/Reels)', 'ខ្លីលឿន (TikTok/Reels)'],
        ['Additional Notes (Optional)', 'ការណែនាំបន្ថែម (Optional Notes)'],
        ['Start AI Analysis & Recap', 'ចាប់ផ្តើមវិភាគ & សម្រាយរឿង AI'],
        ['Open in Video Dubber Workspace', 'បើកក្នុង Video Dubber Workspace'],
        ['No analysis data yet', 'មិនទាន់មានទិន្នន័យវិភាគនៅឡើយទេ'],
        ['Select a video or enter text on the left, then click Start AI Analysis & Recap', 'សូមជ្រើសរើសវីដេអូ ឬបញ្ចូលអត្ថបទនៅខាងឆ្វេង រួចចុច "ចាប់ផ្តើមវិភាគ & សម្រាយរឿង AI"'],
        ['Movie Title', 'ចំណងជើងរឿង'],

        // Dubber Studio
        ['Auto Lip-Sync (Match speaker pace)', '⚡ Auto Lip-Sync (ល្បឿនស្វ័យប្រវត្តិតាមមាត់តួ)', '⚡ Auto Lip-Sync (ល្បឿនស្វ័យប្រវត្តិតាមមាត់តួ)'],
        ['1.25x (Fast Lip-Sync - Movies)', '1.25x (Fast Lip-Sync - ភាពយន្តទូទៅ)'],
        ['1.35x (Action / Rapid)', '1.35x (Action / Rapid - ឈុតវាយប្រហារ/លឿន)'],
        ['1.15x (Natural Fast)', '1.15x (Natural Fast - ធម្មជាតិ)'],
        ['1.0x (Normal)', '1.0x (Normal - ដើម)'],
        ['0.85x (Slow / Emotional)', '0.85x (Slow - ឈុតកម្សត់/រំជួលចិត្ត)'],
        ['Auto-generate opening video intro', 'បន្ថែមការណែនាំបើកក្បាលវីដេអូ ស្វ័យប្រវត្តិ'],
        ['Remove Logo', 'លុប Logo'],
        ['Position', 'ទីតាំង', 'ទីតាំង (Position)'],
        ['Crop Focus', 'ទីតាំង Crop (Focus)'],
        ['Add Text', 'បន្ថែមអត្ថបទ'],
        ['Male', 'ប្រុស'],
        ['Female', 'ស្រី'],
        ['Narration', 'សម្រាយរឿង'],
        ['Sample data', 'ទិន្នន័យគំរូ'],
        ['Sample Recap', 'សម្រាយរឿង Sample'],
        ['🤖 AI Analysis & Recap', '🤖 វិភាគ & សម្រាយរឿង AI'],

        // Story & Subtitle shared labels
        ['Audio', 'សំឡេង'],
        ['Video', 'វីដេអូ'],
        ['Link', 'តំណភ្ជាប់'],
        ['Upload Video', 'បង្ហោះវីដេអូ'],
        ['Story Topic', 'ប្រធានបទរឿង'],
        ['Full Script', 'ស្គ្រីបពេញលេញ'],
        ['Characters', 'តួអង្គ'],
        ['TTS Studio', 'ស្ទូឌីយោសំឡេង'],
        ['Copy Master', 'ចម្លង Master'],
        ['Copy 10s Chain', 'ចម្លង 10s Chain'],
        ['New', 'ថ្មី']
    ];

    // Build fast lookup maps
    const toEn = new Map();
    const toKm = new Map();

    function norm(s) {
        return String(s || '').replace(/\s+/g, ' ').trim();
    }

    PHRASE_PAIRS.forEach((entry) => {
        const en = norm(entry[0]);
        const km = norm(entry[1]);
        toEn.set(en, en);
        toEn.set(km, en);
        toKm.set(en, km);
        toKm.set(km, km);
        for (let i = 2; i < entry.length; i++) {
            const alias = norm(entry[i]);
            if (alias) {
                toEn.set(alias, en);
                toKm.set(alias, km);
            }
        }
    });

    const originalNodeText = new WeakMap();
    const originalAttrValue = new WeakMap();
    let currentLang = DEFAULT_LANG;
    let isApplying = false;

    function getSavedLang() {
        try {
            const saved = localStorage.getItem(STORAGE_KEY);
            if (saved === 'en' || saved === 'km') return saved;
        } catch (_) {}
        return DEFAULT_LANG;
    }

    function t(key, fallback) {
        const table = DICT[currentLang] || DICT.en;
        if (Object.prototype.hasOwnProperty.call(table, key)) {
            return table[key];
        }
        return fallback !== undefined ? fallback : key;
    }

    function translatePhrase(rawText, lang) {
        const key = norm(rawText);
        if (!key) return null;
        const map = lang === 'km' ? toKm : toEn;
        if (map.has(key)) return map.get(key);
        return null;
    }

    function applyExplicitElements(root, lang) {
        const table = DICT[lang] || DICT.en;

        root.querySelectorAll('[data-i18n]').forEach((el) => {
            const k = el.getAttribute('data-i18n');
            if (table[k] !== undefined) {
                el.textContent = table[k];
            }
        });

        root.querySelectorAll('[data-i18n-placeholder]').forEach((el) => {
            const k = el.getAttribute('data-i18n-placeholder');
            if (table[k] !== undefined) {
                el.setAttribute('placeholder', table[k]);
            }
        });

        root.querySelectorAll('[data-i18n-title]').forEach((el) => {
            const k = el.getAttribute('data-i18n-title');
            if (table[k] !== undefined) {
                el.setAttribute('title', table[k]);
            }
        });

        root.querySelectorAll('[data-i18n-aria]').forEach((el) => {
            const k = el.getAttribute('data-i18n-aria');
            if (table[k] !== undefined) {
                el.setAttribute('aria-label', table[k]);
            }
        });
    }

    function shouldSkipElement(el) {
        if (!el || el.nodeType !== 1) return false;
        const tag = el.tagName;
        if (tag === 'SCRIPT' || tag === 'STYLE' || tag === 'NOSCRIPT' || tag === 'TEXTAREA' || tag === 'CODE' || tag === 'PRE') {
            return true;
        }
        if (el.hasAttribute('data-i18n') || el.hasAttribute('data-i18n-ignore')) {
            return true;
        }
        if (el.classList && (el.classList.contains('master-code') || el.classList.contains('prompt-box'))) {
            return true;
        }
        return false;
    }

    function applyPhraseSweep(root, lang) {
        const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
            acceptNode(node) {
                const parent = node.parentElement;
                if (!parent || shouldSkipElement(parent)) return NodeFilter.FILTER_REJECT;
                if (parent.closest && parent.closest('[data-i18n], [data-i18n-ignore], .master-code, .prompt-box, code, pre')) {
                    return NodeFilter.FILTER_REJECT;
                }
                if (!node.nodeValue || !node.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
                return NodeFilter.FILTER_ACCEPT;
            }
        });

        const nodes = [];
        let n;
        while ((n = walker.nextNode())) nodes.push(n);

        for (const textNode of nodes) {
            if (!originalNodeText.has(textNode)) {
                originalNodeText.set(textNode, textNode.nodeValue);
            }
            const orig = originalNodeText.get(textNode);
            const translated = translatePhrase(orig, lang);
            if (translated !== null) {
                const lead = orig.match(/^\s*/)[0];
                const trail = orig.match(/\s*$/)[0];
                const nextVal = lead + translated + trail;
                if (textNode.nodeValue !== nextVal) {
                    textNode.nodeValue = nextVal;
                }
            }
        }

        // Also sweep input/textarea placeholders without explicit data-i18n-placeholder
        root.querySelectorAll('input[placeholder]:not([data-i18n-placeholder]), textarea[placeholder]:not([data-i18n-placeholder])').forEach((el) => {
            if (!originalAttrValue.has(el)) {
                originalAttrValue.set(el, el.getAttribute('placeholder'));
            }
            const orig = originalAttrValue.get(el);
            const translated = translatePhrase(orig, lang);
            if (translated !== null) {
                el.setAttribute('placeholder', translated);
            }
        });
    }

    function updateSwitcherUI(lang) {
        document.querySelectorAll('[data-lang-choice]').forEach((btn) => {
            const active = btn.getAttribute('data-lang-choice') === lang;
            btn.setAttribute('aria-pressed', String(active));
            btn.classList.toggle('is-active', active);
        });
        document.querySelectorAll('[data-lang-compact-label]').forEach((el) => {
            el.textContent = lang === 'km' ? 'ខ្មែរ' : 'EN';
        });
    }

    function broadcastToFrames(lang) {
        document.querySelectorAll('iframe').forEach((frame) => {
            try {
                frame.contentWindow?.postMessage({ type: 'APP_LANG_CHANGE', lang }, window.location.origin);
            } catch (_) {}
        });
    }

    function apply(root = document.body) {
        if (!root || isApplying) return;
        isApplying = true;
        try {
            document.documentElement.lang = currentLang === 'km' ? 'km' : 'en';
            applyExplicitElements(root, currentLang);
            applyPhraseSweep(root, currentLang);
            updateSwitcherUI(currentLang);
        } finally {
            isApplying = false;
        }
    }

    function setLang(lang, opts = {}) {
        const next = lang === 'km' ? 'km' : 'en';
        const { persist = true, broadcast = true } = opts;
        currentLang = next;
        if (persist) {
            try {
                localStorage.setItem(STORAGE_KEY, next);
            } catch (_) {}
        }
        apply(document.body);
        if (broadcast) {
            broadcastToFrames(next);
            if (window.self !== window.top) {
                try {
                    window.parent.postMessage({ type: 'APP_LANG_CHANGE', lang: next }, window.location.origin);
                } catch (_) {}
            }
        }
        window.dispatchEvent(new CustomEvent('app:langchange', { detail: { lang: next } }));
    }

    function toggleLang() {
        setLang(currentLang === 'en' ? 'km' : 'en');
    }

    // Inject a clean floating EN | KH pill ONLY on standalone tool pages (not inside Dashboard iframe, and not on index.html which has its own sidebar switcher)
    function injectStandaloneSwitcherIfNeeded() {
        if (window.self !== window.top) return;
        if (document.getElementById('langSwitcher') || document.getElementById('floatingLangSwitcher')) return;

        const style = document.createElement('style');
        style.textContent = `
            .floating-lang-switch {
                position: fixed;
                inset-block-start: 14px;
                inset-inline-end: 16px;
                z-index: 1050;
                display: inline-flex;
                align-items: center;
                gap: 2px;
                padding: 3px;
                border-radius: 999px;
                background: rgba(15, 23, 42, 0.88);
                backdrop-filter: blur(8px);
                border: 1px solid rgba(148, 163, 184, 0.28);
                box-shadow: 0 8px 24px rgba(15, 23, 42, 0.22);
                font-family: Inter, "Kantumruy Pro", sans-serif;
            }
            .floating-lang-switch button {
                border: 0;
                background: transparent;
                color: #CBD5E1;
                font-size: 12px;
                font-weight: 700;
                padding: 4px 10px;
                border-radius: 999px;
                cursor: pointer;
                transition: background 0.15s, color 0.15s;
            }
            .floating-lang-switch button.is-active {
                background: #6366F1;
                color: #FFFFFF;
            }
        `;
        document.head.appendChild(style);

        const wrap = document.createElement('div');
        wrap.id = 'floatingLangSwitcher';
        wrap.className = 'floating-lang-switch';
        wrap.setAttribute('role', 'group');
        wrap.setAttribute('aria-label', 'Language switcher');
        wrap.innerHTML = `
            <button type="button" data-lang-choice="en" aria-pressed="false">EN</button>
            <button type="button" data-lang-choice="km" aria-pressed="false">ខ្មែរ</button>
        `;
        wrap.addEventListener('click', (e) => {
            const btn = e.target.closest('[data-lang-choice]');
            if (btn) setLang(btn.getAttribute('data-lang-choice'));
        });
        document.body.appendChild(wrap);
        updateSwitcherUI(currentLang);
    }

    // Listen for language changes from parent dashboard, child iframes, or other tabs
    window.addEventListener('message', (e) => {
        if (e.origin !== window.location.origin) return;
        if (e.data && e.data.type === 'APP_LANG_CHANGE' && (e.data.lang === 'en' || e.data.lang === 'km')) {
            if (e.data.lang !== currentLang) {
                setLang(e.data.lang, { persist: true, broadcast: window.self === window.top });
            }
        }
    });

    window.addEventListener('storage', (e) => {
        if (e.key === STORAGE_KEY && (e.newValue === 'en' || e.newValue === 'km') && e.newValue !== currentLang) {
            setLang(e.newValue, { persist: false, broadcast: false });
        }
    });

    // Public API
    window.AppI18n = {
        getLang: () => currentLang,
        setLang,
        toggleLang,
        t,
        apply,
        broadcastToFrames
    };

    function init() {
        currentLang = getSavedLang();
        injectStandaloneSwitcherIfNeeded();
        apply(document.body);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
