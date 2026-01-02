import telebot
import yt_dlp
import requests
import re
import os
import subprocess
import time
from datetime import datetime
import tempfile
import shutil

# === НАСТРОЙКИ ===
BOT_TOKEN = "7420217302:AAGHDlfWQS7Lc_tXUqbPRaD-4crIxVadjjQ"
OWNER_ID = "913074425"
FRIEND_ID = "2074307964"

ALLOWED_USERS = [OWNER_ID, FRIEND_ID]
bot = telebot.TeleBot(BOT_TOKEN)

# === ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ===91.222.238.6u.eNJpz,u^1?z4
def has_access(user_id):
    return str(user_id) in ALLOWED_USERS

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
    if not has_access(message.from_user.id):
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
                
                # Если соотношение близкое к 9:16, не меняем
                if abs(current_ratio - target_ratio) < 0.1:
                    print("Соотношение близкое к 9:16, пропускаем обработку")
                    shutil.copy2(input_path, output_path)
                    return True
                
                # Определяем фильтр для вертикального видео
                if current_ratio > target_ratio:  # Горизонтальное видео
                    # Обрезаем по бокам
                    new_width = int(height * target_ratio)
                    crop_filter = f"crop={new_width}:{height}:(in_w-{new_width})/2:0"
                else:  # Уже вертикальное, но не идеально
                    # Масштабируем до 1080x1920 (стандарт для вертикального)
                    scale_filter = "scale=-2:1920"
                    
                    # Применяем масштабирование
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
                    
                    result = subprocess.run(ffmpeg_cmd, capture_output=True, text=True, timeout=30)
                    if result.returncode == 0:
                        return True
                    else:
                        print(f"Ошибка масштабирования: {result.stderr[:200]}")
                        shutil.copy2(input_path, output_path)
                        return True
                
                # Применяем обрезку
                ffmpeg_cmd = [
                    'ffmpeg',
                    '-i', input_path,
                    '-vf', crop_filter,
                    '-c:v', 'libx264',
                    '-preset', 'fast',
                    '-crf', '23',
                    '-c:a', 'aac',
                    '-b:a', '128k',
                    '-y',
                    output_path
                ]
                
                print(f"Обрезаем видео до формата 9:16...")
                result = subprocess.run(ffmpeg_cmd, capture_output=True, text=True, timeout=30)
                
                if result.returncode == 0:
                    print("✅ Видео успешно обработано в формат 9:16")
                    return True
                else:
                    print(f"Ошибка обрезки: {result.stderr[:200]}")
        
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

def download_tiktok_video(url):
    """Скачивание TikTok"""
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
                video_data = data['data']
                video_url = video_data.get('hdplay') or video_data.get('play')
                
                if video_url:
                    # Скачиваем видео
                    video_response = requests.get(video_url, headers=headers, timeout=30)
                    
                    if video_response.status_code == 200:
                        # Сохраняем временный файл
                        temp_dir = tempfile.mkdtemp()
                        original_file = os.path.join(temp_dir, "tiktok.mp4")
                        
                        with open(original_file, 'wb') as f:
                            f.write(video_response.content)
                        
                        # Обрабатываем в формат 9:16
                        final_file = os.path.join(temp_dir, "tiktok_final.mp4")
                        fix_video_9_16(original_file, final_file)
                        
                        return {
                            'success': True,
                            'filename': final_file if os.path.exists(final_file) else original_file,
                            'title': video_data.get('title', 'TikTok Video'),
                            'author': video_data.get('author', {}).get('nickname', 'Unknown'),
                            'temp_dir': temp_dir
                        }
        
        # Если API не сработал, используем простой метод
        return download_video_simple(url)
        
    except Exception as e:
        return {'success': False, 'error': f"TikTok: {str(e)}"}

def cleanup_temp_files(temp_dir):
    """Очистка временных файлов"""
    try:
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
    except:
        pass

# === КОМАНДЫ БОТА ===
@bot.message_handler(commands=['start'])
def start_command(message):
    if not has_access(message.from_user.id):
        bot.reply_to(message, "🚫 Нет доступа")
        return
    
    welcome = f"""
🎬 *БОТ ДЛЯ ВЕРТИКАЛЬНЫХ ВИДЕО*

✅ *Формат 9:16 для:*
• YouTube Shorts
• TikTok видео

⚡ *Особенности:*
• Быстрое скачивание (30 сек таймаут)
• Автоматические повторы при ошибках
• Форматирование в 9:16

📱 *Отправьте ссылку на видео!*

⏱ *Таймаут:* 30 секунд
🔄 *Повторы:* 3 раза
🎯 *Формат:* 9:16 (вертикальное)
"""
    
    bot.send_message(message.chat.id, welcome, parse_mode="Markdown")

# === ОБРАБОТКА YOUTUBE ===
@bot.message_handler(func=lambda msg: is_youtube_url(msg.text.strip()))
def handle_youtube(message):
    if not has_access(message.from_user.id):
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
    if not has_access(message.from_user.id):
        return
    
    url = message.text.strip()
    status = bot.reply_to(message, "🎵 *Скачиваю TikTok...*\n_Формат: 9:16 (вертикальное)_", parse_mode="Markdown")
    
    try:
        result = download_tiktok_video(url)
        
        if result['success']:
            # Проверяем размер файла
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
                # Отправляем видео
                with open(result['filename'], 'rb') as f:
                    bot.send_video(
                        message.chat.id,
                        f,
                        caption=f"✅ TikTok видео (9:16)\n📹 {result['title']}",
                        supports_streaming=True,
                        timeout=180
                    )
                
                # Удаляем статус
                bot.delete_message(message.chat.id, status.message_id)
            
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

# === УНИВЕРСАЛЬНЫЙ ОБРАБОТЧИК ===
@bot.message_handler(func=lambda msg: 'youtube.com' in msg.text or 'youtu.be' in msg.text or 'tiktok.com' in msg.text)
def universal_handler(message):
    """Универсальный обработчик для быстрого теста"""
    if not has_access(message.from_user.id):
        return
    
    url = message.text.strip()
    
    if 'tiktok' in url.lower():
        handle_tiktok(message)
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
    print(f"👥 Друг: {FRIEND_ID}")
    print("="*60)
    print("⚡ Настройки:")
    print("• Таймаут: 30 секунд")
    print("• Повторы: 3 раза")
    print("• Формат: 9:16")
    print("="*60)
    print("🚀 Бот запущен...")
    print("="*60)
    
    bot.polling(none_stop=True)