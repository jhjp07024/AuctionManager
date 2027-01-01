# database.py
import os
import pymysql
from pymysql import Error
from pymysql.constants import CLIENT
import uuid
from werkzeug.security import generate_password_hash, check_password_hash
import logging

HEARTBEAT_TIMEOUT_SECONDS = 90
_session_column_checked = False

try:
    import _db_secrets as _local_db_secrets
except ImportError:
    _local_db_secrets = None


def _get_db_setting(env_key, attr_name, default=""):
    val = os.environ.get(env_key)
    if val:
        return val
    if _local_db_secrets is not None:
        secret_val = getattr(_local_db_secrets, attr_name, "")
        if secret_val:
            return secret_val
    return default


DB_CONFIG = {
    'host': _get_db_setting('AUCTION_DB_HOST', 'DB_HOST'),
    'user': _get_db_setting('AUCTION_DB_USER', 'DB_USER'),
    'password': _get_db_setting('AUCTION_DB_PASSWORD', 'DB_PASSWORD'),
    'database': _get_db_setting('AUCTION_DB_NAME', 'DB_NAME'),
    'port': int(_get_db_setting('AUCTION_DB_PORT', 'DB_PORT', '3306')),
}

def get_db_connection():
    """데이터베이스 연결을 생성하고 반환합니다."""
    if not all([DB_CONFIG['host'], DB_CONFIG['user'], DB_CONFIG['password'], DB_CONFIG['database']]):
        logging.error("DB 접속 설정이 구성되지 않았습니다. 환경변수(AUCTION_DB_*) 또는 _db_secrets.py를 확인하세요.")
        return None
    try:
        conn = pymysql.connect(**DB_CONFIG, client_flag=CLIENT.FOUND_ROWS)
        return conn
    except Error as e:
        logging.error(f"데이터베이스 연결 오류: {e}")
        return None


def _ensure_session_token_column(conn):
    """program_users 테이블에 session_token 컬럼이 없으면 자동으로 추가합니다."""
    global _session_column_checked
    if _session_column_checked:
        return True
    cursor = conn.cursor()
    try:
        cursor.execute("SHOW COLUMNS FROM program_users LIKE 'session_token'")
        if not cursor.fetchone():
            cursor.execute("ALTER TABLE program_users ADD COLUMN session_token VARCHAR(64) NULL")
            conn.commit()
            logging.info("program_users 테이블에 session_token 컬럼을 추가했습니다.")
        _session_column_checked = True
        return True
    except Error as e:
        logging.error(f"session_token 컬럼 확인/추가 실패: {e}")
        return False
    finally:
        cursor.close()

def sign_up(username, password):
    # ... (기존과 동일) ...
    conn = get_db_connection()
    if not conn: return False, "데이터베이스에 연결할 수 없습니다."
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM program_users WHERE username = %s", (username,))
        if cursor.fetchone(): return False, "이미 사용 중인 아이디입니다."
        user_id = str(uuid.uuid4())
        hashed_password = generate_password_hash(password)
        cursor.execute("INSERT INTO program_users (id, username, password_hash) VALUES (%s, %s, %s)", (user_id, username, hashed_password))
        conn.commit()
        return True, "회원가입이 완료되었습니다. 관리자의 승인을 기다려주세요."
    except Error as e:
        logging.error(f"회원가입 중 오류 발생: {e}"); return False, f"오류가 발생했습니다: {e}"
    finally:
        if conn.open: cursor.close(); conn.close()

def login(username, password, force=False):
    """사용자 로그인을 확인하고, DB 서버 시간(NOW())과 session_token으로 동시 접속을 제어합니다.

    Returns:
        tuple[str | None, str | None, str, str]: (user_id, session_token, status, message)
        status: 'OK' | 'ACTIVE_SESSION' | 'ERROR'
    """
    conn = get_db_connection()
    if not conn:
        return None, None, 'ERROR', "데이터베이스에 연결할 수 없습니다."

    if not _ensure_session_token_column(conn):
        if conn.open:
            conn.close()
        return None, None, 'ERROR', "DB에 session_token 컬럼이 없습니다. 관리자에게 문의하세요."

    cursor = conn.cursor(pymysql.cursors.DictCursor)
    try:
        cursor.execute(
            """
            SELECT id, password_hash, is_approved, is_logged_in,
                   (is_logged_in = TRUE
                    AND last_heartbeat IS NOT NULL
                    AND last_heartbeat > NOW() - INTERVAL %s SECOND) AS is_active_session
            FROM program_users
            WHERE username = %s
            """,
            (HEARTBEAT_TIMEOUT_SECONDS, username),
        )
        user = cursor.fetchone()

        if not (user and check_password_hash(user['password_hash'], password)):
            logging.warning(f"사용자 [{username}] 로그인 실패: 아이디 또는 비밀번호 불일치")
            return None, None, 'ERROR', "아이디 또는 비밀번호가 일치하지 않습니다."

        if not user['is_approved']:
            logging.warning(f"사용자 [{username}] 로그인 실패: 미승인 계정")
            return None, None, 'ERROR', "관리자의 승인이 필요한 계정입니다."

        if user['is_active_session'] and not force:
            logging.warning(f"사용자 [{username}] 활성 세션 감지: 강제 로그인 확인 필요")
            return None, None, 'ACTIVE_SESSION', "다른 곳에서 이미 실행 중이거나 이전 세션이 비정상 종료되었습니다."

        if user['is_logged_in']:
            if force:
                logging.warning(f"사용자 [{username}] 기존 세션을 종료하고 강제 로그인합니다.")
            else:
                logging.warning(f"사용자 [{username}]의 이전 세션이 만료되어 새 세션으로 로그인합니다.")

        session_token = str(uuid.uuid4())
        cursor.execute(
            """
            UPDATE program_users
            SET is_logged_in = TRUE, last_heartbeat = NOW(), session_token = %s
            WHERE id = %s
            """,
            (session_token, user['id']),
        )
        conn.commit()
        logging.info(f"사용자 [{username}] 로그인 성공.")
        return user['id'], session_token, 'OK', "로그인 성공"

    except Error as e:
        logging.error(f"로그인 중 오류 발생: {e}")
        return None, None, 'ERROR', f"오류가 발생했습니다: {e}"
    finally:
        if conn.open:
            cursor.close()
            conn.close()


def update_heartbeat(user_id, session_token):
    """주기적으로 하트비트를 업데이트하고 세션 유효성을 검증합니다.

    Returns:
        bool | None: True(유효), False(다른 위치 로그인으로 세션 무효화), None(일시적 DB 오류)
    """
    conn = get_db_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE program_users
            SET last_heartbeat = NOW()
            WHERE id = %s AND is_logged_in = TRUE AND session_token = %s
            """,
            (user_id, session_token),
        )
        conn.commit()
        if cursor.rowcount == 0:
            logging.warning(f"사용자 [{user_id}] 세션 토큰 불일치 감지 (다른 위치에서 로그인됨).")
            return False
        logging.debug(f"하트비트 업데이트: {user_id}")
        return True
    except Error as e:
        logging.error(f"하트비트 업데이트 중 오류 발생: {e}")
        return None
    finally:
        if conn.open:
            cursor.close()
            conn.close()


def logout(user_id, session_token=None):
    """로그아웃 시 본인 세션 토큰과 일치하는 경우에만 로그인 플래그를 해제합니다."""
    conn = get_db_connection()
    if not conn:
        return
    try:
        cursor = conn.cursor()
        if session_token:
            cursor.execute(
                """
                UPDATE program_users
                SET is_logged_in = FALSE, session_token = NULL
                WHERE id = %s AND session_token = %s
                """,
                (user_id, session_token),
            )
        else:
            cursor.execute(
                "UPDATE program_users SET is_logged_in = FALSE, session_token = NULL WHERE id = %s",
                (user_id,),
            )
        conn.commit()
        logging.info(f"사용자 [{user_id}] 로그아웃 처리 완료.")
    except Error as e:
        logging.error(f"로그아웃 처리 중 오류 발생: {e}")
    finally:
        if conn.open:
            cursor.close()
            conn.close()

def change_password(user_id, old_password, new_password):
    """사용자의 비밀번호를 변경합니다."""
    conn = get_db_connection()
    if not conn:
        return False, "데이터베이스에 연결할 수 없습니다."

    cursor = conn.cursor(pymysql.cursors.DictCursor)
    try:
        # 1. 현재 비밀번호 확인
        cursor.execute("SELECT password_hash FROM program_users WHERE id = %s", (user_id,))
        user = cursor.fetchone()
        if not (user and check_password_hash(user['password_hash'], old_password)):
            logging.warning(f"사용자 [{user_id}] 비밀번호 변경 실패: 현재 비밀번호 불일치")
            return False, "현재 비밀번호가 일치하지 않습니다."

        # 2. 새 비밀번호 업데이트
        new_hashed_password = generate_password_hash(new_password)
        cursor.execute(
            "UPDATE program_users SET password_hash = %s WHERE id = %s",
            (new_hashed_password, user_id)
        )
        conn.commit()
        logging.info(f"사용자 [{user_id}] 비밀번호 변경 성공.")
        return True, "비밀번호가 성공적으로 변경되었습니다."

    except Error as e:
        logging.error(f"비밀번호 변경 중 오류 발생: {e}")
        return False, f"오류가 발생했습니다: {e}"
    finally:
        if conn.open:
            cursor.close()
            conn.close()

def get_auction_accounts(user_id):
    conn = get_db_connection();
    if not conn: return []
    try:
        cursor = conn.cursor(pymysql.cursors.DictCursor)
        cursor.execute("SELECT id, auction_id, auction_password FROM auction_accounts WHERE user_id = %s ORDER BY created_at", (user_id,))
        return cursor.fetchall()
    except Error as e:
        logging.error(f"옥션 계정 조회 중 오류 발생: {e}"); return []
    finally:
        if conn.open: cursor.close(); conn.close()

def add_auction_account(user_id, auction_id, auction_password=""):
    """DB에는 옥션 아이디만 저장합니다 (비밀번호는 로컬 DPAPI 저장소에 별도 보관)."""
    conn = get_db_connection()
    if not conn: return False, "데이터베이스에 연결할 수 없습니다."
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(id) FROM auction_accounts WHERE user_id = %s", (user_id,))
        if cursor.fetchone()[0] >= 10: return False, "최대 10개의 옥션 계정만 등록할 수 있습니다."
        cursor.execute(
            "INSERT INTO auction_accounts (user_id, auction_id, auction_password) VALUES (%s, %s, %s)",
            (user_id, auction_id, ""),
        )
        conn.commit()
        return True, "옥션 계정이 추가되었습니다. (비밀번호는 이 PC에 암호화 저장)"
    except Error as e:
        logging.error(f"옥션 계정 추가 중 오류 발생: {e}"); return False, f"오류가 발생했습니다: {e}"
    finally:
        if conn.open: cursor.close(); conn.close()


def clear_auction_account_password(user_id, auction_id):
    """로컬로 이관 완료된 옥션 계정의 DB 평문 비밀번호를 비웁니다."""
    conn = get_db_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE auction_accounts SET auction_password = '' WHERE user_id = %s AND auction_id = %s",
            (user_id, auction_id),
        )
        conn.commit()
        return True
    except Error as e:
        logging.error(f"DB 평문 비밀번호 정리 중 오류 발생: {e}")
        return False
    finally:
        if conn.open:
            cursor.close()
            conn.close()

def delete_auction_account(account_id, user_id):
    conn = get_db_connection()
    if not conn: return False, "데이터베이스에 연결할 수 없습니다."
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM auction_accounts WHERE id = %s AND user_id = %s", (account_id, user_id))
        conn.commit()
        if cursor.rowcount > 0: return True, "옥션 계정이 삭제되었습니다."
        else: return False, "삭제할 계정을 찾지 못했거나 권한이 없습니다."
    except Error as e:
        logging.error(f"옥션 계정 삭제 중 오류 발생: {e}"); return False, f"오류가 발생했습니다: {e}"
    finally:
        if conn.open: cursor.close(); conn.close()
