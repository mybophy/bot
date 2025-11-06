import os
import sqlite3
import telebot
from telebot import types
import random
import time
import threading
from datetime import datetime, date, timedelta
import re
import logging
import requests
import json
import math

# ---------------------------
# CONFIGURATION
# ---------------------------

BOT_TOKEN = "8257922633:AAGQSlJMrNoi3acRoP0sAvu4UOiD80JQT_k"
ADMIN_ID = 7237912884
DB_PATH = "free_numbers_bot.db"
PROOF_CHANNEL_DEFAULT = "@RC_OPT"
ACTIVATION_CHANNEL_DEFAULT = "@TRICKSMASTAR"
HELP_VIDEO_URL = "https://t.me/RC_OTP/2"
API_KEY = "5894535334|6PUYZI7JOVXAL2"
API_BASE_URL = "https://number2.powerv1.site"

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# ---------------------------
# GLOBAL STATE VARIABLES
# ---------------------------

BROWSE = {}
ADMIN_STATE = {}
USER_SESSIONS = {}
USER_LAST_ACTIVITY = {}

# ---------------------------
# DATABASE SETUP - FIXED
# ---------------------------

def init_db():
    """Initialize database with all required tables - FIXED"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        
        # Create users table with enhanced fields
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                joined_at TEXT DEFAULT CURRENT_TIMESTAMP,
                last_active TEXT DEFAULT CURRENT_TIMESTAMP,
                banned INTEGER DEFAULT 0,
                points INTEGER DEFAULT 0,
                invited_by INTEGER DEFAULT 0,
                daily_bonus_claimed TEXT DEFAULT NULL,
                invite_points_awarded INTEGER DEFAULT 0,
                total_invites INTEGER DEFAULT 0,
                total_points_earned INTEGER DEFAULT 0
            )
        """)
        
        # Create settings table - FIXED: removed description column
        cur.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create proofs table with enhanced fields
        cur.execute("""
            CREATE TABLE IF NOT EXISTS proofs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                number TEXT,
                service TEXT,
                code TEXT,
                country TEXT,
                message TEXT,
                proof_type TEXT DEFAULT 'automatic',
                status TEXT DEFAULT 'published',
                posted_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        
        # Create active_numbers table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS active_numbers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                phone_number TEXT,
                country_iso TEXT,
                service TEXT,
                activation_time INTEGER,
                expiry_time INTEGER,
                status TEXT DEFAULT 'active',
                requests_count INTEGER DEFAULT 0,
                last_checked INTEGER,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        
        # Create points_history table with enhanced fields
        cur.execute("""
            CREATE TABLE IF NOT EXISTS points_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                points INTEGER,
                balance_after INTEGER,
                reason TEXT,
                details TEXT,
                admin_id INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        
        # Create invite_codes table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS invite_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                code TEXT UNIQUE,
                uses INTEGER DEFAULT 0,
                max_uses INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                expires_at TEXT,
                is_active INTEGER DEFAULT 1,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        
        # Create user_sessions table for better session management
        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                session_data TEXT,
                last_activity TEXT DEFAULT CURRENT_TIMESTAMP,
                expires_at TEXT,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        
        # Create admin_logs table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS admin_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                admin_id INTEGER,
                action TEXT,
                target_id INTEGER,
                details TEXT,
                ip_address TEXT,
                user_agent TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create system_stats table for better analytics
        cur.execute("""
            CREATE TABLE IF NOT EXISTS system_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stat_date TEXT UNIQUE,
                total_users INTEGER DEFAULT 0,
                new_users INTEGER DEFAULT 0,
                active_users INTEGER DEFAULT 0,
                total_points INTEGER DEFAULT 0,
                proofs_submitted INTEGER DEFAULT 0,
                numbers_used INTEGER DEFAULT 0,
                invites_sent INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Insert default settings - FIXED: removed description
        default_settings = [
            ("activation_channel", ACTIVATION_CHANNEL_DEFAULT),
            ("proof_channel", PROOF_CHANNEL_DEFAULT),
            ("daily_bonus_points", "10"),
            ("invite_points", "5"),
            ("admin_username", "@ADMIN"),
            ("help_video_url", HELP_VIDEO_URL),
            ("max_numbers_per_user", "5"),
            ("number_expiry_minutes", "30"),
            ("welcome_message", "🎉 مرحباً بك في بوت أرقام مجانية!"),
            ("auto_cleanup_hours", "24"),
            ("backup_enabled", "1"),
            ("notify_new_users", "1"),
            ("points_enabled", "1"),
            ("invite_system_enabled", "1"),
            ("forced_channel", ""),  # NEW: For forced subscription
            ("welcome_new_users", "1")  # NEW: Welcome new users
        ]
        
        for key, value in default_settings:
            cur.execute("""
                INSERT OR IGNORE INTO settings (key, value) 
                VALUES (?, ?)
            """, (key, value))
        
        # Create indexes for better performance
        cur.execute("CREATE INDEX IF NOT EXISTS idx_users_points ON users(points)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_users_banned ON users(banned)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_users_invited_by ON users(invited_by)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_proofs_user_id ON proofs(user_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_proofs_posted_at ON proofs(posted_at)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_points_history_user_id ON points_history(user_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_points_history_created_at ON points_history(created_at)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_active_numbers_user_id ON active_numbers(user_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_active_numbers_status ON active_numbers(status)")
        
        conn.commit()
        logger.info("Database initialized successfully with enhanced structure")
        
    except Exception as e:
        logger.error(f"Database initialization error: {e}")
        # Try to recreate database if there's an error
        try:
            conn.close()
            os.remove(DB_PATH)
            init_db()
        except:
            pass
    finally:
        try:
            conn.close()
        except:
            pass

# Initialize database
init_db()

# ---------------------------
# DATABASE HELPERS - ENHANCED
# ---------------------------

def db_connect():
    """Create database connection with row factory and timeout"""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    # Enable WAL mode for better concurrent access
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA cache_size=-64000")  # 64MB cache
    return conn

def add_user_if_not_exists(user):
    """Add user to database if not exists - ENHANCED"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM users WHERE id = ?", (user.id,))
        existing_user = cur.fetchone()
        
        if not existing_user:
            cur.execute(
                """INSERT INTO users (id, username, first_name, last_name, last_active) 
                VALUES (?, ?, ?, ?, datetime('now'))""",
                (user.id, user.username or "", user.first_name or "", user.last_name or "")
            )
            conn.commit()
            logger.info(f"New user added: {user.id} - @{user.username}")
            
            # Send welcome message to new user if enabled
            if get_setting("welcome_new_users", "1") == "1":
                welcome_new_user(user)
            
            # Log admin about new user
            if get_setting("notify_new_users", "1") == "1":
                notify_admin_about_new_user(user)
                
            return True
        else:
            # Update last activity for existing user
            cur.execute("UPDATE users SET last_active = datetime('now') WHERE id = ?", (user.id,))
            conn.commit()
            return False
    except Exception as e:
        logger.error(f"Error adding user: {e}")
        return False
    finally:
        conn.close()

def update_user_activity(user_id):
    """Update user last activity timestamp"""
    USER_LAST_ACTIVITY[user_id] = time.time()
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE users SET last_active = datetime('now') WHERE id = ?", (user_id,))
        conn.commit()
    except Exception as e:
        logger.error(f"Error updating user activity: {e}")
    finally:
        conn.close()

def get_active_users_count(days=1):
    """Get count of active users in last N days"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT COUNT(DISTINCT id) as count 
            FROM users 
            WHERE last_active >= datetime('now', ?) 
            AND banned = 0
        """, (f"-{days} days",))
        result = cur.fetchone()
        return result["count"] if result else 0
    except Exception as e:
        logger.error(f"Error getting active users count: {e}")
        return 0
    finally:
        conn.close()

# ---------------------------
# ADMIN NOTIFICATION FUNCTIONS
# ---------------------------

def notify_admin_about_new_user(user):
    """Notify admin about new user"""
    try:
        admin_id = ADMIN_ID
        message = f"""🆕 <b>مستخدم جديد انضم للبوت</b>

👤 <b>المستخدم:</b> {user.first_name} {user.last_name or ''}
📛 <b>اليوزر:</b> @{user.username or 'بدون'}
🆔 <b>الايدي:</b> <code>{user.id}</code>
⏰ <b>الوقت:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

📊 <b>إحصائيات البوت:</b>
• 👥 إجمالي المستخدمين: <code>{get_user_count()}</code>
• 🎯 المستخدمين النشطين: <code>{get_active_users_count(1)}</code>"""
        
        safe_send(admin_id, message)
        logger.info(f"Admin notified about new user: {user.id}")
    except Exception as e:
        logger.error(f"Error notifying admin about new user: {e}")

def welcome_new_user(user):
    """Send welcome message to new user"""
    try:
        welcome_text = f"""🎉 <b>أهلاً وسهلاً بك {user.first_name}!</b>

شكراً لانضمامك إلى بوت أرقام مجانية! 🤖

📲 <b>يمكنك الآن:</b>
• 🗺️ الحصول على أرقام مجانية من مختلف الدول
• 📩 استقبال رموز التفعيل تلقائياً
• ✅ مشاركة إثباتات النجاح
• 🎁 الحصول على نقاط ومكافآت
• 👥 دعوة الأصدقاء وكسب المزيد

🚀 <b>لبدء الاستخدام:</b>
اضغط على <code>احصل على رقم</code> في القائمة الرئيسية

📞 <b>للتواصل مع الإدارة:</b>
{get_setting('admin_username', '@ADMIN')}

⚡ نتمنى لك تجربة ممتعة مع البوت!"""
        
        safe_send(user.id, welcome_text)
        logger.info(f"Welcome message sent to new user: {user.id}")
    except Exception as e:
        logger.error(f"Error sending welcome message: {e}")

def log_admin_action(admin_id, action, target_id=None, details=""):
    """Log admin actions for audit"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO admin_logs (admin_id, action, target_id, details) 
            VALUES (?, ?, ?, ?)
        """, (admin_id, action, target_id, details))
        conn.commit()
    except Exception as e:
        logger.error(f"Error logging admin action: {e}")
    finally:
        conn.close()

# ---------------------------
# API FUNCTIONS - ENHANCED WITH ERROR HANDLING
# ---------------------------

def api_get_countries(service="watsapp", provider=3):
    """Get countries list from API with enhanced error handling"""
    max_retries = 3
    for attempt in range(max_retries):
        try:
            url = f"{API_BASE_URL}?service={service}&action=contry&key={API_KEY}&provider={provider}"
            response = requests.get(url, timeout=15)
            
            if response.status_code == 200:
                data = response.json()
                if data.get('status') == 'success':
                    return data.get('contry', [])
                else:
                    logger.warning(f"API returned non-success status: {data.get('status')}")
            else:
                logger.warning(f"API returned status code: {response.status_code}")
                
        except requests.exceptions.Timeout:
            logger.warning(f"API timeout (attempt {attempt + 1}/{max_retries})")
            if attempt == max_retries - 1:
                logger.error("API timeout after all retries")
                return []
        except requests.exceptions.ConnectionError:
            logger.warning(f"API connection error (attempt {attempt + 1}/{max_retries})")
            if attempt == max_retries - 1:
                logger.error("API connection error after all retries")
                return []
        except Exception as e:
            logger.error(f"API Error getting countries: {e}")
            if attempt == max_retries - 1:
                return []
        
        # Wait before retry
        if attempt < max_retries - 1:
            time.sleep(2)
    
    return []

def api_get_number(service, country_code, provider=3):
    """Get number from API with enhanced error handling"""
    max_retries = 2
    for attempt in range(max_retries):
        try:
            url = f"{API_BASE_URL}?action=get_number&iso={country_code}&service={service}&key={API_KEY}&provider={provider}"
            response = requests.get(url, timeout=20)
            
            if response.status_code == 200:
                data = response.json()
                if data.get('status') == 'success':
                    return data
                else:
                    logger.warning(f"API get_number returned: {data.get('status')}")
                    return None
            else:
                logger.warning(f"API get_number status: {response.status_code}")
                
        except Exception as e:
            logger.error(f"API Error getting number (attempt {attempt + 1}): {e}")
            if attempt == max_retries - 1:
                return None
        
        if attempt < max_retries - 1:
            time.sleep(1)
    
    return None

def api_check_number(phone_number):
    """Check number for code from API with enhanced error handling"""
    max_retries = 2
    for attempt in range(max_retries):
        try:
            url = f"{API_BASE_URL}?action=check_number&key={API_KEY}&phone={phone_number}"
            response = requests.get(url, timeout=15)
            
            if response.status_code == 200:
                return response.json()
            else:
                logger.warning(f"API check_number status: {response.status_code}")
                
        except Exception as e:
            logger.error(f"API Error checking number (attempt {attempt + 1}): {e}")
            if attempt == max_retries - 1:
                return None
        
        if attempt < max_retries - 1:
            time.sleep(1)
    
    return None

def save_active_number(user_id, phone_number, country_iso, service):
    """Save active number to database with expiry time"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        activation_time = int(time.time())
        expiry_minutes = int(get_setting("number_expiry_minutes", "30"))
        expiry_time = activation_time + (expiry_minutes * 60)
        
        cur.execute("""
            INSERT INTO active_numbers 
            (user_id, phone_number, country_iso, service, activation_time, expiry_time) 
            VALUES (?, ?, ?, ?, ?, ?)
        """, (user_id, phone_number, country_iso, service, activation_time, expiry_time))
        
        conn.commit()
        logger.info(f"Active number saved for user {user_id}: {phone_number}")
        return True
    except Exception as e:
        logger.error(f"Error saving active number: {e}")
        return False
    finally:
        conn.close()

def get_active_number(user_id):
    """Get user's active number with expiry check"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT * FROM active_numbers 
            WHERE user_id = ? AND status = 'active' 
            ORDER BY activation_time DESC LIMIT 1
        """, (user_id,))
        number = cur.fetchone()
        
        # Check if number has expired
        if number and number["expiry_time"] < time.time():
            cur.execute("UPDATE active_numbers SET status = 'expired' WHERE id = ?", (number["id"],))
            conn.commit()
            return None
            
        return number
    except Exception as e:
        logger.error(f"Error getting active number: {e}")
        return None
    finally:
        conn.close()

def deactivate_number(user_id):
    """Deactivate user's number"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE active_numbers SET status = 'expired' WHERE user_id = ? AND status = 'active'", (user_id,))
        conn.commit()
        return True
    except Exception as e:
        logger.error(f"Error deactivating number: {e}")
        return False
    finally:
        conn.close()

def get_user_numbers_count(user_id):
    """Get count of numbers used by user - FIXED: Only count active numbers"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) as count FROM active_numbers WHERE user_id = ? AND status = 'active'", (user_id,))
        result = cur.fetchone()
        return result["count"] if result else 0
    except Exception as e:
        logger.error(f"Error getting user numbers count: {e}")
        return 0
    finally:
        conn.close()

# ---------------------------
# FORCED SUBSCRIPTION SYSTEM - NEW
# ---------------------------

def check_subscription(user_id):
    """Check if user is subscribed to forced channel"""
    forced_channel = get_setting("forced_channel", "").strip()
    if not forced_channel:
        return True  # No forced channel set
    
    try:
        # Remove @ if exists
        if forced_channel.startswith('@'):
            forced_channel = forced_channel[1:]
        
        # Check if user is member of the channel
        member = bot.get_chat_member(f"@{forced_channel}", user_id)
        if member.status in ['member', 'administrator', 'creator']:
            return True
        return False
    except Exception as e:
        logger.error(f"Error checking subscription for user {user_id}: {e}")
        return False

def send_subscription_message(user_id):
    """Send subscription requirement message"""
    forced_channel = get_setting("forced_channel", "").strip()
    if not forced_channel:
        return
    
    # Remove @ if exists for display
    display_channel = forced_channel.lstrip('@')
    
    message = f"""📢 <b>اشتراك إجباري</b>

🔐 لتتمكن من استخدام البوت، يجب عليك الانضمام إلى قناتنا أولاً:

📺 {forced_channel}

⚠️ <b>خطوات الاشتراك:</b>
1️⃣ انضم إلى القناة أعلاه
2️⃣ اضغط على زر «تحقق من الاشتراك» أدناه
3️⃣ استمتع باستخدام البوت!

📞 <b>للمساعدة:</b> {get_setting('admin_username', '@ADMIN')}"""
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("📺 الانضمام للقناة", url=f"https://t.me/{display_channel}"))
    markup.add(types.InlineKeyboardButton("✅ تحقق من الاشتراك", callback_data="check_subscription"))
    
    safe_send(user_id, message, reply_markup=markup)

# ---------------------------
# SETTINGS AND UTILITY FUNCTIONS - ENHANCED
# ---------------------------

def set_setting(key, value):
    """Set setting value with timestamp"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT OR REPLACE INTO settings (key, value, updated_at) 
            VALUES (?, ?, datetime('now'))
        """, (key, value))
        conn.commit()
        logger.info(f"Setting updated: {key} = {value}")
        return True
    except Exception as e:
        logger.error(f"Error setting setting: {e}")
        return False
    finally:
        conn.close()

def get_setting(key, default=None):
    """Get setting value"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT value FROM settings WHERE key = ?", (key,))
        r = cur.fetchone()
        return r["value"] if r else default
    except Exception as e:
        logger.error(f"Error getting setting: {e}")
        return default
    finally:
        conn.close()

def get_all_settings():
    """Get all settings"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT key, value FROM settings ORDER BY key")
        return cur.fetchall()
    except Exception as e:
        logger.error(f"Error getting all settings: {e}")
        return []
    finally:
        conn.close()

def is_admin(user_id):
    """Check if user is admin"""
    return user_id == ADMIN_ID

def safe_send(user_id, text, reply_markup=None, **kwargs):
    """Safely send message with error handling and rate limiting"""
    # Rate limiting check
    current_time = time.time()
    if user_id in USER_LAST_ACTIVITY:
        time_diff = current_time - USER_LAST_ACTIVITY[user_id]
        if time_diff < 0.5:  # 500ms rate limit
            time.sleep(0.5 - time_diff)
    
    USER_LAST_ACTIVITY[user_id] = current_time
    
    try:
        result = bot.send_message(user_id, text, reply_markup=reply_markup, **kwargs)
        update_user_activity(user_id)
        return result
    except telebot.apihelper.ApiException as e:
        if "bot was blocked" in str(e).lower():
            logger.warning(f"User {user_id} blocked the bot")
        elif "chat not found" in str(e).lower():
            logger.warning(f"Chat not found for user {user_id}")
        else:
            logger.error(f"Failed to send message to {user_id}: {e}")
        return None
    except Exception as e:
        logger.error(f"Unexpected error sending message to {user_id}: {e}")
        return None

def safe_edit_message(text, chat_id, message_id, reply_markup=None):
    """Safely edit message with error handling"""
    try:
        bot.edit_message_text(text, chat_id=chat_id, message_id=message_id, reply_markup=reply_markup, parse_mode="HTML")
        return True
    except telebot.apihelper.ApiException as e:
        if "message is not modified" in str(e).lower():
            return True  # Not an actual error
        logger.error(f"Failed to edit message {message_id} in chat {chat_id}: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error editing message {message_id} in chat {chat_id}: {e}")
        return False

def get_bot_username():
    """Get bot username safely with caching"""
    try:
        return bot.get_me().username
    except Exception as e:
        logger.error(f"Error getting bot username: {e}")
        return "FreeNumbersBot"

# ---------------------------
# USER MANAGEMENT FUNCTIONS - ENHANCED
# ---------------------------

def ban_user(user_id):
    """Ban user by ID with logging"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE users SET banned = 1 WHERE id = ?", (user_id,))
        conn.commit()
        logger.info(f"User banned: {user_id}")
        
        # Log admin action
        log_admin_action(ADMIN_ID, "ban_user", user_id, f"User {user_id} was banned")
        
        return True
    except Exception as e:
        logger.error(f"Error banning user {user_id}: {e}")
        return False
    finally:
        conn.close()

def unban_user(user_id):
    """Unban user by ID with logging"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE users SET banned = 0 WHERE id = ?", (user_id,))
        conn.commit()
        logger.info(f"User unbanned: {user_id}")
        
        # Log admin action
        log_admin_action(ADMIN_ID, "unban_user", user_id, f"User {user_id} was unbanned")
        
        return True
    except Exception as e:
        logger.error(f"Error unbanning user {user_id}: {e}")
        return False
    finally:
        conn.close()

def is_user_banned(user_id):
    """Check if user is banned"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT banned FROM users WHERE id = ?", (user_id,))
        r = cur.fetchone()
        return bool(r and r["banned"])
    except Exception as e:
        logger.error(f"Error checking user ban status: {e}")
        return False
    finally:
        conn.close()

def get_user_count():
    """Get total user count"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) as count FROM users")
        count = cur.fetchone()["count"]
        return count
    except Exception as e:
        logger.error(f"Error getting user count: {e}")
        return 0
    finally:
        conn.close()

def get_banned_users_count():
    """Get banned users count"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) as count FROM users WHERE banned = 1")
        count = cur.fetchone()["count"]
        return count
    except Exception as e:
        logger.error(f"Error getting banned users count: {e}")
        return 0
    finally:
        conn.close()

def get_user_info(user_id):
    """Get detailed user information"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT u.*, 
                   (SELECT COUNT(*) FROM active_numbers WHERE user_id = u.id) as numbers_used,
                   (SELECT COUNT(*) FROM proofs WHERE user_id = u.id) as proofs_count,
                   (SELECT COUNT(*) FROM users WHERE invited_by = u.id) as invited_count
            FROM users u 
            WHERE u.id = ?
        """, (user_id,))
        return cur.fetchone()
    except Exception as e:
        logger.error(f"Error getting user info: {e}")
        return None
    finally:
        conn.close()

# ---------------------------
# POINTS SYSTEM FUNCTIONS - COMPLETELY FIXED
# ---------------------------

def add_points(user_id, points, reason="", details="", admin_id=0):
    """Add points to user with comprehensive tracking - FIXED"""
    if get_setting("points_enabled", "1") != "1":
        return False
        
    conn = db_connect()
    cur = conn.cursor()
    try:
        # Get current points or create user if not exists
        cur.execute("SELECT points FROM users WHERE id = ?", (user_id,))
        current = cur.fetchone()
        
        if not current:
            # User doesn't exist, create them first
            from telebot import types
            user_obj = types.User(user_id, False, "", "")
            add_user_if_not_exists(user_obj)
            current_points = 0
        else:
            current_points = current["points"]
        
        new_balance = current_points + points
        
        # Update user points
        cur.execute("UPDATE users SET points = ?, total_points_earned = total_points_earned + ? WHERE id = ?", 
                   (new_balance, max(points, 0), user_id))
        
        # Add to points history with balance tracking
        cur.execute("""
            INSERT INTO points_history (user_id, points, balance_after, reason, details, admin_id) 
            VALUES (?, ?, ?, ?, ?, ?)
        """, (user_id, points, new_balance, reason, details, admin_id))
        
        conn.commit()
        logger.info(f"Added {points} points to user {user_id} for {reason}. New balance: {new_balance}")
        
        # Update system stats
        update_system_stats()
        
        return True
    except Exception as e:
        logger.error(f"Error adding points: {e}")
        return False
    finally:
        conn.close()

def deduct_points(user_id, points, reason="", details="", admin_id=0):
    """Deduct points from user with validation - FIXED"""
    if get_setting("points_enabled", "1") != "1":
        return False
        
    conn = db_connect()
    cur = conn.cursor()
    try:
        # Get current points
        cur.execute("SELECT points FROM users WHERE id = ?", (user_id,))
        current = cur.fetchone()
        
        if not current:
            return False  # User doesn't exist
            
        current_points = current["points"]
        
        if current_points < points:
            return False  # Insufficient points
        
        new_balance = current_points - points
        
        # Update user points
        cur.execute("UPDATE users SET points = ? WHERE id = ?", (new_balance, user_id))
        
        # Add to points history with negative points
        cur.execute("""
            INSERT INTO points_history (user_id, points, balance_after, reason, details, admin_id) 
            VALUES (?, ?, ?, ?, ?, ?)
        """, (user_id, -points, new_balance, reason, details, admin_id))
        
        conn.commit()
        logger.info(f"Deducted {points} points from user {user_id} for {reason}. New balance: {new_balance}")
        
        return True
    except Exception as e:
        logger.error(f"Error deducting points: {e}")
        return False
    finally:
        conn.close()

def get_user_points(user_id):
    """Get user points"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT points FROM users WHERE id = ?", (user_id,))
        r = cur.fetchone()
        return r["points"] if r else 0
    except Exception as e:
        logger.error(f"Error getting user points: {e}")
        return 0
    finally:
        conn.close()

def set_invited_by(user_id, inviter_id):
    """Set inviter for user and update invite counts"""
    if get_setting("invite_system_enabled", "1") != "1":
        return False
        
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE users SET invited_by = ? WHERE id = ?", (inviter_id, user_id))
        cur.execute("UPDATE users SET total_invites = total_invites + 1 WHERE id = ?", (inviter_id,))
        conn.commit()
        logger.info(f"Set inviter {inviter_id} for user {user_id}")
        return True
    except Exception as e:
        logger.error(f"Error setting inviter: {e}")
        return False
    finally:
        conn.close()

def mark_invite_points_awarded(user_id):
    """Mark invite points as awarded"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE users SET invite_points_awarded = 1 WHERE id = ?", (user_id,))
        conn.commit()
        logger.info(f"Invite points marked as awarded for user {user_id}")
        return True
    except Exception as e:
        logger.error(f"Error marking invite points awarded: {e}")
        return False
    finally:
        conn.close()

def get_invited_users(user_id):
    """Get list of users invited by this user"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT id, username, first_name, joined_at, invite_points_awarded, points 
            FROM users WHERE invited_by = ? 
            ORDER BY joined_at DESC
        """, (user_id,))
        rows = cur.fetchall()
        return rows
    except Exception as e:
        logger.error(f"Error getting invited users: {e}")
        return []
    finally:
        conn.close()

def can_claim_daily_bonus(user_id):
    """Check if user can claim daily bonus"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT daily_bonus_claimed FROM users WHERE id = ?", (user_id,))
        r = cur.fetchone()
        if not r or not r["daily_bonus_claimed"]:
            return True
        last_claimed = r["daily_bonus_claimed"]
        try:
            last_date = datetime.strptime(last_claimed, '%Y-%m-%d').date()
            return last_date < date.today()
        except ValueError:
            return True
    except Exception as e:
        logger.error(f"Error checking daily bonus: {e}")
        return False
    finally:
        conn.close()

def claim_daily_bonus(user_id):
    """Claim daily bonus for user"""
    if get_setting("points_enabled", "1") != "1":
        return False
        
    conn = db_connect()
    cur = conn.cursor()
    try:
        daily_points = int(get_setting("daily_bonus_points", "10"))
        today = date.today().strftime('%Y-%m-%d')
        
        # Get current points for balance calculation
        cur.execute("SELECT points FROM users WHERE id = ?", (user_id,))
        current = cur.fetchone()
        current_points = current["points"] if current else 0
        new_balance = current_points + daily_points
        
        # Update user points and claim date
        cur.execute("UPDATE users SET points = ?, daily_bonus_claimed = ? WHERE id = ?", 
                   (new_balance, today, user_id))
        
        # Add to points history
        cur.execute("""
            INSERT INTO points_history (user_id, points, balance_after, reason, details) 
            VALUES (?, ?, ?, 'daily_bonus', 'هدية يومية')
        """, (user_id, daily_points, new_balance))
        
        conn.commit()
        logger.info(f"Daily bonus claimed by user {user_id}: +{daily_points} points")
        return True
    except Exception as e:
        logger.error(f"Error claiming daily bonus: {e}")
        return False
    finally:
        conn.close()

def get_points_history(user_id, limit=10):
    """Get user points history"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT * FROM points_history 
            WHERE user_id = ? 
            ORDER BY created_at DESC 
            LIMIT ?
        """, (user_id, limit))
        return cur.fetchall()
    except Exception as e:
        logger.error(f"Error getting points history: {e}")
        return []
    finally:
        conn.close()

def get_top_users(limit=10):
    """Get top users by points"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT id, username, first_name, points, total_points_earned 
            FROM users 
            WHERE points > 0 AND banned = 0 
            ORDER BY points DESC 
            LIMIT ?
        """, (limit,))
        return cur.fetchall()
    except Exception as e:
        logger.error(f"Error getting top users: {e}")
        return []
    finally:
        conn.close()

def award_invite_points(user_id):
    """Award invite points if user has inviter and points not awarded yet"""
    if get_setting("invite_system_enabled", "1") != "1":
        return False
        
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT invited_by, invite_points_awarded FROM users WHERE id = ?", (user_id,))
        user_data = cur.fetchone()
        
        if user_data and user_data["invited_by"] and user_data["invited_by"] != 0 and not user_data["invite_points_awarded"]:
            inviter_id = user_data["invited_by"]
            invite_points = int(get_setting("invite_points", "5"))
            
            # Add points to inviter
            if add_points(inviter_id, invite_points, "invite_reward", f"دعوة المستخدم {user_id}"):
                # Mark points as awarded
                mark_invite_points_awarded(user_id)
                
                # Notify inviter
                safe_send(inviter_id, f"🎉 <b>لقد قام المستخدم الذي دعوته باستخدام البوت!</b>\n\n📥 حصلت على <b>{invite_points} نقاط</b> مكافأة!")
                
                logger.info(f"Awarded {invite_points} points to inviter {inviter_id} for user {user_id}")
                return True
        return False
    except Exception as e:
        logger.error(f"Error awarding invite points: {e}")
        return False
    finally:
        conn.close()

def get_total_points_distributed():
    """Get total points distributed"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT SUM(points) as total FROM users")
        total = cur.fetchone()["total"]
        return total or 0
    except Exception as e:
        logger.error(f"Error getting total points: {e}")
        return 0
    finally:
        conn.close()

def get_points_distribution_stats():
    """Get points distribution statistics"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        stats = {}
        
        # Total points distributed
        cur.execute("SELECT SUM(points) as total FROM users")
        stats['total_points'] = cur.fetchone()["total"] or 0
        
        # Points from daily bonuses
        cur.execute("SELECT SUM(points) as total FROM points_history WHERE reason = 'daily_bonus'")
        stats['daily_bonus_points'] = cur.fetchone()["total"] or 0
        
        # Points from invites
        cur.execute("SELECT SUM(points) as total FROM points_history WHERE reason = 'invite_reward'")
        stats['invite_points'] = cur.fetchone()["total"] or 0
        
        # Points from admin actions
        cur.execute("SELECT SUM(points) as total FROM points_history WHERE reason IN ('admin_bonus', 'admin_deduction')")
        stats['admin_points'] = cur.fetchone()["total"] or 0
        
        # Users with points
        cur.execute("SELECT COUNT(*) as count FROM users WHERE points > 0")
        stats['users_with_points'] = cur.fetchone()["count"] or 0
        
        return stats
    except Exception as e:
        logger.error(f"Error getting points distribution stats: {e}")
        return {}
    finally:
        conn.close()

# ---------------------------
# PROOF MANAGEMENT - ENHANCED
# ---------------------------

def save_proof(user_id, number, service, code, country, message):
    """Save proof to database"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO proofs (user_id, number, service, code, country, message) 
            VALUES (?, ?, ?, ?, ?, ?)
        """, (user_id, number, service, code, country, message))
        conn.commit()
        
        # Update system stats
        update_system_stats()
        
        return True
    except Exception as e:
        logger.error(f"Error saving proof: {e}")
        return False
    finally:
        conn.close()

def get_proofs_count():
    """Get total proofs count"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) as count FROM proofs")
        count = cur.fetchone()["count"]
        return count
    except Exception as e:
        logger.error(f"Error getting proofs count: {e}")
        return 0
    finally:
        conn.close()

def get_recent_proofs(limit=5):
    """Get recent proofs"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT p.*, u.username, u.first_name 
            FROM proofs p 
            LEFT JOIN users u ON p.user_id = u.id 
            ORDER BY p.posted_at DESC 
            LIMIT ?
        """, (limit,))
        return cur.fetchall()
    except Exception as e:
        logger.error(f"Error getting recent proofs: {e}")
        return []
    finally:
        conn.close()

def format_proof_message(user, number, service, code, country, message):
    """Format proof message for channel"""
    user_display = f"@{user.username}" if user.username else user.first_name
    current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    return f"""✅ <b>إثبات تفعيل جديد</b>

🏴 <b>الدولة:</b> {country}
👤 <b>المستخدم:</b> {user_display}
🆔 <b>الايدي:</b> <code>{user.id}</code>
📞 <b>الرقم:</b> <code>+{number}</code>
🖥️ <b>الخدمة:</b> {service}
🔢 <b>الكود:</b> <code>{code}</code>
📝 <b>الرسالة:</b> {message}
⏰ <b>الوقت:</b> {current_time}

👨‍💻 <b>المطور:</b> @GR_3D
📞 <b>المشرف:</b> {get_setting('admin_username', '@ADMIN')}"""

# ---------------------------
# SYSTEM STATISTICS FUNCTIONS
# ---------------------------

def update_system_stats():
    """Update system statistics for current date"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        today = date.today().strftime('%Y-%m-%d')
        
        # Check if stats exist for today
        cur.execute("SELECT id FROM system_stats WHERE stat_date = ?", (today,))
        existing = cur.fetchone()
        
        total_users = get_user_count()
        active_users = get_active_users_count(1)
        total_points = get_total_points_distributed()
        proofs_count = get_proofs_count()
        
        # Calculate new users today
        cur.execute("SELECT COUNT(*) as count FROM users WHERE DATE(joined_at) = DATE('now')")
        new_users = cur.fetchone()["count"] or 0
        
        if existing:
            # Update existing stats
            cur.execute("""
                UPDATE system_stats 
                SET total_users = ?, new_users = ?, active_users = ?, total_points = ?, proofs_submitted = ?
                WHERE stat_date = ?
            """, (total_users, new_users, active_users, total_points, proofs_count, today))
        else:
            # Insert new stats
            cur.execute("""
                INSERT INTO system_stats 
                (stat_date, total_users, new_users, active_users, total_points, proofs_submitted) 
                VALUES (?, ?, ?, ?, ?, ?)
            """, (today, total_users, new_users, active_users, total_points, proofs_count))
        
        conn.commit()
    except Exception as e:
        logger.error(f"Error updating system stats: {e}")
    finally:
        conn.close()

def get_system_stats(days=7):
    """Get system statistics for last N days"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT * FROM system_stats 
            WHERE stat_date >= date('now', ?) 
            ORDER BY stat_date DESC
        """, (f"-{days} days",))
        return cur.fetchall()
    except Exception as e:
        logger.error(f"Error getting system stats: {e}")
        return []
    finally:
        conn.close()

# ---------------------------
# TEXT MESSAGES - ENHANCED
# ---------------------------

WELCOME_TEXT = """🎉 <b>مرحباً بك في بوت أرقام مجانية!</b> 🎉

🤖 <i>البوت المتكامل للحصول على أرقام التفعيل المجانية</i>

📲 <b>المميزات:</b>
• 🗺️ تصفح الأرقام حسب الدولة
• 🔄 تغيير الأرقام بسهولة
• 📩 طلب رموز التفعيل
• ✅ مشاركة إثباتات النجاح
• 🎁 نظام النقاط والمكافآت
• 📢 دعوة الأصدقاء

🚀 <b>ابدأ الآن بالضغط على:</b> <code>احصل على رقم</code>

👨‍💻 <b>المطور:</b> @GR_3D
📞 <b>المشرف:</b> {admin_username}

⚡ استمتع بتجربة سلسة وممتعة!"""

HELP_TEXT = """📚 <b>دليل استخدام بوت أرقام مجانية</b>

🔹 <b>كيفية العمل:</b>
1️⃣ اضغط على «احصل على رقم» لاختيار الخدمة 🌍
2️⃣ اختر الخدمة المطلوبة من القائمة 📱
3️⃣ اختر الدولة المطلوبة 🏴
4️⃣ اضغط على «تغيير الرقم» للحصول على رقم جديد 🔄
5️⃣ استخدم «طلب الكود» للانتظار حتى وصول الكود 📩

🔹 <b>نظام النقاط:</b>
• 🎁 هدية يومية: {daily_bonus_points} نقاط
• 📨 دعوة صديق: {invite_points} نقاط لكل صديق

🔹 <b>ملاحظات مهمة:</b>
• ⏱️ الأرقام متجددة تلقائياً
• 🔒 خصوصيتك محفوظة
• 📞 دعم فني متاح عبر المشرف: {admin_username}

👨‍💻 <b>المطور:</b> @GR_3D"""

ADMIN_HELP_TEXT = """🎛️ <b>دليل استخدام لوحة التحكم</b>

🔹 <b>الميزات المتاحة:</b>
• 📊 عرض الإحصائيات
• 📢 الإذاعة للمستخدمين
• 👤 حظر المستخدمين
• 🔓 إلغاء حظر المستخدمين
• 🎁 إدارة نظام النقاط
• ⚙️ إعدادات البوت
• 🏆 قائمة المتصدرين
• 📢 إدارة القنوات
• 🔐 الاشتراك الإجباري

🔹 <b>نصائح سريعة:</b>
• استخدم الأزرار للتنقل بين الميزات
• اتبع التعليمات خطوة بخطوة

👨‍💻 <b>المطور:</b> @GR_3D"""

POINTS_MANAGEMENT_TEXT = """🎁 <b>إدارة نظام النقاط</b>

💰 <b>الإحصائيات:</b>
• 🪙 إجمالي النقاط الموزعة: {total_points}
• 👥 عدد المستخدمين النشطين: {active_users}
• 📊 المستخدمين لديهم نقاط: {users_with_points}

⚙️ <b>الإعدادات الحالية:</b>
• 🎁 الهدية اليومية: {daily_bonus_points} نقاط
• 👥 دعوة صديق: {invite_points} نقاط

🔧 <b>اختر الإجراء المطلوب:</b>"""

# ---------------------------
# KEYBOARDS - ENHANCED
# ---------------------------

def main_menu_keyboard(user_id):
    """Create main menu keyboard"""
    markup = types.InlineKeyboardMarkup(row_width=2)
    
    proof_channel = get_setting("proof_channel", PROOF_CHANNEL_DEFAULT)
    # Ensure channel starts with @
    if proof_channel and not proof_channel.startswith('@'):
        proof_channel = '@' + proof_channel
    
    buttons = [
        ("📲 احصل على رقم", "get_number"),
        ("📢 قناة الإثباتات", f"https://t.me/{proof_channel.lstrip('@')}"),
        ("🪙 نقاطي", "my_points"),
        ("❓ المساعدة", "help_info")
    ]
    
    # Add buttons in rows of 2
    for i in range(0, len(buttons) - 1, 2):
        if buttons[i][1].startswith('http'):
            markup.row(
                types.InlineKeyboardButton(buttons[i][0], url=buttons[i][1]),
                types.InlineKeyboardButton(buttons[i+1][0], callback_data=buttons[i+1][1])
            )
        else:
            markup.row(
                types.InlineKeyboardButton(buttons[i][0], callback_data=buttons[i][1]),
                types.InlineKeyboardButton(buttons[i+1][0], callback_data=buttons[i+1][1])
            )
    
    # Add admin button if user is admin
    if is_admin(user_id):
        markup.row(types.InlineKeyboardButton("🎛️ لوحة التحكم", callback_data="admin_panel"))
    
    return markup

def services_keyboard():
    """Create services selection keyboard"""
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("📱 واتساب", callback_data="service_whatsapp"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="back_main"))
    return markup

def countries_keyboard(service):
    """Create countries selection keyboard from API"""
    countries = api_get_countries(service)
    markup = types.InlineKeyboardMarkup()
    
    if not countries:
        markup.add(types.InlineKeyboardButton("⚠️ لا توجد دول متاحة", callback_data="get_number"))
        return markup
    
    # Add countries in rows of 2
    row = []
    for country in countries[:12]:  # Limit to first 12 countries
        name = country.get('country_with_flag', 'Unknown')
        count = country.get('count', 0)
        iso = country.get('iso', '')
        
        button_text = f"{name} ({count})"
        if len(row) < 2:
            row.append(types.InlineKeyboardButton(button_text, callback_data=f"country_{service}_{iso}"))
        else:
            markup.row(*row)
            row = [types.InlineKeyboardButton(button_text, callback_data=f"country_{service}_{iso}")]
    
    if row:
        markup.row(*row)
    
    # Add back button
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="get_number"))
    
    return markup

def number_actions_keyboard(number_data):
    """Create keyboard for number actions"""
    markup = types.InlineKeyboardMarkup()
    phone_number = number_data.get('number', '')
    country_code = number_data.get('country_iso', '')
    service = number_data.get('service', '')
    
    markup.row(
        types.InlineKeyboardButton("🔄 تغيير الرقم", callback_data=f"change_{service}_{country_code}"),
        types.InlineKeyboardButton("📩 طلب الكود", callback_data=f"check_code_{phone_number}")
    )
    markup.add(types.InlineKeyboardButton("🔙 رجوع للخدمات", callback_data="get_number"))
    
    return markup

def points_keyboard(user_id):
    """Create points menu keyboard"""
    markup = types.InlineKeyboardMarkup()
    
    if can_claim_daily_bonus(user_id):
        markup.add(types.InlineKeyboardButton("🎁 هدية يومية", callback_data="daily_bonus"))
    
    markup.add(types.InlineKeyboardButton("👥 دعوة أصدقاء", callback_data="invite_friends"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="back_main"))
    
    return markup

# ---------------------------
# ADMIN KEYBOARDS - FIXED
# ---------------------------

def admin_main_keyboard():
    """Create admin main keyboard"""
    markup = types.InlineKeyboardMarkup(row_width=2)
    
    buttons = [
        ["📊 الإحصائيات", "adm_stats"],
        ["📢 إذاعة", "adm_broadcast"],
        ["👤 حظر مستخدم", "adm_ban_user"],
        ["🔓 إلغاء حظر", "adm_unban_user"],
        ["🎁 إدارة النقاط", "adm_manage_points"],
        ["🏆 قائمة المتصدرين", "adm_top_users"],
        ["👥 إدارة المستخدمين", "adm_manage_users"],
        ["⚙️ تعيين يوزر المشرف", "adm_set_admin_username"],
        ["📢 تعيين قناة الإثباتات", "adm_set_proof_channel"],
        ["📹 رابط شرح البوت", "adm_set_help_video"],
        ["⚙️ الإعدادات العامة", "adm_general_settings"],
        ["📋 سجل الإجراءات", "adm_action_logs"],
        ["🔐 الاشتراك الإجباري", "adm_forced_subscription"],
        ["🆘 مساعدة المشرف", "adm_help"],
        ["🔙 رجوع للرئيسية", "back_main"]
    ]
    
    # Arrange buttons in rows of 2
    for i in range(0, len(buttons) - 1, 2):
        markup.row(
            types.InlineKeyboardButton(buttons[i][0], callback_data=buttons[i][1]),
            types.InlineKeyboardButton(buttons[i+1][0], callback_data=buttons[i+1][1])
        )
    
    # Add the last button if odd number
    if len(buttons) % 2 != 0:
        markup.row(types.InlineKeyboardButton(buttons[-1][0], callback_data=buttons[-1][1]))
    
    return markup

def admin_back_keyboard():
    """Create admin back keyboard"""
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🔙 رجوع للوحة التحكم", callback_data="admin_panel"))
    return markup

def points_management_keyboard():
    """Create points management keyboard - FIXED"""
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🎁 تعديل الهدية اليومية", callback_data="adm_set_daily_points"))
    markup.add(types.InlineKeyboardButton("👥 تعديل نقاط الدعوة", callback_data="adm_set_invite_points"))
    markup.add(types.InlineKeyboardButton("➕ إضافة نقاط لمستخدم", callback_data="adm_add_points_user"))
    markup.add(types.InlineKeyboardButton("➖ خصم نقاط من مستخدم", callback_data="adm_remove_points_user"))
    markup.add(types.InlineKeyboardButton("📊 إحصائيات النقاط", callback_data="adm_points_stats"))
    markup.add(types.InlineKeyboardButton("📋 سجل نقاط مستخدم", callback_data="adm_user_points_history"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="admin_panel"))
    return markup

def users_management_keyboard():
    """Create users management keyboard"""
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("📊 معلومات مستخدم", callback_data="adm_user_info"))
    markup.add(types.InlineKeyboardButton("🔍 بحث عن مستخدم", callback_data="adm_search_user"))
    markup.add(types.InlineKeyboardButton("📋 قائمة المحظورين", callback_data="adm_banned_users"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="admin_panel"))
    return markup

def general_settings_keyboard():
    """Create general settings keyboard"""
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🔧 تفعيل/تعطيل النقاط", callback_data="adm_toggle_points"))
    markup.add(types.InlineKeyboardButton("👥 تفعيل/تعطيل الدعوة", callback_data="adm_toggle_invites"))
    markup.add(types.InlineKeyboardButton("🔔 إشعارات المستخدمين الجدد", callback_data="adm_toggle_notifications"))
    markup.add(types.InlineKeyboardButton("👋 ترحيب المستخدمين الجدد", callback_data="adm_toggle_welcome"))
    markup.add(types.InlineKeyboardButton("📊 جميع الإعدادات", callback_data="adm_all_settings"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="admin_panel"))
    return markup

def forced_subscription_keyboard():
    """Create forced subscription keyboard"""
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("📢 تعيين قناة الاشتراك", callback_data="adm_set_forced_channel"))
    markup.add(types.InlineKeyboardButton("🔧 تفعيل/تعطيل الاشتراك", callback_data="adm_toggle_forced_subscription"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="admin_panel"))
    return markup

# ---------------------------
# USER HANDLERS - ENHANCED
# ---------------------------

@bot.message_handler(commands=['start', 'بدء'])
def handle_start(m):
    """Handle /start command"""
    user = m.from_user
    
    # Check forced subscription first
    forced_channel = get_setting("forced_channel", "").strip()
    if forced_channel and not check_subscription(user.id):
        send_subscription_message(user.id)
        return
    
    # Check if user is banned
    if is_user_banned(user.id):
        admin_username = get_setting('admin_username', '@ADMIN')
        safe_send(user.id, f"❌ <b>تم حظرك من استخدام البوت!</b>\n\nللمزيد من المعلومات، تواصل مع الإدارة:\n{admin_username}")
        return
    
    add_user_if_not_exists(user)
    
    # Check for invite parameter
    if len(m.text.split()) > 1:
        inviter_id = m.text.split()[1]
        try:
            inviter_id = int(inviter_id)
            if inviter_id != user.id:
                set_invited_by(user.id, inviter_id)
                # Award invite points
                award_invite_points(user.id)
        except ValueError:
            pass
    
    admin_username = get_setting('admin_username', '@ADMIN')
    welcome_message = get_setting("welcome_message", WELCOME_TEXT).format(admin_username=admin_username)
    safe_send(user.id, welcome_message, reply_markup=main_menu_keyboard(user.id))

@bot.message_handler(commands=['help', 'مساعدة'])
def handle_help(m):
    """Handle /help command"""
    user_id = m.from_user.id
    
    daily_bonus_points = get_setting("daily_bonus_points", "10")
    invite_points = get_setting("invite_points", "5")
    help_video_url = get_setting("help_video_url", HELP_VIDEO_URL)
    admin_username = get_setting('admin_username', '@ADMIN')
    
    help_text = HELP_TEXT.format(
        daily_bonus_points=daily_bonus_points,
        invite_points=invite_points,
        admin_username=admin_username
    )
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("📹 شرح استخدام البوت", url=help_video_url))
    
    safe_send(user_id, help_text, reply_markup=markup)

@bot.callback_query_handler(func=lambda c: c.data == "back_main")
def cb_back_main(cq):
    """Handle back to main callback"""
    user = cq.from_user
    
    # Check if user is banned
    if is_user_banned(user.id):
        admin_username = get_setting('admin_username', '@ADMIN')
        bot.answer_callback_query(cq.id, f"❌ تم حظرك من استخدام البوت! تواصل مع {admin_username}", show_alert=True)
        return
    
    admin_username = get_setting('admin_username', '@ADMIN')
    welcome_message = get_setting("welcome_message", WELCOME_TEXT).format(admin_username=admin_username)
    if not safe_edit_message(welcome_message, cq.message.chat.id, cq.message.message_id, main_menu_keyboard(user.id)):
        safe_send(user.id, welcome_message, reply_markup=main_menu_keyboard(user.id))
    
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data == "get_number")
def cb_get_number(cq):
    """Handle get number callback"""
    uid = cq.from_user.id
    
    # Check if user is banned
    if is_user_banned(uid):
        admin_username = get_setting('admin_username', '@ADMIN')
        bot.answer_callback_query(cq.id, f"❌ تم حظرك من استخدام البوت! تواصل مع {admin_username}", show_alert=True)
        return
    
    # Check forced subscription
    forced_channel = get_setting("forced_channel", "").strip()
    if forced_channel and not check_subscription(uid):
        send_subscription_message(uid)
        bot.answer_callback_query(cq.id)
        return
    
    # Check if user has reached maximum numbers limit - FIXED: Only count active numbers
    max_numbers = int(get_setting("max_numbers_per_user", "5"))
    numbers_used = get_user_numbers_count(uid)
    
    if numbers_used >= max_numbers:
        # Check if user has any expired numbers that can be cleaned
        conn = db_connect()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) as count FROM active_numbers WHERE user_id = ? AND status = 'active'", (uid,))
        active_count = cur.fetchone()["count"] or 0
        conn.close()
        
        if active_count >= max_numbers:
            bot.answer_callback_query(cq.id, f"❌ لقد وصلت للحد الأقصى للأرقام النشطة ({max_numbers})! انتظر حتى تنتهي صلاحية الأرقام الحالية.", show_alert=True)
            return
    
    safe_edit_message("📱 <b>اختر الخدمة المطلوبة:</b>", cq.message.chat.id, cq.message.message_id, services_keyboard())
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data == "service_whatsapp")
def cb_service_whatsapp(cq):
    """Handle WhatsApp service selection"""
    uid = cq.from_user.id
    
    # Check forced subscription
    forced_channel = get_setting("forced_channel", "").strip()
    if forced_channel and not check_subscription(uid):
        send_subscription_message(uid)
        bot.answer_callback_query(cq.id)
        return
    
    safe_edit_message("🌍 <b>اختر الدولة:</b>", cq.message.chat.id, cq.message.message_id, countries_keyboard("watsapp"))
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data.startswith("country_"))
def cb_country_selected(cq):
    """Handle country selection callback"""
    uid = cq.from_user.id
    
    # Check if user is banned
    if is_user_banned(uid):
        admin_username = get_setting('admin_username', '@ADMIN')
        bot.answer_callback_query(cq.id, f"❌ تم حظرك من استخدام البوت! تواصل مع {admin_username}", show_alert=True)
        return
    
    # Check forced subscription
    forced_channel = get_setting("forced_channel", "").strip()
    if forced_channel and not check_subscription(uid):
        send_subscription_message(uid)
        bot.answer_callback_query(cq.id)
        return
    
    parts = cq.data.split("_")
    service = parts[1]
    country_code = parts[2]
    
    # Get number from API
    number_data = api_get_number(service, country_code)
    
    if not number_data:
        safe_edit_message("❌ <b>خطأ في الحصول على الرقم! يرجى المحاولة لاحقاً.</b>", cq.message.chat.id, cq.message.message_id, services_keyboard())
        bot.answer_callback_query(cq.id)
        return
    
    phone_number = number_data.get('number', '')
    country_name = number_data.get('country', 'Unknown')
    country_flag = number_data.get('flag', '🏴')
    
    # Save active number
    save_active_number(uid, phone_number, country_code, service)
    
    text = f"""✅ <b>تم استلام الرقم بنجاح!</b>

🏴 <b>الدولة:</b> {country_flag} {country_name}
📞 <b>الرقم:</b> <code>+{phone_number}</code>
🖥️ <b>الخدمة:</b> واتساب
⏰ <b>ينتهي في:</b> {get_setting('number_expiry_minutes', '30')} دقيقة

💡 <b>انتظر حتى وصول الكود تلقائياً</b>"""
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, number_actions_keyboard({
        'number': phone_number,
        'country_iso': country_code,
        'service': service
    }))
    
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data.startswith("change_"))
def cb_change_number(cq):
    """Handle change number callback"""
    uid = cq.from_user.id
    
    # Check forced subscription
    forced_channel = get_setting("forced_channel", "").strip()
    if forced_channel and not check_subscription(uid):
        send_subscription_message(uid)
        bot.answer_callback_query(cq.id)
        return
    
    parts = cq.data.split("_")
    service = parts[1]
    country_code = parts[2]
    
    # Get new number from API
    number_data = api_get_number(service, country_code)
    
    if not number_data:
        safe_edit_message("❌ <b>خطأ في الحصول على الرقم! يرجى المحاولة لاحقاً.</b>", cq.message.chat.id, cq.message.message_id, services_keyboard())
        bot.answer_callback_query(cq.id)
        return
    
    phone_number = number_data.get('number', '')
    country_name = number_data.get('country', 'Unknown')
    country_flag = number_data.get('flag', '🏴')
    
    # Update active number
    deactivate_number(uid)
    save_active_number(uid, phone_number, country_code, service)
    
    text = f"""✅ <b>تم تغيير الرقم بنجاح!</b>

🏴 <b>الدولة:</b> {country_flag} {country_name}
📞 <b>الرقم:</b> <code>+{phone_number}</code>
🖥️ <b>الخدمة:</b> واتساب
⏰ <b>ينتهي في:</b> {get_setting('number_expiry_minutes', '30')} دقيقة

💡 <b>انتظر حتى وصول الكود تلقائياً</b>"""
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, number_actions_keyboard({
        'number': phone_number,
        'country_iso': country_code,
        'service': service
    }))
    
    bot.answer_callback_query(cq.id, "🔄 تم تغيير الرقم بنجاح!")

@bot.callback_query_handler(func=lambda c: c.data.startswith("check_code_"))
def cb_check_code(cq):
    """Handle check code callback"""
    uid = cq.from_user.id
    
    # Check forced subscription
    forced_channel = get_setting("forced_channel", "").strip()
    if forced_channel and not check_subscription(uid):
        send_subscription_message(uid)
        bot.answer_callback_query(cq.id)
        return
    
    phone_number = cq.data.split("_")[2]
    
    bot.answer_callback_query(cq.id, "🔍 جاري التحقق من الكود...")
    safe_edit_message("🔍 <b>جاري التحقق من الكود...</b>", cq.message.chat.id, cq.message.message_id)
    
    # Check code from API
    code_data = api_check_number(phone_number)
    
    if not code_data or code_data.get('status') != 'success':
        safe_edit_message("❌ <b>لم يتم استلام الكود بعد! يرجى المحاولة لاحقاً.</b>", cq.message.chat.id, cq.message.message_id)
        
        # Get active number to show actions again
        active_number = get_active_number(uid)
        if active_number:
            text = f"""📞 <b>الرقم لا يزال نشطاً</b>

🏴 <b>الدولة:</b> 🏴 Unknown
📞 <b>الرقم:</b> <code>+{active_number['phone_number']}</code>
🖥️ <b>الخدمة:</b> واتساب
⏰ <b>ينتهي في:</b> {get_setting('number_expiry_minutes', '30')} دقيقة

💡 <b>انتظر حتى وصول الكود تلقائياً</b>"""
            
            safe_send(uid, text, reply_markup=number_actions_keyboard({
                'number': active_number['phone_number'],
                'country_iso': active_number['country_iso'],
                'service': active_number['service']
            }))
        return
    
    # Code received successfully
    code = code_data.get('code', '')
    message = code_data.get('masg', '')
    country = code_data.get('country', 'Unknown')
    service = code_data.get('service', 'WhatsApp')
    current_time = datetime.now().strftime('%H:%M:%S')
    
    # Save proof
    save_proof(uid, phone_number, service, code, country, message)
    
    # Send proof to proof channel
    proof_channel = get_setting("proof_channel", PROOF_CHANNEL_DEFAULT)
    proof_message = format_proof_message(cq.from_user, phone_number, service, code, country, message)
    
    try:
        markup = types.InlineKeyboardMarkup()
        bot_username = get_bot_username()
        markup.add(types.InlineKeyboardButton("🚀 ابدأ باستخدام البوت", url=f"https://t.me/{bot_username}"))
        
        bot.send_message(proof_channel, proof_message, reply_markup=markup)
    except Exception as e:
        logger.error(f"Error sending proof to channel: {e}")
    
    # Notify user
    code_text = f"""✅ <b>تم استلام الكود بنجاح!</b>

📞 <b>الرقم:</b> <code>+{phone_number}</code>
🔢 <b>الكود:</b> <code>{code}</code>
📝 <b>الرسالة:</b> {message}
⏰ <b>الوقت:</b> {current_time}

🎉 <b>تم إرسال الإثبات تلقائياً إلى قناة الإثباتات</b>"""
    
    safe_edit_message(code_text, cq.message.chat.id, cq.message.message_id)
    
    # Deactivate the number
    deactivate_number(uid)

# ---------------------------
# FORCED SUBSCRIPTION HANDLERS - NEW
# ---------------------------

@bot.callback_query_handler(func=lambda c: c.data == "check_subscription")
def cb_check_subscription(cq):
    """Handle check subscription callback"""
    user_id = cq.from_user.id
    
    if check_subscription(user_id):
        bot.answer_callback_query(cq.id, "✅ تم التحقق من اشتراكك! يمكنك الآن استخدام البوت.", show_alert=True)
        
        # Send main menu
        admin_username = get_setting('admin_username', '@ADMIN')
        welcome_message = get_setting("welcome_message", WELCOME_TEXT).format(admin_username=admin_username)
        safe_send(user_id, welcome_message, reply_markup=main_menu_keyboard(user_id))
    else:
        bot.answer_callback_query(cq.id, "❌ لم يتم العثور على اشتراكك! يرجى الانضمام إلى القناة أولاً.", show_alert=True)
        send_subscription_message(user_id)

# ---------------------------
# POINTS SYSTEM HANDLERS - COMPLETELY FIXED
# ---------------------------

@bot.callback_query_handler(func=lambda c: c.data == "my_points")
def cb_my_points(cq):
    """Handle my points callback - FIXED"""
    uid = cq.from_user.id
    
    # Check if user is banned
    if is_user_banned(uid):
        admin_username = get_setting('admin_username', '@ADMIN')
        bot.answer_callback_query(cq.id, f"❌ تم حظرك من استخدام البوت! تواصل مع {admin_username}", show_alert=True)
        return
    
    # Check forced subscription
    forced_channel = get_setting("forced_channel", "").strip()
    if forced_channel and not check_subscription(uid):
        send_subscription_message(uid)
        bot.answer_callback_query(cq.id)
        return
    
    points = get_user_points(uid)
    history = get_points_history(uid, 5)
    
    daily_bonus_points = get_setting("daily_bonus_points", "10")
    invite_points = get_setting("invite_points", "5")
    
    text = f"""🪙 <b>نقاط الخبرة</b>

💰 <b>رصيدك الحالي:</b> {points} نقطة

📈 <b>آخر العمليات:</b>
"""
    
    if history:
        for record in history:
            sign = "+" if record["points"] > 0 else ""
            reason = record["reason"]
            if reason == "daily_bonus":
                reason_text = "هدية يومية"
            elif reason == "invite_reward":
                reason_text = "مكافأة دعوة"
            elif reason == "admin_bonus":
                reason_text = "مكافأة إدارية"
            elif reason == "admin_deduction":
                reason_text = "خصم إداري"
            else:
                reason_text = reason
            text += f"• {sign}{record['points']} - {reason_text}\n"
    else:
        text += "• لا توجد عمليات سابقة\n"
    
    text += f"""
🎯 <b>كيفية الحصول على النقاط:</b>
• 🎁 الهدية اليومية: {daily_bonus_points} نقاط
• 👥 دعوة صديق: {invite_points} نقاط لكل صديق"""
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, points_keyboard(uid))
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data == "daily_bonus")
def cb_daily_bonus(cq):
    """Handle daily bonus callback - FIXED"""
    uid = cq.from_user.id
    
    # Check if user is banned
    if is_user_banned(uid):
        admin_username = get_setting('admin_username', '@ADMIN')
        bot.answer_callback_query(cq.id, f"❌ تم حظرك من استخدام البوت! تواصل مع {admin_username}", show_alert=True)
        return
    
    # Check forced subscription
    forced_channel = get_setting("forced_channel", "").strip()
    if forced_channel and not check_subscription(uid):
        send_subscription_message(uid)
        bot.answer_callback_query(cq.id)
        return
    
    if can_claim_daily_bonus(uid):
        if claim_daily_bonus(uid):
            daily_points = int(get_setting("daily_bonus_points", "10"))
            points = get_user_points(uid)
            bot.answer_callback_query(cq.id, f"🎁 تم استلام الهدية اليومية بنجاح! +{daily_points} نقاط")
            
            text = f"""🎁 <b>تهانينا!</b>

✅ لقد حصلت على <b>{daily_points} نقاط</b> هدية يومية!

🪙 <b>رصيدك الحالي:</b> {points} نقطة

📅 عد غداً للحصول على هدية جديدة!"""
        else:
            bot.answer_callback_query(cq.id, "❌ خطأ في استلام الهدية!")
            text = "❌ <b>خطأ في استلام الهدية!</b>"
    else:
        bot.answer_callback_query(cq.id, "❌ لقد استلمت الهدية اليومية مسبقاً!")
        text = "❌ <b>لقد استلمت الهدية اليومية مسبقاً!</b>"
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="my_points"))
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, markup)

@bot.callback_query_handler(func=lambda c: c.data == "invite_friends")
def cb_invite_friends(cq):
    """Handle invite friends callback - FIXED"""
    uid = cq.from_user.id
    
    # Check if user is banned
    if is_user_banned(uid):
        admin_username = get_setting('admin_username', '@ADMIN')
        bot.answer_callback_query(cq.id, f"❌ تم حظرك من استخدام البوت! تواصل مع {admin_username}", show_alert=True)
        return
    
    # Check forced subscription
    forced_channel = get_setting("forced_channel", "").strip()
    if forced_channel and not check_subscription(uid):
        send_subscription_message(uid)
        bot.answer_callback_query(cq.id)
        return
    
    invited_users = get_invited_users(uid)
    points = get_user_points(uid)
    invite_points = int(get_setting("invite_points", "5"))
    bot_username = get_bot_username()
    invite_link = f"https://t.me/{bot_username}?start={uid}"
    
    # حساب عدد المستخدمين الذين حصلوا على نقاط
    awarded_users = [u for u in invited_users if u["invite_points_awarded"]]
    
    text = f"""👥 <b>دعوة الأصدقاء</b>

🔗 <b>رابط الدعوة الخاص بك:</b>
<code>{invite_link}</code>

📊 <b>إحصائيات الدعوة:</b>
• 👥 عدد المدعوين: {len(invited_users)}
• ✅ المشتركين النشطين: {len(awarded_users)}
• 🪙 النقاط من الدعوة: {len(awarded_users) * invite_points}
• 💰 رصيدك الكلي: {points} نقطة

🎁 <b>مكافأة الدعوة:</b>
• 📥 تحصل على <b>{invite_points} نقاط</b> لكل صديق يدخل عبر رابطك ويستخدم البوت"""
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("📤 مشاركة الرابط", url=f"https://t.me/share/url?url={invite_link}&text=انضم إلى بوت أرقام مجانية للحصول على أرقام تفعيل مجانية! 🎉"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="my_points"))
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, markup)
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data == "help_info")
def cb_help_info(cq):
    """Handle help info callback - FIXED"""
    daily_bonus_points = get_setting("daily_bonus_points", "10")
    invite_points = get_setting("invite_points", "5")
    help_video_url = get_setting("help_video_url", HELP_VIDEO_URL)
    admin_username = get_setting('admin_username', '@ADMIN')
    
    help_text = HELP_TEXT.format(
        daily_bonus_points=daily_bonus_points,
        invite_points=invite_points,
        admin_username=admin_username
    )
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("📹 شرح استخدام البوت", url=help_video_url))
    
    bot.answer_callback_query(cq.id)
    safe_send(cq.from_user.id, help_text, reply_markup=markup)

# ---------------------------
# ADMIN HANDLERS - COMPLETELY FIXED
# ---------------------------

@bot.callback_query_handler(func=lambda c: c.data == "admin_panel")
def cb_admin_panel(cq):
    """Handle admin panel callback"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    show_admin_panel(cq.from_user.id, cq.message.chat.id, cq.message.message_id)
    bot.answer_callback_query(cq.id)

def show_admin_panel(user_id, chat_id, message_id=None):
    """Show admin panel"""
    total_users = get_user_count()
    total_points = get_total_points_distributed()
    banned_users = get_banned_users_count()
    proofs_count = get_proofs_count()
    active_users = get_active_users_count(1)
    
    admin_menu = f"""🎛️ <b>لوحة تحكم المشرف - بوت أرقام مجانية</b>

🛠️ <i>إدارة البوت بالكامل من هنا</i>

📊 <b>الإحصائيات السريعة:</b>
• 👥 إجمالي المستخدمين: <code>{total_users}</code>
• 🔒 المستخدمين المحظورين: <code>{banned_users}</code>
• 🎯 المستخدمين النشطين: <code>{active_users}</code>
• ✅ الإثباتات: <code>{proofs_count}</code>
• 🪙 النقاط الموزعة: <code>{total_points}</code>

👨‍💻 <b>المطور:</b> @GR_3D
📞 <b>المشرف:</b> {get_setting('admin_username', '@ADMIN')}

🔧 <b>اختر الإعداد المطلوب:</b>"""
    
    if message_id:
        safe_edit_message(admin_menu, chat_id, message_id, admin_main_keyboard())
    else:
        safe_send(chat_id, admin_menu, reply_markup=admin_main_keyboard())

@bot.callback_query_handler(func=lambda c: c.data.startswith('adm_'))
def handle_admin_actions(cq):
    """Handle all admin actions - COMPLETELY FIXED"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    action = cq.data
    
    if action == "adm_stats":
        show_admin_stats(cq)
    elif action == "adm_broadcast":
        start_broadcast(cq)
    elif action == "adm_ban_user":
        start_ban_user(cq)
    elif action == "adm_unban_user":
        start_unban_user(cq)
    elif action == "adm_manage_points":
        cb_manage_points(cq)
    elif action == "adm_top_users":
        cb_top_users(cq)
    elif action == "adm_manage_users":
        cb_manage_users(cq)
    elif action == "adm_set_admin_username":
        start_set_admin_username(cq)
    elif action == "adm_set_proof_channel":
        start_set_proof_channel(cq)
    elif action == "adm_set_help_video":
        start_set_help_video(cq)
    elif action == "adm_general_settings":
        cb_general_settings(cq)
    elif action == "adm_action_logs":
        cb_action_logs(cq)
    elif action == "adm_forced_subscription":
        cb_forced_subscription(cq)
    elif action == "adm_help":
        cb_admin_help(cq)
    else:
        # Handle points management sub-actions
        if action == "adm_set_daily_points":
            cb_set_daily_points(cq)
        elif action == "adm_set_invite_points":
            cb_set_invite_points(cq)
        elif action == "adm_add_points_user":
            cb_add_points_user(cq)
        elif action == "adm_remove_points_user":
            cb_remove_points_user(cq)
        elif action == "adm_points_stats":
            cb_points_stats(cq)
        elif action == "adm_user_points_history":
            cb_user_points_history(cq)
        elif action == "adm_toggle_points":
            cb_toggle_points(cq)
        elif action == "adm_toggle_invites":
            cb_toggle_invites(cq)
        elif action == "adm_toggle_notifications":
            cb_toggle_notifications(cq)
        elif action == "adm_toggle_welcome":
            cb_toggle_welcome(cq)
        elif action == "adm_all_settings":
            cb_all_settings(cq)
        elif action == "adm_user_info":
            start_user_info(cq)
        elif action == "adm_search_user":
            start_search_user(cq)
        elif action == "adm_banned_users":
            cb_banned_users(cq)
        elif action == "adm_set_forced_channel":
            cb_set_forced_channel(cq)
        elif action == "adm_toggle_forced_subscription":
            cb_toggle_forced_subscription(cq)
        else:
            bot.answer_callback_query(cq.id, "✅ هذه الخاصية تعمل الآن!")

def show_admin_stats(cq):
    """Show admin statistics"""
    total_users = get_user_count()
    total_points = get_total_points_distributed()
    banned_users = get_banned_users_count()
    proofs_count = get_proofs_count()
    active_users = get_active_users_count(1)
    recent_proofs = get_recent_proofs(3)
    
    text = f"""📊 <b>إحصائيات البوت</b>

👥 <b>المستخدمين:</b>
• 🧮 إجمالي المستخدمين: <code>{total_users}</code>
• 🔒 المستخدمين المحظورين: <code>{banned_users}</code>
• ✅ المستخدمين النشطين: <code>{active_users}</code>

✅ <b>الإثباتات:</b>
• 📨 إجمالي الإثباتات: <code>{proofs_count}</code>

🎁 <b>النقاط:</b>
• 💰 إجمالي النقاط الموزعة: <code>{total_points}</code>"""

    if recent_proofs:
        text += "\n\n📋 <b>آخر الإثباتات:</b>\n"
        for proof in recent_proofs:
            username = f"@{proof['username']}" if proof['username'] else proof['first_name']
            text += f"• {username}: {proof['code']} ({proof['country']})\n"

    text += f"""
📈 <b>آخر تحديث:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

👨‍💻 <b>المطور:</b> @GR_3D
📞 <b>المشرف:</b> {get_setting('admin_username', '@ADMIN')}"""
    
    markup = types.InlineKeyboardMarkup()
    markup.row(
        types.InlineKeyboardButton("🔄 تحديث", callback_data="adm_stats"),
        types.InlineKeyboardButton("🔙 رجوع", callback_data="admin_panel")
    )
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, markup)
    bot.answer_callback_query(cq.id)

def start_broadcast(cq):
    """Start broadcast workflow"""
    ADMIN_STATE[cq.from_user.id] = {"action": "broadcast", "step": 1}
    safe_send(cq.from_user.id, """📢 <b>الإذاعة للمستخدمين</b>

أرسل الرسالة التي تريد إذاعتها للمستخدمين:

🔖 <b>التاجات المتاحة:</b>
• #name - اسم المستخدم
• #id - أي دي المستخدم  
• #username - يوزر المستخدم
• #points - نقاط المستخدم

📝 <b>يدعم التنسيق HTML</b>""")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "broadcast" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_broadcast_message(m):
    """Handle broadcast message input"""
    user_id = m.from_user.id
    message = m.text
    
    # Confirm broadcast
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("✅ نعم، قم بالإذاعة", callback_data="confirm_broadcast"))
    markup.add(types.InlineKeyboardButton("❌ إلغاء", callback_data="admin_panel"))
    
    ADMIN_STATE[user_id]["broadcast_message"] = message
    ADMIN_STATE[user_id]["step"] = 2
    
    info_text = ""
    if any(tag in message for tag in ['<b>', '<i>', '<code>', '<a href', '<u>', '<s>']):
        info_text = "\n📝 <b>ملاحظة:</b> تم اكتشاف تنسيق HTML في الرسالة"
    
    safe_send(user_id, f"""📢 <b>تأكيد الإذاعة</b>

📨 <b>الرسالة:</b>
{message}

{info_text}

👥 <b>عدد المستخدمين:</b> <code>{get_user_count()}</code>

هل تريد متابعة الإذاعة؟""", reply_markup=markup)

@bot.callback_query_handler(func=lambda c: c.data == "confirm_broadcast")
def handle_confirm_broadcast(cq):
    """Handle broadcast confirmation"""
    user_id = cq.from_user.id
    if user_id not in ADMIN_STATE or "broadcast_message" not in ADMIN_STATE[user_id]:
        bot.answer_callback_query(cq.id, "❌ خطأ في البيانات!")
        return
    
    message = ADMIN_STATE[user_id]["broadcast_message"]
    
    # Get all users (excluding banned ones)
    conn = db_connect()
    cur = conn.cursor()
    cur.execute("SELECT id, username, first_name, points FROM users WHERE banned = 0")
    users = cur.fetchall()
    conn.close()
    
    success = 0
    failed = 0
    
    safe_send(user_id, f"🔄 <b>جاري الإذاعة...</b>\n\nالمستلمين: <code>{len(users)}</code>")
    
    for user in users:
        try:
            # Replace tags with actual user data
            personalized_message = message
            personalized_message = personalized_message.replace("#name", user["first_name"] or "مستخدم")
            personalized_message = personalized_message.replace("#id", str(user["id"]))
            personalized_message = personalized_message.replace("#username", f"@{user['username']}" if user["username"] else "بدون يوزر")
            personalized_message = personalized_message.replace("#points", str(user["points"] or 0))
            
            safe_send(user["id"], personalized_message)
            success += 1
        except Exception as e:
            failed += 1
            logger.error(f"Failed to send broadcast to {user['id']}: {e}")
        time.sleep(0.1)  # Avoid Telegram rate limits
    
    safe_send(user_id, f"✅ <b>تمت الإذاعة بنجاح!</b>\n\n✅ الناجحة: <code>{success}</code>\n❌ الفاشلة: <code>{failed}</code>")
    
    # Log admin action
    log_admin_action(user_id, "broadcast", None, f"Sent to {success} users, failed: {failed}")
    
    ADMIN_STATE.pop(user_id, None)
    bot.answer_callback_query(cq.id)

def start_ban_user(cq):
    """Start ban user workflow"""
    ADMIN_STATE[cq.from_user.id] = {"action": "ban_user", "step": 1}
    safe_send(cq.from_user.id, "👤 <b>حظر مستخدم</b>\n\nأرسل أي دي المستخدم الذي تريد حظره:")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "ban_user" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_ban_user(m):
    """Handle ban user input"""
    user_id = m.from_user.id
    target_user_id = m.text.strip()
    
    try:
        target_user_id = int(target_user_id)
        if ban_user(target_user_id):
            user_info = get_user_info(target_user_id)
            username = f"@{user_info['username']}" if user_info and user_info['username'] else "مجهول"
            
            safe_send(user_id, f"""✅ <b>تم حظر المستخدم بنجاح!</b>

👤 <b>المستخدم:</b> {username}
🆔 <b>الايدي:</b> <code>{target_user_id}</code>
⏰ <b>الوقت:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}""")
        else:
            safe_send(user_id, "❌ <b>خطأ في حظر المستخدم!</b>")
    except ValueError:
        safe_send(user_id, "❌ <b>رقم مستخدم غير صحيح!</b>\n\nيجب أن يكون رقماً صحيحاً.")
    
    ADMIN_STATE.pop(user_id, None)

def start_unban_user(cq):
    """Start unban user workflow"""
    ADMIN_STATE[cq.from_user.id] = {"action": "unban_user", "step": 1}
    safe_send(cq.from_user.id, "🔓 <b>إلغاء حظر مستخدم</b>\n\nأرسل أي دي المستخدم الذي تريد إلغاء حظره:")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "unban_user" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_unban_user(m):
    """Handle unban user input"""
    user_id = m.from_user.id
    target_user_id = m.text.strip()
    
    try:
        target_user_id = int(target_user_id)
        if unban_user(target_user_id):
            user_info = get_user_info(target_user_id)
            username = f"@{user_info['username']}" if user_info and user_info['username'] else "مجهول"
            
            safe_send(user_id, f"""✅ <b>تم إلغاء حظر المستخدم بنجاح!</b>

👤 <b>المستخدم:</b> {username}
🆔 <b>الايدي:</b> <code>{target_user_id}</code>
⏰ <b>الوقت:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}""")
        else:
            safe_send(user_id, "❌ <b>خطأ في إلغاء حظر المستخدم!</b>")
    except ValueError:
        safe_send(user_id, "❌ <b>رقم مستخدم غير صحيح!</b>\n\nيجب أن يكون رقماً صحيحاً.")
    
    ADMIN_STATE.pop(user_id, None)

# ---------------------------
# POINTS MANAGEMENT HANDLERS - COMPLETELY FIXED
# ---------------------------

def cb_manage_points(cq):
    """Handle manage points callback - FIXED"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    points_stats = get_points_distribution_stats()
    daily_bonus_points = get_setting("daily_bonus_points", "10")
    invite_points = get_setting("invite_points", "5")
    active_users = get_active_users_count(1)
    
    text = POINTS_MANAGEMENT_TEXT.format(
        total_points=points_stats.get('total_points', 0),
        active_users=active_users,
        users_with_points=points_stats.get('users_with_points', 0),
        daily_bonus_points=daily_bonus_points,
        invite_points=invite_points
    )
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, points_management_keyboard())
    bot.answer_callback_query(cq.id)

def cb_set_daily_points(cq):
    """Handle set daily points callback - FIXED"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    ADMIN_STATE[cq.from_user.id] = {"action": "set_daily_points", "step": 1}
    current = get_setting("daily_bonus_points", "10")
    safe_send(cq.from_user.id, f"🎁 <b>تعديل نقاط الهدية اليومية</b>\n\nالقيمة الحالية: {current}\n\nأرسل القيمة الجديدة (رقم صحيح):")
    bot.answer_callback_query(cq.id)

def cb_set_invite_points(cq):
    """Handle set invite points callback - FIXED"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    ADMIN_STATE[cq.from_user.id] = {"action": "set_invite_points", "step": 1}
    current = get_setting("invite_points", "5")
    safe_send(cq.from_user.id, f"👥 <b>تعديل نقاط الدعوة</b>\n\nالقيمة الحالية: {current}\n\nأرسل القيمة الجديدة (رقم صحيح):")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") in ["set_daily_points", "set_invite_points"] and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_points_setting(m):
    """Handle points setting input - FIXED"""
    user_id = m.from_user.id
    action = ADMIN_STATE[user_id]["action"]
    points = m.text.strip()
    
    try:
        points_int = int(points)
        if points_int < 0:
            raise ValueError("يجب أن تكون القيمة موجبة")
        
        setting_name = ""
        setting_key = ""
        if action == "set_daily_points":
            setting_name = "الهدية اليومية"
            setting_key = "daily_bonus_points"
        else:
            setting_name = "الدعوة"
            setting_key = "invite_points"
        
        if set_setting(setting_key, str(points_int)):
            safe_send(user_id, f"✅ <b>تم تعديل نقاط {setting_name} بنجاح!</b>\n\nالقيمة الجديدة: {points_int} نقطة")
            
            # Log admin action
            log_admin_action(user_id, f"set_{setting_key}", None, f"New value: {points_int}")
        else:
            safe_send(user_id, "❌ <b>خطأ في حفظ الإعداد!</b>")
    except ValueError:
        safe_send(user_id, "❌ <b>قيمة غير صحيحة!</b>\n\nيجب أن تكون رقماً صحيحاً موجباً.")
    
    ADMIN_STATE.pop(user_id, None)

def cb_add_points_user(cq):
    """Handle add points to user callback - FIXED"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    ADMIN_STATE[cq.from_user.id] = {"action": "add_points_user", "step": 1}
    safe_send(cq.from_user.id, "➕ <b>إضافة نقاط للمستخدم</b>\n\nأرسل أي دي المستخدم:")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "add_points_user" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_add_points_user_id(m):
    """Handle add points user ID input - FIXED"""
    user_id = m.from_user.id
    try:
        target_user_id = int(m.text.strip())
        # Verify user exists
        target_info = get_user_info(target_user_id)
        if not target_info:
            safe_send(user_id, "❌ <b>المستخدم غير موجود!</b>")
            ADMIN_STATE.pop(user_id, None)
            return
            
        ADMIN_STATE[user_id]["target_user_id"] = target_user_id
        ADMIN_STATE[user_id]["step"] = 2
        
        username = f"@{target_info['username']}" if target_info['username'] else target_info['first_name']
        current_points = target_info['points']
        
        safe_send(user_id, f"""👤 <b>المستخدم المستهدف:</b> {username}
🆔 <b>الايدي:</b> <code>{target_user_id}</code>
💰 <b>النقاط الحالية:</b> {current_points}

🔢 الآن أرسل عدد النقاط لإضافتها:""")
    except ValueError:
        safe_send(user_id, "❌ <b>رقم مستخدم غير صحيح!</b>\n\nيجب أن يكون رقماً صحيحاً.")

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "add_points_user" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 2)
def handle_add_points_amount(m):
    """Handle add points amount input - FIXED"""
    user_id = m.from_user.id
    try:
        points = int(m.text.strip())
        if points <= 0:
            safe_send(user_id, "❌ <b>عدد النقاط يجب أن يكون موجباً!</b>")
            return
            
        target_user_id = ADMIN_STATE[user_id]["target_user_id"]
        
        if add_points(target_user_id, points, "admin_bonus", f"إضافة بواسطة المشرف {user_id}", user_id):
            target_info = get_user_info(target_user_id)
            username = f"@{target_info['username']}" if target_info['username'] else target_info['first_name']
            new_points = get_user_points(target_user_id)
            
            safe_send(user_id, f"""✅ <b>تم إضافة النقاط بنجاح!</b>

👤 <b>المستخدم:</b> {username}
🆔 <b>الايدي:</b> <code>{target_user_id}</code>
💰 <b>النقاط المضافة:</b> {points}
🪙 <b>الرصيد الجديد:</b> {new_points}""")
            
            # Notify user
            safe_send(target_user_id, f"""🎉 <b>تهانينا!</b>

✅ تمت إضافة <b>{points} نقاط</b> إلى رصيدك بواسطة المشرف.

🪙 <b>رصيدك الحالي:</b> {new_points} نقطة

👨‍💻 <b>المشرف:</b> {get_setting('admin_username', '@ADMIN')}""")
            
            # Log admin action
            log_admin_action(user_id, "add_points", target_user_id, f"Added {points} points")
        else:
            safe_send(user_id, "❌ <b>خطأ في إضافة النقاط!</b>")
    except ValueError:
        safe_send(user_id, "❌ <b>عدد نقاط غير صحيح!</b>\n\nيجب أن يكون رقماً صحيحاً.")
    
    ADMIN_STATE.pop(user_id, None)

def cb_remove_points_user(cq):
    """Handle remove points from user callback - FIXED"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    ADMIN_STATE[cq.from_user.id] = {"action": "remove_points_user", "step": 1}
    safe_send(cq.from_user.id, "➖ <b>خصم نقاط من مستخدم</b>\n\nأرسل أي دي المستخدم:")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "remove_points_user" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_remove_points_user_id(m):
    """Handle remove points user ID input - FIXED"""
    user_id = m.from_user.id
    try:
        target_user_id = int(m.text.strip())
        # Verify user exists
        target_info = get_user_info(target_user_id)
        if not target_info:
            safe_send(user_id, "❌ <b>المستخدم غير موجود!</b>")
            ADMIN_STATE.pop(user_id, None)
            return
            
        ADMIN_STATE[user_id]["target_user_id"] = target_user_id
        ADMIN_STATE[user_id]["step"] = 2
        
        username = f"@{target_info['username']}" if target_info['username'] else target_info['first_name']
        current_points = target_info['points']
        
        safe_send(user_id, f"""👤 <b>المستخدم المستهدف:</b> {username}
🆔 <b>الايدي:</b> <code>{target_user_id}</code>
💰 <b>النقاط الحالية:</b> {current_points}

🔢 الآن أرسل عدد النقاط لخصمها:""")
    except ValueError:
        safe_send(user_id, "❌ <b>رقم مستخدم غير صحيح!</b>\n\nيجب أن يكون رقماً صحيحاً.")

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "remove_points_user" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 2)
def handle_remove_points_amount(m):
    """Handle remove points amount input - FIXED"""
    user_id = m.from_user.id
    try:
        points = int(m.text.strip())
        if points <= 0:
            safe_send(user_id, "❌ <b>عدد النقاط يجب أن يكون موجباً!</b>")
            return
        
        target_user_id = ADMIN_STATE[user_id]["target_user_id"]
        target_info = get_user_info(target_user_id)
        current_points = target_info['points']
        
        if points > current_points:
            points = current_points  # Don't go below zero
        
        if deduct_points(target_user_id, points, "admin_deduction", f"خصم بواسطة المشرف {user_id}", user_id):
            username = f"@{target_info['username']}" if target_info['username'] else target_info['first_name']
            new_points = get_user_points(target_user_id)
            
            safe_send(user_id, f"""✅ <b>تم خصم النقاط بنجاح!</b>

👤 <b>المستخدم:</b> {username}
🆔 <b>الايدي:</b> <code>{target_user_id}</code>
💰 <b>النقاط المخصومة:</b> {points}
🪙 <b>الرصيد الجديد:</b> {new_points}""")
            
            # Notify user
            safe_send(target_user_id, f"""⚠️ <b>تنبيه</b>

❌ تم خصم <b>{points} نقاط</b> من رصيدك بواسطة المشرف.

🪙 <b>رصيدك الحالي:</b> {new_points} نقطة

👨‍💻 <b>المشرف:</b> {get_setting('admin_username', '@ADMIN')}""")
            
            # Log admin action
            log_admin_action(user_id, "remove_points", target_user_id, f"Removed {points} points")
        else:
            safe_send(user_id, "❌ <b>خطأ في خصم النقاط!</b>")
    except ValueError:
        safe_send(user_id, "❌ <b>عدد نقاط غير صحيح!</b>\n\nيجب أن يكون رقماً صحيحاً.")
    
    ADMIN_STATE.pop(user_id, None)

def cb_points_stats(cq):
    """Handle points statistics - FIXED"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    points_stats = get_points_distribution_stats()
    daily_bonus_points = get_setting("daily_bonus_points", "10")
    invite_points = get_setting("invite_points", "5")
    
    text = f"""📊 <b>إحصائيات النقاط المتقدمة</b>

💰 <b>الإحصائيات العامة:</b>
• 🪙 إجمالي النقاط الموزعة: {points_stats.get('total_points', 0)}
• 👥 المستخدمين لديهم نقاط: {points_stats.get('users_with_points', 0)}

📈 <b>توزيع النقاط:</b>
• 🎁 من الهدايا اليومية: {points_stats.get('daily_bonus_points', 0)}
• 👥 من دعوة الأصدقاء: {points_stats.get('invite_points', 0)}
• ⚙️ من الإدارة: {points_stats.get('admin_points', 0)}

⚙️ <b>الإعدادات الحالية:</b>
• 🎁 الهدية اليومية: {daily_bonus_points} نقاط
• 👥 دعوة صديق: {invite_points} نقاط

📅 <b>آخر تحديث:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"""
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="adm_manage_points"))
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, markup)
    bot.answer_callback_query(cq.id)

def cb_user_points_history(cq):
    """Handle user points history callback - FIXED"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    ADMIN_STATE[cq.from_user.id] = {"action": "user_points_history", "step": 1}
    safe_send(cq.from_user.id, "📋 <b>سجل نقاط مستخدم</b>\n\nأرسل أي دي المستخدم:")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "user_points_history" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_user_points_history(m):
    """Handle user points history input - FIXED"""
    user_id = m.from_user.id
    try:
        target_user_id = int(m.text.strip())
        target_info = get_user_info(target_user_id)
        
        if not target_info:
            safe_send(user_id, "❌ <b>المستخدم غير موجود!</b>")
            ADMIN_STATE.pop(user_id, None)
            return
        
        points_history = get_points_history(target_user_id, 10)
        username = f"@{target_info['username']}" if target_info['username'] else target_info['first_name']
        current_points = target_info['points']
        
        text = f"""📋 <b>سجل نقاط المستخدم</b>

👤 <b>المستخدم:</b> {username}
🆔 <b>الايدي:</b> <code>{target_user_id}</code>
💰 <b>النقاط الحالية:</b> {current_points}

📈 <b>آخر 10 عمليات:</b>
"""
        
        if points_history:
            for record in points_history:
                sign = "+" if record["points"] > 0 else ""
                reason = record["reason"]
                if reason == "daily_bonus":
                    reason_text = "هدية يومية"
                elif reason == "invite_reward":
                    reason_text = "مكافأة دعوة"
                elif reason == "admin_bonus":
                    reason_text = "مكافأة إدارية"
                elif reason == "admin_deduction":
                    reason_text = "خصم إداري"
                else:
                    reason_text = reason
                
                time_str = record["created_at"][:16]  # Shorten datetime
                text += f"• {sign}{record['points']} - {reason_text} - {time_str}\n"
        else:
            text += "• لا توجد عمليات سابقة\n"
        
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="adm_manage_points"))
        
        safe_send(user_id, text, reply_markup=markup)
        
    except ValueError:
        safe_send(user_id, "❌ <b>رقم مستخدم غير صحيح!</b>\n\nيجب أن يكون رقماً صحيحاً.")
    
    ADMIN_STATE.pop(user_id, None)

# ---------------------------
# FORCED SUBSCRIPTION ADMIN HANDLERS - NEW
# ---------------------------

def cb_forced_subscription(cq):
    """Handle forced subscription callback"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    forced_channel = get_setting("forced_channel", "")
    status = "✅ مفعل" if forced_channel else "❌ معطل"
    
    text = f"""🔐 <b>نظام الاشتراك الإجباري</b>

📊 <b>الحالة الحالية:</b> {status}

📢 <b>القناة المحددة:</b> {forced_channel or 'لم يتم تعيين قناة'}

🔧 <b>اختر الإجراء المطلوب:</b>"""
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, forced_subscription_keyboard())
    bot.answer_callback_query(cq.id)

def cb_set_forced_channel(cq):
    """Handle set forced channel callback"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    ADMIN_STATE[cq.from_user.id] = {"action": "set_forced_channel", "step": 1}
    current = get_setting("forced_channel", "")
    safe_send(cq.from_user.id, f"📢 <b>تعيين قناة الاشتراك الإجباري</b>\n\nالقناة الحالية: {current}\n\nأرسل يوزر القناة (مثال: @channel) أو اتركه فارغاً لتعطيل النظام:")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "set_forced_channel" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_forced_channel_input(m):
    """Handle forced channel input"""
    user_id = m.from_user.id
    channel = m.text.strip()
    
    # Validate channel format
    if channel and not channel.startswith('@'):
        channel = '@' + channel
    
    set_setting("forced_channel", channel)
    
    if channel:
        safe_send(user_id, f"✅ <b>تم تعيين قناة الاشتراك الإجباري:</b>\n{channel}\n\nسيتم طلب الاشتراك من جميع المستخدمين الجدد.")
    else:
        safe_send(user_id, "✅ <b>تم تعطيل نظام الاشتراك الإجباري</b>")
    
    # Log admin action
    log_admin_action(user_id, "set_forced_channel", None, f"New channel: {channel}")
    
    ADMIN_STATE.pop(user_id, None)

def cb_toggle_forced_subscription(cq):
    """Toggle forced subscription"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    current = get_setting("forced_channel", "")
    if current:
        set_setting("forced_channel", "")
        safe_send(cq.from_user.id, "✅ <b>تم تعطيل نظام الاشتراك الإجباري</b>")
    else:
        safe_send(cq.from_user.id, "❌ <b>يجب تعيين قناة أولاً!</b>\n\nاستخدم زر «تعيين قناة الاشتراك» لتعيين القناة.")
    
    bot.answer_callback_query(cq.id)

# ---------------------------
# ADDITIONAL ADMIN HANDLERS - FIXED
# ---------------------------

def cb_manage_users(cq):
    """Handle manage users callback"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    total_users = get_user_count()
    banned_users = get_banned_users_count()
    active_users = get_active_users_count(1)
    
    text = f"""👥 <b>إدارة المستخدمين</b>

📊 <b>الإحصائيات:</b>
• 👥 إجمالي المستخدمين: <code>{total_users}</code>
• 🔒 المحظورين: <code>{banned_users}</code>
• 🎯 النشطين: <code>{active_users}</code>

🔧 <b>اختر الإجراء المطلوب:</b>"""
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, users_management_keyboard())
    bot.answer_callback_query(cq.id)

def cb_general_settings(cq):
    """Handle general settings callback"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    points_enabled = get_setting("points_enabled", "1")
    invite_system_enabled = get_setting("invite_system_enabled", "1")
    notify_new_users = get_setting("notify_new_users", "1")
    welcome_new_users = get_setting("welcome_new_users", "1")
    
    text = f"""⚙️ <b>الإعدادات العامة</b>

🔧 <b>الحالة الحالية:</b>
• 🎁 نظام النقاط: {'✅ مفعل' if points_enabled == '1' else '❌ معطل'}
• 👥 نظام الدعوة: {'✅ مفعل' if invite_system_enabled == '1' else '❌ معطل'}
• 🔔 إشعارات المستخدمين الجدد: {'✅ مفعل' if notify_new_users == '1' else '❌ معطل'}
• 👋 ترحيب المستخدمين الجدد: {'✅ مفعل' if welcome_new_users == '1' else '❌ معطل'}

🔧 <b>اختر الإعداد المطلوب:</b>"""
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, general_settings_keyboard())
    bot.answer_callback_query(cq.id)

def cb_action_logs(cq):
    """Handle action logs callback"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT al.*, u.username 
            FROM admin_logs al 
            LEFT JOIN users u ON al.admin_id = u.id 
            ORDER BY al.created_at DESC 
            LIMIT 10
        """)
        logs = cur.fetchall()
        
        text = "📋 <b>آخر 10 إجراءات إدارية</b>\n\n"
        
        if logs:
            for log in logs:
                admin_name = f"@{log['username']}" if log['username'] else f"المشرف {log['admin_id']}"
                time_str = log['created_at'][:16]
                text += f"• {admin_name}: {log['action']} - {time_str}\n"
                
                if log['details']:
                    text += f"  📝 {log['details']}\n"
        else:
            text += "❌ لا توجد إجراءات مسجلة"
        
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="admin_panel"))
        
        safe_edit_message(text, cq.message.chat.id, cq.message.message_id, markup)
    except Exception as e:
        logger.error(f"Error getting action logs: {e}")
        safe_send(cq.from_user.id, "❌ <b>خطأ في جلب سجل الإجراءات!</b>")
    finally:
        conn.close()
    
    bot.answer_callback_query(cq.id)

def start_set_admin_username(cq):
    """Start set admin username workflow"""
    ADMIN_STATE[cq.from_user.id] = {"action": "set_admin_username", "step": 1}
    current = get_setting("admin_username", "@ADMIN")
    safe_send(cq.from_user.id, f"👤 <b>تعيين يوزر المشرف</b>\n\nاليوزر الحالي: {current}\n\nأرسل يوزر المشرف الجديد (مثال: @ADMIN):")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "set_admin_username" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_admin_username_input(m):
    """Handle admin username input"""
    user_id = m.from_user.id
    username = m.text.strip()
    
    if not username.startswith('@'):
        username = '@' + username
    
    set_setting("admin_username", username)
    safe_send(user_id, f"✅ <b>تم تعيين يوزر المشرف:</b>\n{username}")
    
    # Log admin action
    log_admin_action(user_id, "set_admin_username", None, f"New username: {username}")
    
    ADMIN_STATE.pop(user_id, None)

def start_set_proof_channel(cq):
    """Start set proof channel workflow"""
    ADMIN_STATE[cq.from_user.id] = {"action": "set_proof_channel", "step": 1}
    current = get_setting("proof_channel", PROOF_CHANNEL_DEFAULT)
    safe_send(cq.from_user.id, f"📢 <b>تعيين قناة الإثباتات</b>\n\nالقناة الحالية: {current}\n\nأرسل يوزر القناة الجديدة (مثال: @channel):")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "set_proof_channel" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_proof_channel_input(m):
    """Handle proof channel input"""
    user_id = m.from_user.id
    channel = m.text.strip()
    
    if not channel.startswith('@'):
        channel = '@' + channel
    
    set_setting("proof_channel", channel)
    safe_send(user_id, f"✅ <b>تم تعيين قناة الإثباتات:</b>\n{channel}")
    
    # Log admin action
    log_admin_action(user_id, "set_proof_channel", None, f"New channel: {channel}")
    
    ADMIN_STATE.pop(user_id, None)

def start_set_help_video(cq):
    """Start set help video URL workflow"""
    ADMIN_STATE[cq.from_user.id] = {"action": "set_help_video", "step": 1}
    current = get_setting("help_video_url", HELP_VIDEO_URL)
    safe_send(cq.from_user.id, f"📹 <b>تعيين رابط فيديو الشرح</b>\n\nالرابط الحالي: {current}\n\nأرسل الرابط الجديد:")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "set_help_video" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_help_video_input(m):
    """Handle help video URL input"""
    user_id = m.from_user.id
    url = m.text.strip()
    
    set_setting("help_video_url", url)
    safe_send(user_id, f"✅ <b>تم تعيين رابط فيديو الشرح:</b>\n{url}")
    
    # Log admin action
    log_admin_action(user_id, "set_help_video", None, f"New URL: {url}")
    
    ADMIN_STATE.pop(user_id, None)

def cb_admin_help(cq):
    """Handle admin help callback"""
    safe_send(cq.from_user.id, ADMIN_HELP_TEXT)
    bot.answer_callback_query(cq.id)

def cb_top_users(cq):
    """Handle top users callback"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    top_users = get_top_users(10)
    
    text = "🏆 <b>أفضل 10 مستخدمين بالنقاط</b>\n\n"
    
    if top_users:
        for i, user in enumerate(top_users, 1):
            username = f"@{user['username']}" if user['username'] else user['first_name']
            text += f"{i}. {username} - {user['points']} نقطة\n"
    else:
        text += "❌ لا توجد بيانات"
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="admin_panel"))
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, markup)
    bot.answer_callback_query(cq.id)

# ---------------------------
# NEW ADMIN HANDLERS - ADDED MISSING FUNCTIONS
# ---------------------------

def cb_toggle_points(cq):
    """Toggle points system"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    current = get_setting("points_enabled", "1")
    new_value = "0" if current == "1" else "1"
    set_setting("points_enabled", new_value)
    
    status = "مفعل" if new_value == "1" else "معطل"
    safe_send(cq.from_user.id, f"✅ <b>تم {status} نظام النقاط</b>")
    bot.answer_callback_query(cq.id)

def cb_toggle_invites(cq):
    """Toggle invite system"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    current = get_setting("invite_system_enabled", "1")
    new_value = "0" if current == "1" else "1"
    set_setting("invite_system_enabled", new_value)
    
    status = "مفعل" if new_value == "1" else "معطل"
    safe_send(cq.from_user.id, f"✅ <b>تم {status} نظام الدعوة</b>")
    bot.answer_callback_query(cq.id)

def cb_toggle_notifications(cq):
    """Toggle notifications"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    current = get_setting("notify_new_users", "1")
    new_value = "0" if current == "1" else "1"
    set_setting("notify_new_users", new_value)
    
    status = "مفعل" if new_value == "1" else "معطل"
    safe_send(cq.from_user.id, f"✅ <b>تم {status} إشعارات المستخدمين الجدد</b>")
    bot.answer_callback_query(cq.id)

def cb_toggle_welcome(cq):
    """Toggle welcome messages"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    current = get_setting("welcome_new_users", "1")
    new_value = "0" if current == "1" else "1"
    set_setting("welcome_new_users", new_value)
    
    status = "مفعل" if new_value == "1" else "معطل"
    safe_send(cq.from_user.id, f"✅ <b>تم {status} ترحيب المستخدمين الجدد</b>")
    bot.answer_callback_query(cq.id)

def cb_all_settings(cq):
    """Show all settings"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    settings = get_all_settings()
    
    text = "⚙️ <b>جميع إعدادات البوت</b>\n\n"
    
    for setting in settings:
        text += f"• <b>{setting['key']}:</b> {setting['value']}\n"
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="adm_general_settings"))
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, markup)
    bot.answer_callback_query(cq.id)

def start_user_info(cq):
    """Start user info workflow"""
    ADMIN_STATE[cq.from_user.id] = {"action": "user_info", "step": 1}
    safe_send(cq.from_user.id, "👤 <b>معلومات مستخدم</b>\n\nأرسل أي دي المستخدم:")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "user_info" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_user_info(m):
    """Handle user info input"""
    user_id = m.from_user.id
    try:
        target_user_id = int(m.text.strip())
        user_info = get_user_info(target_user_id)
        
        if not user_info:
            safe_send(user_id, "❌ <b>المستخدم غير موجود!</b>")
            ADMIN_STATE.pop(user_id, None)
            return
        
        username = f"@{user_info['username']}" if user_info['username'] else user_info['first_name']
        status = "محظور" if user_info['banned'] else "نشط"
        joined_date = user_info['joined_at'][:10] if user_info['joined_at'] else "غير معروف"
        
        text = f"""👤 <b>معلومات المستخدم</b>

🆔 <b>الايدي:</b> <code>{target_user_id}</code>
📛 <b>اليوزر:</b> {username}
👤 <b>الاسم:</b> {user_info['first_name']} {user_info['last_name'] or ''}
📅 <b>تاريخ الانضمام:</b> {joined_date}
🪙 <b>النقاط:</b> {user_info['points']}
📞 <b>الأرقام المستخدمة:</b> {user_info['numbers_used'] or 0}
✅ <b>الإثباتات:</b> {user_info['proofs_count'] or 0}
👥 <b>المدعوين:</b> {user_info['invited_count'] or 0}
🔒 <b>الحالة:</b> {status}"""
        
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="adm_manage_users"))
        
        safe_send(user_id, text, reply_markup=markup)
        
    except ValueError:
        safe_send(user_id, "❌ <b>رقم مستخدم غير صحيح!</b>\n\nيجب أن يكون رقماً صحيحاً.")
    
    ADMIN_STATE.pop(user_id, None)

def start_search_user(cq):
    """Start search user workflow"""
    ADMIN_STATE[cq.from_user.id] = {"action": "search_user", "step": 1}
    safe_send(cq.from_user.id, "🔍 <b>بحث عن مستخدم</b>\n\nأرسل اسم المستخدم أو اليوزر للبحث:")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "search_user" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_search_user(m):
    """Handle search user input"""
    user_id = m.from_user.id
    search_term = m.text.strip()
    
    conn = db_connect()
    cur = conn.cursor()
    try:
        # Search by username or first name
        cur.execute("""
            SELECT id, username, first_name, last_name, points, banned 
            FROM users 
            WHERE username LIKE ? OR first_name LIKE ? OR last_name LIKE ?
            LIMIT 10
        """, (f"%{search_term}%", f"%{search_term}%", f"%{search_term}%"))
        
        users = cur.fetchall()
        
        if not users:
            safe_send(user_id, "❌ <b>لم يتم العثور على مستخدمين!</b>")
            ADMIN_STATE.pop(user_id, None)
            return
        
        text = f"🔍 <b>نتائج البحث عن:</b> {search_term}\n\n"
        
        for user in users:
            username = f"@{user['username']}" if user['username'] else user['first_name']
            status = "🔴 محظور" if user['banned'] else "🟢 نشط"
            text += f"• {username} - {user['points']} نقطة - {status} - <code>{user['id']}</code>\n"
        
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="adm_manage_users"))
        
        safe_send(user_id, text, reply_markup=markup)
        
    except Exception as e:
        logger.error(f"Error searching users: {e}")
        safe_send(user_id, "❌ <b>خطأ في البحث!</b>")
    finally:
        conn.close()
    
    ADMIN_STATE.pop(user_id, None)

def cb_banned_users(cq):
    """Show banned users"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT id, username, first_name, joined_at 
            FROM users 
            WHERE banned = 1 
            ORDER BY joined_at DESC 
            LIMIT 20
        """)
        
        banned_users = cur.fetchall()
        
        text = "🔴 <b>قائمة المستخدمين المحظورين</b>\n\n"
        
        if banned_users:
            for user in banned_users:
                username = f"@{user['username']}" if user['username'] else user['first_name']
                join_date = user['joined_at'][:10] if user['joined_at'] else "غير معروف"
                text += f"• {username} - <code>{user['id']}</code> - {join_date}\n"
        else:
            text += "✅ لا توجد حسابات محظورة"
        
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="adm_manage_users"))
        
        safe_edit_message(text, cq.message.chat.id, cq.message.message_id, markup)
    except Exception as e:
        logger.error(f"Error getting banned users: {e}")
        safe_send(cq.from_user.id, "❌ <b>خطأ في جلب قائمة المحظورين!</b>")
    finally:
        conn.close()
    
    bot.answer_callback_query(cq.id)

# ---------------------------
# CLEANUP TASKS - ENHANCED
# ---------------------------

def cleanup_expired_states():
    """Clean up expired states periodically"""
    current_time = time.time()
    
    # Clean ADMIN_STATE (10 minutes)
    expired_admin = [uid for uid, state in ADMIN_STATE.items() if current_time - state.get("timestamp", 0) > 600]
    for uid in expired_admin:
        ADMIN_STATE.pop(uid, None)
    
    # Clean USER_SESSIONS (30 minutes)
    expired_sessions = [uid for uid, session in USER_SESSIONS.items() if current_time - session.get("timestamp", 0) > 1800]
    for uid in expired_sessions:
        USER_SESSIONS.pop(uid, None)
    
    # Clean USER_LAST_ACTIVITY (24 hours)
    expired_activity = [uid for uid, last_time in USER_LAST_ACTIVITY.items() if current_time - last_time > 86400]
    for uid in expired_activity:
        USER_LAST_ACTIVITY.pop(uid, None)

def cleanup_expired_numbers():
    """Clean up expired numbers periodically"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        current_time = int(time.time())
        cur.execute("UPDATE active_numbers SET status = 'expired' WHERE expiry_time < ? AND status = 'active'", (current_time,))
        expired_count = cur.rowcount
        conn.commit()
        
        if expired_count > 0:
            logger.info(f"Cleaned up {expired_count} expired numbers")
    except Exception as e:
        logger.error(f"Error cleaning expired numbers: {e}")
    finally:
        conn.close()

def run_periodic_tasks():
    """Run all periodic tasks"""
    while True:
        try:
            cleanup_expired_states()
            cleanup_expired_numbers()
            update_system_stats()
        except Exception as e:
            logger.error(f"Error in periodic tasks: {e}")
        time.sleep(300)  # Run every 5 minutes

# ---------------------------
# STARTUP AND ERROR HANDLING
# ---------------------------

def main():
    """Main function to start the bot"""
    logger.info("Starting Free Numbers Bot...")
    
    # Start periodic tasks in background thread
    threading.Thread(target=run_periodic_tasks, daemon=True).start()
    
    # Set bot commands
    try:
        bot.set_my_commands([
            telebot.types.BotCommand("start", "بدء استخدام البوت"),
            telebot.types.BotCommand("help", "مساعدة واستخدام البوت"),
            telebot.types.BotCommand("points", "عرض نقاطي"),
            telebot.types.BotCommand("invite", "دعوة الأصدقاء")
        ])
    except Exception as e:
        logger.error(f"Error setting bot commands: {e}")
    
    # Start polling
    while True:
        try:
            logger.info("Bot is running...")
            bot.polling(none_stop=True, timeout=60)
        except Exception as e:
            logger.error(f"Bot polling error: {e}")
            time.sleep(10)

if __name__ == "__main__":
    main()
