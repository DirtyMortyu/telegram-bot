import telebot
from telebot.types import InputMediaPhoto, InputMediaVideo
import yt_dlp
import requests
import re
import os
import subprocess
import time
from datetime import datetime
import tempfile
import shutil
import json
from telebot import apihelper

# === НАСТРОЙКИ ===
BOT_TOKEN = "7420217302:AAGHDlfWQS7Lc_tXUqbPRaD-4crIxVadjjQ"
OWNER_ID = "913074425"

ACCESS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "access.json")

def load_access():
    if os.path.exists(ACCESS_FILE):
        try:
            with open(ACCESS_FILE, 'r') as f:
                data = json.load(f)
                return set(str(x) for x in data.get("users", [])), set(str(x) for x in data.get("groups", []))
        except Exception:
            pass
    return {"913074425", "2074307964"}, set()

def save_access(users, groups):
    with open(ACCESS_FILE, 'w') as f:
        json.dump({"users": list(users), "groups": list(groups)}, f, indent=2)

ALLOWED_USERS, ALLOWED_GROUPS = load_access()



apihelper.proxy = {'https': 'socks5h://127.0.0.1:10808'}
bot = telebot.TeleBot(BOT_TOKEN)

# === ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ===
def has_access(user_id, chat_id=None):
    return str(user_id) in ALLOWED_USERS or (chat_id and str(chat_id) in ALLOWED_GROUPS)

def is_youtube_url(url):
    patterns = [
        r'https?://(www\.)?(youtube\.com|youtu\.be)/.+',
        r'https?://youtube\.com/shorts/.+',
    ]
    for pattern in patterns:
        if re.match(pattern, url, re.IGNORECASE):
            return True
    return False

def is_tiktok_url(url):
    patterns = [
        r'https?://(www\.)?tiktok\.com/.+',
        r'https?://vm\.tiktok\.com/.+',
        r'https?://vt\.tiktok\.com/.+',
    ]
    for pattern in patterns:
        if re.match(pattern, url, re.IGNORECASE):
            return True
    return False

def is_instagram_url(url):
    patterns = [
        r'https?://(www\.)?instagram\.com/(p|reel|tv)/.+',
        r'https?://(www\.)?instagram\.com/stories/.+',
    ]
    for pattern in patterns:
        if re.match(pattern, url, re.IGNORECASE):
            return True
    return False

def is_youtube_shorts(url):
    """Проверяем, это ли YouTube Shorts"""
    return 'shorts' in url.lower()

def download_video_simple(url, max_retries=3):
    """Простое скачивание видео с повторными попытками (КАК У TIKTOK)"""
    for attempt in range(max_retries):
        try:
            # ОПТИМИЗИРОВАННЫЕ настройки как для TikTok
            ydl_opts = {
                'format': 'best[ext=mp4]/best',
                'quiet': True,
                'no_warnings': True,
                'socket_timeout': 10,  # Уменьшили до 10 секунд
                'retries': 3,  # Меньше попыток
                'fragment_retries': 3,
                'no_check_certificate': True,  # ВАЖНО: отключаем проверку SSL
                'extractor_args': {
                    'youtube': {
                        'skip': ['hls', 'dash'],
                        'player_client': ['android'],  # Используем мобильный клиент
                    }
                },
                'http_headers': {
                    'User-Agent': 'Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36',
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                    'Accept-Language': 'en-US,en;q=0.5',
                    'Accept-Encoding': 'gzip, deflate',
                }
            }
            
            # Создаем временную папку
            temp_dir = tempfile.mkdtemp()
            ydl_opts['outtmpl'] = os.path.join(temp_dir, 'video.%(ext)s')
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                
                # Находим скачанный файл
                filename = ydl.prepare_filename(info)
                if not os.path.exists(filename):
                    # Ищем файл в temp_dir
                    for file in os.listdir(temp_dir):
                        if file.endswith('.mp4'):
                            filename = os.path.join(temp_dir, file)
                            break
                
                if os.path.exists(filename):
                    return {
                        'success': True,
                        'filename': filename,
                        'title': info.get('title', 'Video'),
                        'duration': info.get('duration', 0),
                        'temp_dir': temp_dir,
                        'is_shorts': 'shorts' in url.lower()
                    }
            
            return {'success': False, 'error': 'Файл не найден'}
            
        except Exception as e:
            error_msg = str(e)
            if attempt < max_retries - 1:
                print(f"Попытка {attempt + 1} не удалась, пробую снова...")
                time.sleep(1)  # Короткая пауза
                continue
            else:
                return {'success': False, 'error': f"После {max_retries} попыток: {error_msg[:100]}"}

def download_youtube_via_api(url):
    """Скачивание YouTube через API (АНАЛОГИЧНО TIKTOK API)"""
    try:
        # Получаем ID видео из URL
        video_id = None
        
        # Извлекаем ID из разных форматов YouTube
        if 'youtu.be/' in url:
            video_id = url.split('youtu.be/')[1].split('?')[0]
        elif 'youtube.com/watch?v=' in url:
            video_id = url.split('v=')[1].split('&')[0]
        elif 'youtube.com/shorts/' in url:
            video_id = url.split('shorts/')[1].split('?')[0]
        
        if not video_id:
            return {'success': False, 'error': 'Не удалось извлечь ID видео'}
        
        # Метод 1: Используем API как для TikTok
        api_urls = [
            f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json",
            f"https://noembed.com/embed?url=https://www.youtube.com/watch?v={video_id}",
        ]
        
        for api_url in api_urls:
            try:
                headers = {'User-Agent': 'Mozilla/5.0'}
                response = requests.get(api_url, headers=headers, timeout=5)
                
                if response.status_code == 200:
                    data = response.json()
                    title = data.get('title', 'YouTube Video')
                    
                    # Теперь скачиваем через yt-dlp с полученными данными
                    return download_video_simple(url)
                    
            except:
                continue
        
        # Метод 2: Прямое скачивание с облегченными настройками
        return download_video_simple(url)
        
    except Exception as e:
        return {'success': False, 'error': f"YouTube API: {str(e)}"}


    """Обработка YouTube (ПЕРЕПИСАННАЯ как TikTok)"""
    if not has_access(message.from_user.id, message.chat.id):
        return
    
    url = message.text.strip()
    is_shorts = 'shorts' in url.lower()
    
    if is_shorts:
        status_text = "📱 *Скачиваю YouTube Shorts...*\n_Использую быстрый метод..._"
        platform = "YouTube Shorts"
    else:
        status_text = "🎬 *Скачиваю YouTube видео...*\n_Использую оптимизированный метод..._"
        platform = "YouTube"
    
    status = bot.reply_to(message, status_text, parse_mode="Markdown")
    
    try:
        # Пробуем скачать через API метод (как у TikTok)
        result = download_youtube_via_api(url)
        
        if not result['success']:
            # Если API не сработал, пробуем простой метод
            result = download_video_simple(url)
        
        if result['success']:
            # Обрабатываем видео в 9:16 если это Shorts
            if is_shorts:
                temp_dir = result['temp_dir']
                original_file = result['filename']
                final_file = os.path.join(temp_dir, "video_9_16.mp4")
                
                # Применяем формат 9:16
                fix_video_9_16(original_file, final_file)
                
                if os.path.exists(final_file):
                    video_file = final_file
                else:
                    video_file = original_file
                
                caption = f"✅ {platform} (9:16)\n📹 {result['title']}"
            else:
                video_file = result['filename']
                caption = f"✅ {platform}\n📹 {result['title']}"
            
            # Отправляем видео
            with open(video_file, 'rb') as f:
                bot.send_video(
                    message.chat.id,
                    f,
                    caption=caption,
                    supports_streaming=True,
                    timeout=120
                )
            
            # Удаляем статус
            bot.delete_message(message.chat.id, status.message_id)
            
            # Очищаем временные файлы
            cleanup_temp_files(result['temp_dir'])
            
        else:
            # Детальное сообщение об ошибке
            error_msg = result['error']
            
            if "timed out" in error_msg:
                error_text = "❌ *Таймаут подключения*\n\nYouTube не отвечает. Попробуйте:\n1. Проверить интернет\n2. Подождать 5 минут\n3. Попробовать другую ссылку"
            elif "unavailable" in error_msg.lower():
                error_text = "❌ *Видео недоступно*\n\nВозможно видео удалено или приватное."
            elif "private" in error_msg.lower():
                error_text = "❌ *Приватное видео*\n\nЭто видео доступно только автору."
            else:
                error_text = f"❌ *Ошибка YouTube:*\n{error_msg[:150]}"
            
            bot.edit_message_text(
                error_text,
                message.chat.id,
                status.message_id,
                parse_mode="Markdown"
            )
            
    except Exception as e:
        bot.edit_message_text(
            f"❌ *Критическая ошибка:*\n{str(e)[:100]}",
            message.chat.id,
            status.message_id,
            parse_mode="Markdown"
        )
    """Простое скачивание видео с повторными попытками (КАК У TIKTOK)"""
    for attempt in range(max_retries):
        try:
            # ОПТИМИЗИРОВАННЫЕ настройки как для TikTok
            ydl_opts = {
                'format': 'best[ext=mp4]/best',
                'quiet': True,
                'no_warnings': True,
                'socket_timeout': 10,  # Уменьшили до 10 секунд
                'retries': 3,  # Меньше попыток
                'fragment_retries': 3,
                'no_check_certificate': True,  # ВАЖНО: отключаем проверку SSL
                'extractor_args': {
                    'youtube': {
                        'skip': ['hls', 'dash'],
                        'player_client': ['android'],  # Используем мобильный клиент
                    }
                },
                'http_headers': {
                    'User-Agent': 'Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36',
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                    'Accept-Language': 'en-US,en;q=0.5',
                    'Accept-Encoding': 'gzip, deflate',
                }
            }
            
            # Создаем временную папку
            temp_dir = tempfile.mkdtemp()
            ydl_opts['outtmpl'] = os.path.join(temp_dir, 'video.%(ext)s')
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                
                # Находим скачанный файл
                filename = ydl.prepare_filename(info)
                if not os.path.exists(filename):
                    # Ищем файл в temp_dir
                    for file in os.listdir(temp_dir):
                        if file.endswith('.mp4'):
                            filename = os.path.join(temp_dir, file)
                            break
                
                if os.path.exists(filename):
                    return {
                        'success': True,
                        'filename': filename,
                        'title': info.get('title', 'Video'),
                        'duration': info.get('duration', 0),
                        'temp_dir': temp_dir,
                        'is_shorts': 'shorts' in url.lower()
                    }
            
            return {'success': False, 'error': 'Файл не найден'}
            
        except Exception as e:
            error_msg = str(e)
            if attempt < max_retries - 1:
                print(f"Попытка {attempt + 1} не удалась, пробую снова...")
                time.sleep(1)  # Короткая пауза
                continue
            else:
                return {'success': False, 'error': f"После {max_retries} попыток: {error_msg[:100]}"}
def fix_video_9_16(input_path, output_path):
    """Исправляем видео в формат 9:16 (вертикальное как TikTok и YouTube Shorts)"""
    try:
        # Проверяем FFmpeg
        try:
            subprocess.run(['ffprobe', '-version'], capture_output=True, check=True)
            has_ffmpeg = True
        except:
            has_ffmpeg = False
            print("FFmpeg не найден, пропускаем обработку пропорций")
        
        if not has_ffmpeg:
            # Без FFmpeg просто копируем
            shutil.copy2(input_path, output_path)
            return True
        
        # Получаем информацию о видео
        cmd = [
            'ffprobe',
            '-v', 'error',
            '-select_streams', 'v:0',
            '-show_entries', 'stream=width,height',
            '-of', 'csv=p=0',
            input_path
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        
        if result.returncode == 0:
            dimensions = result.stdout.strip().split(',')
            if len(dimensions) >= 2:
                width = int(dimensions[0])
                height = int(dimensions[1])
                
                # Целевое соотношение для Shorts/TikTok: 9:16 (0.5625)
                target_ratio = 9/16
                current_ratio = width / height
                
                print(f"Размеры: {width}x{height}, соотношение: {current_ratio:.3f}")
                
                # Если соотношение уже нормальное (вертикальное), просто копируем
                if 0.5 <= current_ratio <= 0.7:  # Между 8:16 и 12:16
                    print("Видео уже вертикальное, пропускаем обработку")
                    shutil.copy2(input_path, output_path)
                    return True
                
                # Масштабируем видео до формата 9:16 с чёрными полосами (без обрезки)
                # Стандартный размер: 1080 ширина, 1920 высота для 9:16
                target_width = 1080
                target_height = 1920
                
                # Масштабируем видео так, чтобы оно полностью поместилось и добавляем чёрные полосы
                scale_filter = f"scale={target_width}:{target_height}:force_original_aspect_ratio=decrease,pad={target_width}:{target_height}:(ow-iw)/2:(oh-ih)/2:black"
                
                # Применяем фильтр с масштабированием и добавлением чёрных полос
                ffmpeg_cmd = [
                    'ffmpeg',
                    '-i', input_path,
                    '-vf', scale_filter,
                    '-c:v', 'libx264',
                    '-preset', 'fast',
                    '-crf', '23',
                    '-c:a', 'aac',
                    '-b:a', '128k',
                    '-y',
                    output_path
                ]
                
                print(f"Обрабатываем видео в формат 9:16 со чёрными полосами...")
                result = subprocess.run(ffmpeg_cmd, capture_output=True, text=True, timeout=60)
                
                if result.returncode == 0:
                    print("✅ Видео успешно обработано в формат 9:16")
                    return True
                else:
                    print(f"Ошибка обработки: {result.stderr[:200]}")
                    # Если FFmpeg ошибся, просто копируем оригинал
                    shutil.copy2(input_path, output_path)
                    return True
        
        # Если что-то пошло не так, просто копируем
        shutil.copy2(input_path, output_path)
        return True
        
    except Exception as e:
        print(f"Ошибка обработки видео: {e}")
        try:
            shutil.copy2(input_path, output_path)
            return True
        except:
            return False

def download_tiktok_media(url):
    """Скачивание TikTok (видео, фото или карусель)"""
    try:
        # Пробуем через API
        api_url = f"https://www.tikwm.com/api/?url={url}&hd=1"
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'application/json',
        }
        
        response = requests.get(api_url, headers=headers, timeout=20)
        
        if response.status_code == 200:
            data = response.json()
            if data.get('code') == 0:
                media_data = data['data']
                temp_dir = tempfile.mkdtemp()
                
                # Функция для скачивания с повторами
                def download_file(file_url, filename, max_attempts=3):
                    """Скачивает файл с несколькими попытками"""
                    for attempt in range(max_attempts):
                        try:
                            response = requests.get(
                                file_url,
                                headers=headers,
                                timeout=20
                            )
                            if response.status_code == 200:
                                with open(filename, 'wb') as f:
                                    f.write(response.content)
                                return filename
                        except requests.exceptions.Timeout:
                            if attempt < max_attempts - 1:
                                print(f"⏱️ Таймаут при скачивании ({attempt + 1}/{max_attempts}), повторяем...")
                                time.sleep(2)
                                continue
                        except Exception as e:
                            if attempt < max_attempts - 1:
                                print(f"⚠️ Ошибка скачивания ({attempt + 1}/{max_attempts}): {str(e)[:50]}")
                                time.sleep(2)
                                continue
                    return None
                
                # Получаем информацию об авторе
                author_data = media_data.get('author')
                if isinstance(author_data, dict):
                    author_name = author_data.get('nickname', 'Unknown')
                else:
                    author_name = str(author_data) if author_data else 'Unknown'
                
                def download_music(mdata):
                    """Скачивает музыку без блокировки основной операции"""
                    try:
                        music_url = None
                        music_title = 'Audio'
                        music_author = 'Unknown'

                        # Вариант 1: music_info — объект с play/title/author
                        music_info = mdata.get('music_info')
                        if isinstance(music_info, dict):
                            music_url = music_info.get('play')
                            music_title = music_info.get('title', 'Audio')
                            music_author = music_info.get('author', 'Unknown')

                        # Вариант 2: music — прямая строка-URL
                        if not music_url:
                            raw = mdata.get('music')
                            if isinstance(raw, str) and raw.startswith('http'):
                                music_url = raw

                        # Вариант 3: music — объект (старый формат) с playUrl
                        if not music_url:
                            raw = mdata.get('music')
                            if isinstance(raw, dict):
                                music_url = raw.get('playUrl') or raw.get('play')
                                music_title = raw.get('title', music_title)

                        if not music_url:
                            return None, music_title, music_author

                        audio_temp_file = os.path.join(temp_dir, "audio.mp3")
                        print("🎵 Скачиваю музыку TikTok...")
                        resp = requests.get(music_url, headers=headers, timeout=15)
                        if resp.status_code == 200:
                            with open(audio_temp_file, 'wb') as af:
                                af.write(resp.content)
                            return audio_temp_file, music_title, music_author
                    except Exception as e:
                        print(f"⚠️ Музыка недоступна: {str(e)[:60]}")
                    return None, 'Audio', 'Unknown'

                # Проверяем тип контента
                # 1. Сначала фото/карусель — у фото-постов тоже есть 'play' (слайдшоу), проверяем первыми
                # API возвращает 'images' (массив URL-строк) или 'imageList' (массив объектов)
                image_list = media_data.get('images') or media_data.get('imageList')
                if image_list and isinstance(image_list, list) and len(image_list) > 0:
                    print(f"📸 Скачиваю {len(image_list)} фото TikTok...")
                    photos = []

                    for idx, image_data in enumerate(image_list):
                        if isinstance(image_data, dict):
                            image_url = (image_data.get('imageURL') or
                                         image_data.get('imageURI') or
                                         image_data.get('imageFullHD') or
                                         image_data.get('url'))
                        elif isinstance(image_data, str):
                            image_url = image_data
                        else:
                            image_url = None

                        if image_url:
                            img_file = os.path.join(temp_dir, f"photo_{idx}.jpg")
                            print(f"  📷 Фото {idx + 1}/{len(image_list)}...")
                            if download_file(image_url, img_file, max_attempts=3):
                                photos.append(img_file)

                    if photos:
                        audio_file, music_title, music_author = download_music(media_data)
                        return {
                            'success': True,
                            'type': 'photos',
                            'filenames': photos,
                            'count': len(photos),
                            'title': media_data.get('title', 'TikTok Photos'),
                            'author': author_name,
                            'audio_file': audio_file,
                            'music_title': music_title,
                            'music_author': music_author,
                            'temp_dir': temp_dir
                        }
                    else:
                        return {'success': False, 'error': 'Не удалось скачать фотографии'}

                # 2. Видео
                video_url = media_data.get('hdplay') or media_data.get('play')
                if video_url:
                    print("📹 Скачиваю видео TikTok...")
                    original_file = os.path.join(temp_dir, "tiktok.mp4")

                    if download_file(video_url, original_file, max_attempts=3):
                        final_file = os.path.join(temp_dir, "tiktok_final.mp4")
                        fix_video_9_16(original_file, final_file)
                        audio_file, music_title, music_author = download_music(media_data)
                        return {
                            'success': True,
                            'type': 'video',
                            'filename': final_file if os.path.exists(final_file) else original_file,
                            'title': media_data.get('title', 'TikTok Video'),
                            'author': author_name,
                            'audio_file': audio_file,
                            'music_title': music_title,
                            'music_author': music_author,
                            'temp_dir': temp_dir
                        }
                    else:
                        return {'success': False, 'error': 'Не удалось скачать видео после 3 попыток'}

                return {'success': False, 'error': 'Контент не поддерживается'}
        
        # Если API не сработал, используем простой метод
        return download_video_simple(url)
        
    except Exception as e:
        return {'success': False, 'error': f"TikTok: {str(e)}"}

def download_tiktok_video(url):
    """Скачивание TikTok (обратная совместимость)"""
    return download_tiktok_media(url)

def download_instagram_media(url):
    """Скачивание Instagram (фото, видео, карусель)"""
    try:
        temp_dir = tempfile.mkdtemp()

        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'socket_timeout': 30,
            'retries': 3,
            'no_check_certificate': True,
            'outtmpl': os.path.join(temp_dir, '%(autonumber)s.%(ext)s'),
            'http_headers': {
                'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 14_0 like Mac OS X) AppleWebKit/605.1.15',
            }
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            title = info.get('title', 'Instagram')

        all_files = sorted([
            os.path.join(temp_dir, f)
            for f in os.listdir(temp_dir)
            if os.path.isfile(os.path.join(temp_dir, f))
        ])

        if not all_files:
            return {'success': False, 'error': 'Файлы не найдены'}

        photo_exts = {'.jpg', '.jpeg', '.png', '.webp'}

        if len(all_files) == 1:
            filepath = all_files[0]
            ext = os.path.splitext(filepath)[1].lower()
            media_type = 'photo' if ext in photo_exts else 'video'
            return {
                'success': True,
                'type': media_type,
                'filename': filepath,
                'title': title,
                'temp_dir': temp_dir
            }
        else:
            file_types = []
            for f in all_files:
                ext = os.path.splitext(f)[1].lower()
                file_types.append('photo' if ext in photo_exts else 'video')
            return {
                'success': True,
                'type': 'carousel',
                'filenames': all_files,
                'file_types': file_types,
                'title': title,
                'temp_dir': temp_dir
            }

    except Exception as e:
        return {'success': False, 'error': f"Instagram: {str(e)[:100]}"}

def cleanup_temp_files(temp_dir):
    """Очистка временных файлов"""
    try:
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
    except:
        pass

# === УПРАВЛЕНИЕ ДОСТУПОМ (только владелец) ===
def is_owner(user_id):
    return str(user_id) == OWNER_ID

@bot.message_handler(commands=['adduser'])
def cmd_adduser(message):
    if not is_owner(message.from_user.id):
        bot.reply_to(message, "🚫 Только владелец может управлять доступом")
        return
    parts = message.text.strip().split()
    if len(parts) != 2:
        bot.reply_to(message, "Использование: /adduser <user_id>")
        return
    uid = parts[1]
    ALLOWED_USERS.add(uid)
    save_access(ALLOWED_USERS, ALLOWED_GROUPS)
    bot.reply_to(message, f"✅ Пользователь `{uid}` добавлен", parse_mode="Markdown")

@bot.message_handler(commands=['removeuser'])
def cmd_removeuser(message):
    if not is_owner(message.from_user.id):
        bot.reply_to(message, "🚫 Только владелец может управлять доступом")
        return
    parts = message.text.strip().split()
    if len(parts) != 2:
        bot.reply_to(message, "Использование: /removeuser <user_id>")
        return
    uid = parts[1]
    if uid == OWNER_ID:
        bot.reply_to(message, "❌ Нельзя удалить владельца")
        return
    if uid in ALLOWED_USERS:
        ALLOWED_USERS.discard(uid)
        save_access(ALLOWED_USERS, ALLOWED_GROUPS)
        bot.reply_to(message, f"✅ Пользователь `{uid}` удалён", parse_mode="Markdown")
    else:
        bot.reply_to(message, f"⚠️ Пользователь `{uid}` не найден", parse_mode="Markdown")

@bot.message_handler(commands=['addgroup'])
def cmd_addgroup(message):
    if not is_owner(message.from_user.id):
        bot.reply_to(message, "🚫 Только владелец может управлять доступом")
        return
    parts = message.text.strip().split()
    if len(parts) == 2:
        gid = parts[1]
    elif message.chat.type in ('group', 'supergroup'):
        gid = str(message.chat.id)
    else:
        bot.reply_to(message, "Использование: /addgroup <group_id> или отправь команду в нужной группе")
        return
    ALLOWED_GROUPS.add(gid)
    save_access(ALLOWED_USERS, ALLOWED_GROUPS)
    bot.reply_to(message, f"✅ Группа `{gid}` добавлена", parse_mode="Markdown")

@bot.message_handler(commands=['removegroup'])
def cmd_removegroup(message):
    if not is_owner(message.from_user.id):
        bot.reply_to(message, "🚫 Только владелец может управлять доступом")
        return
    parts = message.text.strip().split()
    if len(parts) == 2:
        gid = parts[1]
    elif message.chat.type in ('group', 'supergroup'):
        gid = str(message.chat.id)
    else:
        bot.reply_to(message, "Использование: /removegroup <group_id> или отправь команду в нужной группе")
        return
    if gid in ALLOWED_GROUPS:
        ALLOWED_GROUPS.discard(gid)
        save_access(ALLOWED_USERS, ALLOWED_GROUPS)
        bot.reply_to(message, f"✅ Группа `{gid}` удалена", parse_mode="Markdown")
    else:
        bot.reply_to(message, f"⚠️ Группа `{gid}` не найдена", parse_mode="Markdown")

@bot.message_handler(commands=['listaccess'])
def cmd_listaccess(message):
    if not is_owner(message.from_user.id):
        bot.reply_to(message, "🚫 Только владелец может смотреть список доступа")
        return
    users_str = "\n".join(f"  • `{u}`" for u in sorted(ALLOWED_USERS)) or "  (пусто)"
    groups_str = "\n".join(f"  • `{g}`" for g in sorted(ALLOWED_GROUPS)) or "  (пусто)"
    text = f"*Разрешённые пользователи:*\n{users_str}\n\n*Разрешённые группы:*\n{groups_str}"
    bot.reply_to(message, text, parse_mode="Markdown")

@bot.message_handler(commands=['myid'])
def cmd_myid(message):
    bot.reply_to(
        message,
        f"👤 Твой ID: `{message.from_user.id}`\n💬 ID чата: `{message.chat.id}`",
        parse_mode="Markdown"
    )

# === КОМАНДЫ БОТА ===
@bot.message_handler(commands=['start'])
def start_command(message):
    if not has_access(message.from_user.id, message.chat.id):
        bot.reply_to(message, "🚫 Нет доступа")
        return
    
    welcome = f"""
🎬 *БОТ ДЛЯ СКАЧИВАНИЯ МЕДИА*

✅ *Поддерживаемые платформы:*
• YouTube / YouTube Shorts
• TikTok (видео, фото, карусель)
• Instagram (фото, видео, reels, карусель)

⚡ *Особенности:*
• Быстрое скачивание (30 сек таймаут)
• Автоматические повторы при ошибках
• Форматирование в 9:16 для вертикальных видео

📱 *Отправьте ссылку — бот скачает всё сам!*

⏱ *Таймаут:* 30 секунд
🔄 *Повторы:* 3 раза
"""
    
    bot.send_message(message.chat.id, welcome, parse_mode="Markdown")

# === ОБРАБОТКА YOUTUBE ===
@bot.message_handler(func=lambda msg: is_youtube_url(msg.text.strip()))
def handle_youtube(message):
    if not has_access(message.from_user.id, message.chat.id):
        return
    
    url = message.text.strip()
    is_shorts = is_youtube_shorts(url)
    
    if is_shorts:
        status_text = "📱 *Скачиваю YouTube Shorts...*\n_Формат: 9:16 (вертикальное)_"
    else:
        status_text = "🎬 *Скачиваю YouTube видео...*\n_Ожидание: 30 секунд_"
    
    status = bot.reply_to(message, status_text, parse_mode="Markdown")
    
    try:
        # Скачиваем видео
        result = download_video_simple(url)
        
        if result['success']:
            if is_shorts:
                # Для Shorts обрабатываем в формат 9:16
                temp_dir = result['temp_dir']
                original_file = result['filename']
                final_file = os.path.join(temp_dir, "shorts_9_16.mp4")
                
                fix_video_9_16(original_file, final_file)
                
                if os.path.exists(final_file):
                    video_file = final_file
                else:
                    video_file = original_file
                
                caption = f"✅ YouTube Shorts (9:16)\n📹 {result['title']}"
            else:
                # Для обычных видео оставляем как есть
                video_file = result['filename']
                caption = f"✅ YouTube видео\n📹 {result['title']}"
            
            # Отправляем видео
            with open(video_file, 'rb') as f:
                bot.send_video(
                    message.chat.id,
                    f,
                    caption=caption,
                    supports_streaming=True,
                    timeout=180
                )
            
            # Удаляем статус
            bot.delete_message(message.chat.id, status.message_id)
            
            # Очищаем временные файлы
            cleanup_temp_files(result['temp_dir'])
            
        else:
            bot.edit_message_text(
                f"❌ *Ошибка скачивания:*\n{result['error'][:200]}",
                message.chat.id,
                status.message_id,
                parse_mode="Markdown"
            )
            
    except Exception as e:
        bot.edit_message_text(
            f"❌ *Неожиданная ошибка:*\n{str(e)[:150]}",
            message.chat.id,
            status.message_id,
            parse_mode="Markdown"
        )

# === ОБРАБОТКА TIKTOK ===
@bot.message_handler(func=lambda msg: is_tiktok_url(msg.text.strip()))
def handle_tiktok(message):
    if not has_access(message.from_user.id, message.chat.id):
        return
    
    url = message.text.strip()
    status = bot.reply_to(message, "🎵 *Скачиваю TikTok...*\n_Определяю тип контента..._", parse_mode="Markdown")
    
    try:
        result = download_tiktok_media(url)
        
        if result['success']:
            # === ВИДЕО ===
            if result['type'] == 'video':
                file_size = os.path.getsize(result['filename'])
                file_size_mb = file_size / (1024 * 1024)
                
                if file_size_mb > 50:
                    bot.edit_message_text(
                        f"⚠️ Видео слишком большое ({file_size_mb:.1f} MB)\n"
                        "TikTok видео может быть большим.",
                        message.chat.id,
                        status.message_id
                    )
                else:
                    caption = f"✅ TikTok видео (9:16)\n📹 {result['title']}"
                    
                    # Отправляем видео
                    with open(result['filename'], 'rb') as f:
                        bot.send_video(
                            message.chat.id,
                            f,
                            caption=caption,
                            supports_streaming=True,
                            timeout=180
                        )
                    
                    # Отправляем аудио если есть
                    if result.get('audio_file') and os.path.exists(result['audio_file']):
                        try:
                            with open(result['audio_file'], 'rb') as f:
                                bot.send_audio(
                                    message.chat.id,
                                    f,
                                    title=result.get('music_title', 'TikTok Audio'),
                                    performer=result.get('music_author') or result.get('author', 'Unknown'),
                                    timeout=60
                                )
                        except Exception as e:
                            print(f"⚠️ Не удалось отправить аудио: {e}")
                    
                    # Удаляем статус
                    try:
                        bot.delete_message(message.chat.id, status.message_id)
                    except:
                        pass
            
            # === ФОТОГРАФИИ/КАРУСЕЛЬ ===
            elif result['type'] == 'photos':
                photos_count = result['count']
                caption_text = f"✅ TikTok фотографии ({photos_count})\n📸 {result['title']}"
                
                # Если одна фото
                if photos_count == 1:
                    with open(result['filenames'][0], 'rb') as f:
                        bot.send_photo(
                            message.chat.id,
                            f,
                            caption=caption_text,
                            timeout=60
                        )
                else:
                    # Если несколько фото - отправляем альбомами по 10 (лимит Telegram)
                    valid_files = [f for f in result['filenames'] if os.path.exists(f)]
                    chunk_size = 10
                    for chunk_start in range(0, len(valid_files), chunk_size):
                        chunk = valid_files[chunk_start:chunk_start + chunk_size]
                        media_group = []
                        for idx, photo_file in enumerate(chunk):
                            caption = caption_text if (chunk_start == 0 and idx == 0) else None
                            media_group.append(InputMediaPhoto(open(photo_file, 'rb'), caption=caption))
                        bot.send_media_group(message.chat.id, media_group, timeout=180)
                
                # Отправляем аудио если есть
                if result.get('audio_file') and os.path.exists(result['audio_file']):
                    try:
                        with open(result['audio_file'], 'rb') as f:
                            bot.send_audio(
                                message.chat.id,
                                f,
                                title=result.get('music_title', 'TikTok Audio'),
                                performer=result.get('music_author') or result.get('author', 'Unknown'),
                                timeout=60
                            )
                    except Exception as e:
                        print(f"⚠️ Не удалось отправить аудио: {e}")

                # Удаляем статус
                try:
                    bot.delete_message(message.chat.id, status.message_id)
                except:
                    pass

            # Очищаем временные файлы
            cleanup_temp_files(result.get('temp_dir', ''))
            
        else:
            bot.edit_message_text(
                f"❌ *Ошибка TikTok:*\n{result['error']}",
                message.chat.id,
                status.message_id,
                parse_mode="Markdown"
            )
            
    except Exception as e:
        bot.edit_message_text(
            f"❌ *Ошибка:* {str(e)[:100]}",
            message.chat.id,
            status.message_id
        )

# === ОБРАБОТКА INSTAGRAM ===
@bot.message_handler(func=lambda msg: is_instagram_url(msg.text.strip()))
def handle_instagram(message):
    if not has_access(message.from_user.id, message.chat.id):
        return

    url = message.text.strip()
    status = bot.reply_to(message, "📸 *Скачиваю Instagram...*\n_Определяю тип контента..._", parse_mode="Markdown")

    try:
        result = download_instagram_media(url)

        if result['success']:
            media_type = result['type']

            if media_type == 'video':
                caption = f"✅ Instagram видео\n📹 {result['title']}"
                with open(result['filename'], 'rb') as f:
                    bot.send_video(message.chat.id, f, caption=caption, supports_streaming=True, timeout=180)

            elif media_type == 'photo':
                caption = f"✅ Instagram фото\n📸 {result['title']}"
                with open(result['filename'], 'rb') as f:
                    bot.send_photo(message.chat.id, f, caption=caption, timeout=60)

            elif media_type == 'carousel':
                filenames = result['filenames']
                file_types = result['file_types']
                caption_text = f"✅ Instagram карусель ({len(filenames)})\n📸 {result['title']}"

                if len(filenames) == 1:
                    if file_types[0] == 'photo':
                        with open(filenames[0], 'rb') as f:
                            bot.send_photo(message.chat.id, f, caption=caption_text, timeout=60)
                    else:
                        with open(filenames[0], 'rb') as f:
                            bot.send_video(message.chat.id, f, caption=caption_text, supports_streaming=True, timeout=180)
                else:
                    media_group = []
                    for idx, (filename, ftype) in enumerate(zip(filenames, file_types)):
                        if os.path.exists(filename):
                            caption = caption_text if idx == 0 else None
                            if ftype == 'photo':
                                media_group.append(InputMediaPhoto(open(filename, 'rb'), caption=caption))
                            else:
                                media_group.append(InputMediaVideo(open(filename, 'rb'), caption=caption))
                    if media_group:
                        bot.send_media_group(message.chat.id, media_group, timeout=180)

            try:
                bot.delete_message(message.chat.id, status.message_id)
            except:
                pass

            cleanup_temp_files(result.get('temp_dir', ''))

        else:
            bot.edit_message_text(
                f"❌ *Ошибка Instagram:*\n{result['error']}",
                message.chat.id,
                status.message_id,
                parse_mode="Markdown"
            )

    except Exception as e:
        bot.edit_message_text(
            f"❌ *Ошибка:* {str(e)[:100]}",
            message.chat.id,
            status.message_id
        )

# === УНИВЕРСАЛЬНЫЙ ОБРАБОТЧИК ===
@bot.message_handler(func=lambda msg: 'youtube.com' in msg.text or 'youtu.be' in msg.text or 'tiktok.com' in msg.text or 'instagram.com' in msg.text)
def universal_handler(message):
    """Универсальный обработчик для быстрого теста"""
    if not has_access(message.from_user.id, message.chat.id):
        return

    url = message.text.strip()

    if 'tiktok' in url.lower():
        handle_tiktok(message)
    elif 'instagram' in url.lower():
        handle_instagram(message)
    else:
        handle_youtube(message)

# === ЗАПУСК ===
if __name__ == "__main__":
    print("="*60)
    print("🤖 БОТ ДЛЯ ВЕРТИКАЛЬНЫХ ВИДЕО 9:16")
    print("="*60)
    print("🎯 Формат 9:16 для:")
    print("• YouTube Shorts")
    print("• TikTok видео")
    print("="*60)
    print(f"👑 Владелец: {OWNER_ID}")
    print(f"👥 Разрешённые пользователи: {', '.join(ALLOWED_USERS)}")
    print("="*60)
    print("⚡ Настройки:")
    print("• Таймаут: 30 секунд")
    print("• Повторы: 3 раза")
    print("• Формат: 9:16")
    print("="*60)
    print("🚀 Бот запущен...")
    print("="*60)
    
    bot.polling(none_stop=True)
