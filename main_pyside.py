# main_pyside.py
import os
import sys
import configparser
import logging
import qtawesome as qta
import requests
import subprocess
from packaging.version import parse as parse_version

from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog, QSystemTrayIcon, QMenu
from PySide6.QtCore import QObject, Signal, QThread, Slot, QTimer
from PySide6.QtGui import QCursor, Qt, QIcon, QAction

# --- Local Imports ---
from ui_pyside import AuctionAppUIPySide
from logic import AuctionLogic
from login_ui import LoginWindow
import database as db
import local_credentials as local_cred

# --- Constants ---
# TODO: 자동 업데이트를 위해 본인의 GitHub 저장소 경로로 반드시 수정하세요.
# 예: "MyUserName/MyRepoName"
GITHUB_REPO = "jhjp07024/AuctionManager"
UPDATER_SCRIPT = "updater.py"

# ... (기존 함수들) ...

def resource_path(relpath):
    try: abspath = sys._MEIPASS
    except Exception: abspath = os.path.abspath(".")
    return os.path.join(abspath, relpath)

def ensure_config_file(config_path='config.ini'):
    """단일 .exe 배포 환경에서 실행 폴더에 config.ini가 없으면 복사하고, 버전 필드는 번들 버전으로 동기화합니다."""
    bundled = resource_path(config_path)
    if not os.path.exists(config_path):
        if os.path.exists(bundled) and os.path.abspath(bundled) != os.path.abspath(config_path):
            with open(bundled, 'rb') as src, open(config_path, 'wb') as dst:
                dst.write(src.read())
    elif getattr(sys, 'frozen', False) and os.path.exists(bundled):
        try:
            bundled_cfg = configparser.ConfigParser()
            bundled_cfg.read(bundled, encoding='utf-8')
            bundled_ver = bundled_cfg.get('VERSION', 'current_version', fallback='').strip()
            if bundled_ver:
                local_cfg = configparser.ConfigParser()
                local_cfg.read(config_path, encoding='utf-8')
                local_ver = local_cfg.get('VERSION', 'current_version', fallback='').strip()
                if local_ver != bundled_ver:
                    if not local_cfg.has_section('VERSION'):
                        local_cfg.add_section('VERSION')
                    local_cfg.set('VERSION', 'current_version', bundled_ver)
                    with open(config_path, 'w', encoding='utf-8') as f:
                        local_cfg.write(f)
        except Exception as e:
            logging.warning(f"config.ini 버전 동기화 중 오류 (무시됨): {e}")
    return config_path


def get_app_version(config_path='config.ini'):
    """현재 실행 중인 앱의 실제 버전을 반환합니다 (frozen 환경은 번들된 config.ini 기준)."""
    ver_source = resource_path(config_path) if getattr(sys, 'frozen', False) else config_path
    cfg = configparser.ConfigParser()
    cfg.read(ver_source, encoding='utf-8')
    return cfg.get('VERSION', 'current_version', fallback='0.0.0').strip()

def check_for_updates(current_version_str):
    """GitHub에서 최신 릴리스를 확인하고 업데이트 정보를 반환합니다."""
    try:
        api_url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
        response = requests.get(api_url, timeout=5)
        response.raise_for_status()
        latest_release = response.json()
        
        latest_version_str = latest_release['tag_name'].lstrip('v')
        
        current_version = parse_version(current_version_str)
        latest_version = parse_version(latest_version_str)

        if latest_version > current_version:
            for asset in latest_release.get('assets', []):
                # TODO: 본인의 릴리스 에셋 이름과 일치하는지 확인하세요.
                if asset['name'].endswith('.exe'):
                    return {
                        "version": latest_version_str,
                        "notes": latest_release['body'],
                        "url": asset['browser_download_url']
                    }
            logging.warning("최신 릴리스에 실행 파일(.exe) 에셋이 없습니다.")
            return None
    except requests.exceptions.RequestException as e:
        logging.error(f"GitHub API 요청 실패: {e}")
        return None
    except Exception as e:
        logging.error(f"업데이트 확인 중 예기치 않은 오류: {e}")
        return None
    return None

def run_updater(download_url):
    """업데이터를 실행하고 현재 앱을 종료합니다."""
    download_path = None
    try:
        current_pid = os.getpid()

        # PyInstaller 빌드(.exe) 환경: sys.executable이 앱 자체이므로 새 .exe를 먼저 내려받고 배치 스크립트로 안전하게 교체
        if getattr(sys, 'frozen', False):
            exe_path = sys.executable
            exe_dir = os.path.dirname(exe_path)
            download_path = f"{exe_path}.new"
            old_exe_path = f"{exe_path}.old"
            bat_path = os.path.join(exe_dir, "temp_updater.bat")

            progress = QProgressDialog("새 버전을 다운로드하는 중입니다...", "취소", 0, 100)
            progress.setWindowTitle("업데이트 다운로드")
            progress.setWindowModality(Qt.ApplicationModal)
            progress.setAutoClose(False)
            progress.setAutoReset(False)
            progress.setMinimumDuration(0)
            progress.setValue(0)

            try:
                with requests.get(download_url, stream=True, timeout=30) as response:
                    response.raise_for_status()
                    total_size = int(response.headers.get('content-length', 0))
                    if total_size <= 0:
                        progress.setRange(0, 0)
                    downloaded = 0
                    with open(download_path, 'wb') as f:
                        for chunk in response.iter_content(chunk_size=32768):
                            if progress.wasCanceled():
                                logging.info("사용자가 업데이트 다운로드를 취소했습니다.")
                                break
                            if chunk:
                                f.write(chunk)
                                downloaded += len(chunk)
                                if total_size > 0:
                                    pct = min(100, int(downloaded * 100 / total_size))
                                    progress.setValue(pct)
                                    progress.setLabelText(
                                        f"새 버전을 다운로드하는 중입니다... ({downloaded / (1024 * 1024):.1f} / {total_size / (1024 * 1024):.1f} MB)"
                                    )
                                QApplication.processEvents()
                if progress.wasCanceled():
                    if os.path.exists(download_path):
                        os.remove(download_path)
                    return False
            finally:
                progress.close()

            if not os.path.exists(download_path) or os.path.getsize(download_path) == 0:
                raise ValueError("다운로드된 업데이트 파일이 비어 있습니다.")

            bat_content = (
                "@echo off\n"
                "setlocal\n"
                f"set PID={current_pid}\n"
                f"set \"EXE={exe_path}\"\n"
                f"set \"NEW={download_path}\"\n"
                f"set \"OLD={old_exe_path}\"\n"
                ":waitloop\n"
                "tasklist /FI \"PID eq %PID%\" 2>NUL | find /I \"%PID%\" >NUL\n"
                "if not errorlevel 1 (\n"
                "    timeout /t 1 /nobreak >NUL\n"
                "    goto waitloop\n"
                ")\n"
                "if exist \"%OLD%\" del /F /Q \"%OLD%\"\n"
                "move /Y \"%EXE%\" \"%OLD%\" >NUL\n"
                "if errorlevel 1 goto fail\n"
                "move /Y \"%NEW%\" \"%EXE%\" >NUL\n"
                "if errorlevel 1 (\n"
                "    move /Y \"%OLD%\" \"%EXE%\" >NUL\n"
                "    goto fail\n"
                ")\n"
                "start \"\" \"%EXE%\"\n"
                "goto cleanup\n"
                ":fail\n"
                "if exist \"%NEW%\" del /F /Q \"%NEW%\"\n"
                ":cleanup\n"
                "del /F /Q \"%~f0\" >NUL 2>&1\n"
            )
            # PyInstaller 부모 프로세스의 _PYI_*/_MEIPASS 환경변수가 새 .exe로 상속되면
            # 재실행 시 "Failed to load Python DLL" 오류가 발생하므로 배치 실행 전 제거한다.
            clean_bat_header = (
                "@echo off\n"
                "setlocal\n"
                "set _MEIPASS2=\n"
                "set _PYI_APPLICATION_HOME_DIR=\n"
                "set _PYI_ARCHIVE_FILE=\n"
                "set _PYI_PARENT_PROCESS_LEVEL=\n"
                "set _PYI_SPLASH_IPC=\n"
                "set PYTHONHOME=\n"
                "set PYTHONPATH=\n"
            )
            bat_content = bat_content.replace("@echo off\nsetlocal\n", clean_bat_header, 1)
            with open(bat_path, 'w', encoding='cp949', errors='replace') as bf:
                bf.write(bat_content)

            clean_env = {
                k: v for k, v in os.environ.items()
                if not k.upper().startswith(('_PYI_', '_MEIPASS', 'PYTHON'))
            }
            creation_flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
            subprocess.Popen(['cmd', '/c', bat_path], env=clean_env, creationflags=creation_flags)
            logging.info("업데이트 배치 스크립트를 실행하고 프로그램을 종료합니다.")
            sys.exit(0)
        else:  # 개발 환경
            exe_path = sys.executable  # python.exe
            exe_dir = os.path.dirname(os.path.abspath(__file__))
            updater_to_run = os.path.join(exe_dir, UPDATER_SCRIPT)
            command = [sys.executable, updater_to_run, str(current_pid), download_url, exe_path, exe_dir]
            subprocess.Popen(command)
            logging.info("업데이터를 실행하고 프로그램을 종료합니다.")
            sys.exit(0)

    except Exception as e:
        if download_path and os.path.exists(download_path):
            try:
                os.remove(download_path)
            except OSError as cleanup_err:
                logging.error(f"임시 업데이트 파일 정리 실패: {cleanup_err}")
        logging.error(f"업데이터 실행 실패: {e}")
        QMessageBox.critical(None, "업데이트 오류", f"업데이트를 시작할 수 없습니다: {e}")
        return False

class Worker(QObject):
    finished = Signal()
    def __init__(self, logic_func, *args, **kwargs):
        super().__init__(); self.logic_func = logic_func; self.args = args; self.kwargs = kwargs
    @Slot()
    def run(self):
        try: self.logic_func(*self.args, **self.kwargs)
        except Exception as e: logging.error(f"작업 스레드에서 오류 발생: {e}")
        finally: self.finished.emit()

class QLogSignal(QObject): log_received = Signal(str, int)
class QTextEditHandler(logging.Handler):
    def __init__(self, log_signal): super().__init__(); self.log_signal = log_signal
    def emit(self, record): message = self.format(record); self.log_signal.log_received.emit(message, record.levelno)

def setup_logging(log_signal):
    log_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s', datefmt='%Y-%m-%d %H:%M:%S')
    root_logger = logging.getLogger(); root_logger.setLevel(logging.INFO)
    if root_logger.hasHandlers(): root_logger.handlers.clear()
    file_handler = logging.FileHandler('auction_manager.log', encoding='utf-8'); file_handler.setFormatter(log_formatter); root_logger.addHandler(file_handler)
    console_handler = logging.StreamHandler(); console_handler.setFormatter(log_formatter); root_logger.addHandler(console_handler)
    qt_handler = QTextEditHandler(log_signal); qt_handler.setFormatter(log_formatter); root_logger.addHandler(qt_handler)

def load_config_data(config_path):
    config = configparser.ConfigParser()
    config.read(config_path, encoding='utf-8')
    config_data = {}
    config_data['file_path'] = config.get('SETTINGS', 'temp_file_path', fallback='').strip()
    config_data['loop_interval'] = config.getint('SCHEDULER', 'loop_interval_minutes', fallback=30)
    config_data['div_loop_interval'] = config.getint('SCHEDULER', 'div_loop_interval_minutes', fallback=10)
    browser_options = {
        'headless': config.getboolean('BROWSER', 'headless', fallback=False),
        'width': config.getint('BROWSER', 'window_width', fallback=1920),
        'height': config.getint('BROWSER', 'window_height', fallback=1080),
    }
    chrome_ver_raw = config.get('BROWSER', 'chrome_version_main', fallback='').strip()
    if chrome_ver_raw.isdigit() and int(chrome_ver_raw) > 0:
        browser_options['chrome_version_main'] = int(chrome_ver_raw)
    config_data['browser_options'] = browser_options
    config_data['item_reg_options'] = {
        'end_hour': config.get('ITEM_REG', 'end_hour', fallback='00'),
        'end_min': config.get('ITEM_REG', 'end_min', fallback='00'),
        'shipping_type': config.get('ITEM_REG', 'shipping_type', fallback='2'),
        'shipping_price': config.get('ITEM_REG', 'shipping_price', fallback='3000'),
    }
    config_data['current_theme'] = config.get('THEME', 'current_theme', fallback='light')
    config_data['current_version'] = config.get('VERSION', 'current_version', fallback='1.0.0')
    return config_data

def load_selectors(selectors_path):
    selectors = {}; config = configparser.ConfigParser(); config.read(selectors_path, encoding='utf-8')
    for section in config.sections():
        for key, value in config.items(section): selectors[f"{section.upper()}.{key}"] = value
    return selectors

class MainController(QObject):
    def __init__(self, user_id, session_token, auction_accounts, app_instance, theme):
        super().__init__()
        self.app = app_instance
        self.user_id = user_id
        self.session_token = session_token
        self.auction_accounts_data = auction_accounts

        self.log_signal = QLogSignal()
        setup_logging(self.log_signal)

        # 기존 DB에 남아있던 평문 옥션 비밀번호를 로컬 DPAPI 저장소로 자동 이관 후 DB에서 제거
        migrated_ids = local_cred.migrate_from_db_accounts(self.auction_accounts_data)
        for aid in migrated_ids:
            db.clear_auction_account_password(self.user_id, aid)
        if migrated_ids:
            logging.info(f"{len(migrated_ids)}개 계정의 비밀번호를 로컬 암호화 저장소로 안전하게 이관했습니다.")
        self._local_passwords = local_cred.load_all_passwords()

        self.config_path = ensure_config_file('config.ini')
        self.config = configparser.ConfigParser()

        try:
            config_data = load_config_data(self.config_path)
            self.current_version = config_data['current_version']
            self.config.read(self.config_path, encoding='utf-8')
            selectors_path = 'selectors.ini' if os.path.exists('selectors.ini') else resource_path('selectors.ini')
            selectors = load_selectors(selectors_path)
            if not selectors: raise FileNotFoundError("selectors.ini가 비어 있거나 없습니다.")
        except Exception as e:
            error_msg = f"설정/선택자 파일 읽기 오류: {e}"; QMessageBox.critical(None, '초기화 오류', error_msg); sys.exit(1)

        id_list = [acc['auction_id'] for acc in self.auction_accounts_data]
        self.ui = AuctionAppUIPySide(id_list=id_list)
        
        self.ui.loop_interval_spinbox.setValue(config_data['loop_interval'])
        self.ui.div_loop_interval_spinbox.setValue(config_data['div_loop_interval'])
        self.ui.load_settings_to_ui(config_data['browser_options'], config_data['item_reg_options'])
        self.log_signal.log_received.connect(self.ui.append_log)
        
        self.logic = AuctionLogic(
            ui=self.ui,
            file_path=config_data['file_path'],
            selectors=selectors,
            browser_options=config_data['browser_options'],
            item_reg_options=config_data['item_reg_options'],
        )
        self.current_theme = theme
        self.thread = None
        self.worker = None
        self._apply_theme(self.current_theme)
        self._setup_tray()
        self._connect_signals()

        self.heartbeat_timer = QTimer(self)
        self.heartbeat_timer.timeout.connect(self._check_heartbeat)

        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(self._update_scheduler_status)

        logging.info(f"===== Auction Manager 시작됨 (사용자: {self.user_id}, 버전: {self.current_version}) =====")

    def run(self):
        self.ui.show()
        self.ui.activateWindow()
        self.ui.raise_()
        self.heartbeat_timer.start(30000)
        self.status_timer.start(1000)
        self._check_pending_backup_on_start()

    def _setup_tray(self):
        self.app.setQuitOnLastWindowClosed(False)
        icon_path = 'img/icon.ico' if os.path.exists('img/icon.ico') else resource_path('img/icon.ico')
        tray_icon_obj = QIcon(icon_path) if os.path.exists(icon_path) else qta.icon('fa5s.cogs')
        self.tray_icon = QSystemTrayIcon(tray_icon_obj, self)
        self.tray_icon.setToolTip("Auction Manager")

        self.tray_menu = QMenu(self.ui)
        show_action = QAction("창 열기", self)
        stop_sched_action = QAction("스케줄러 중지", self)
        quit_action = QAction("종료", self)

        show_action.triggered.connect(self._restore_from_tray)
        stop_sched_action.triggered.connect(self._stop_scheduler)
        quit_action.triggered.connect(self.app.quit)

        self.tray_menu.addAction(show_action)
        self.tray_menu.addAction(stop_sched_action)
        self.tray_menu.addSeparator()
        self.tray_menu.addAction(quit_action)

        self.tray_icon.setContextMenu(self.tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _minimize_to_tray(self):
        self.ui.hide()
        self.tray_icon.showMessage(
            "Auction Manager",
            "시스템 트레이로 최소화되었습니다. 트레이 아이콘을 더블클릭하면 다시 열립니다.",
            QSystemTrayIcon.Information,
            2500,
        )

    def _restore_from_tray(self):
        self.ui.showNormal()
        self.ui.activateWindow()
        self.ui.raise_()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self._restore_from_tray()

    def _update_scheduler_status(self):
        status = self.logic.get_scheduler_status()
        if not status.get('running'):
            self.ui.update_scheduler_status("스케줄러 대기 중")
            return
        mode = status.get('mode') or "동작"
        next_run = status.get('next_run_time')
        next_str = next_run.strftime('%H:%M:%S') if next_run else "-"
        rem = status.get('remaining_seconds')
        if rem is not None:
            hrs, rem_sec = divmod(int(rem), 3600)
            mins = rem_sec // 60
            rem_str = f"{hrs}시간 {mins}분"
        else:
            rem_str = "-"
        run_cnt = status.get('run_count', 0)
        self.ui.update_scheduler_status(
            f"{mode} 동작 중 · 다음 실행: {next_str} · 남은 시간: {rem_str} · 누적 {run_cnt}회"
        )

    def _refresh_backup_ui(self):
        _, backup_items = self.logic.get_pending_backup()
        self.ui.set_backup_available(bool(backup_items), len(backup_items))

    def _check_pending_backup_on_start(self):
        backup_uid, backup_items = self.logic.get_pending_backup()
        self.ui.set_backup_available(bool(backup_items), len(backup_items))
        if backup_uid and backup_items:
            reply = QMessageBox.question(
                self.ui,
                "중단 작업 복구",
                f"이전 실행 중 완료되지 않은 작업이 {len(backup_items)}건 남아 있습니다 (계정: {backup_uid}).\n"
                "지금 바로 이어서 재등록하시겠습니까?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply == QMessageBox.Yes:
                self._resume_from_backup()

    def _resume_from_backup(self):
        if not self.logic.validate_price_change():
            return
        backup_uid, backup_items = self.logic.get_pending_backup()
        if not backup_uid or not backup_items:
            self.ui.show_info_message("알림", "복구할 중단 작업 백업이 없습니다.")
            self._refresh_backup_ui()
            return
        password = self._local_passwords.get(backup_uid) or self.ui.inputPassword.get()
        if not password:
            self.ui.show_error_message("비밀번호 필요", f"계정 '{backup_uid}'의 비밀번호를 입력하거나 계정을 다시 등록해주세요.")
            return
        if self._local_passwords.get(backup_uid) != password:
            if local_cred.set_password(backup_uid, password):
                self._local_passwords[backup_uid] = password
        task_params = self._collect_task_params()
        task_params['user_id'] = backup_uid
        task_params['password'] = password
        self._start_task(self.logic.resumeFromBackup, preset_task_params=task_params)

    def _save_settings(self):
        browser_dict, item_reg_dict = self.ui.get_settings_from_ui()
        end_hour = item_reg_dict['end_hour']
        end_min = item_reg_dict['end_min']
        shipping_price = item_reg_dict['shipping_price']
        chrome_ver = browser_dict['chrome_version_main']

        if not (end_hour.isdigit() and 0 <= int(end_hour) <= 23):
            self.ui.show_error_message("설정 오류", "경매 종료 시(Hour)는 00~23 사이 숫자여야 합니다.")
            return
        if not (end_min.isdigit() and 0 <= int(end_min) <= 59):
            self.ui.show_error_message("설정 오류", "경매 종료 분(Min)은 00~59 사이 숫자여야 합니다.")
            return
        if not shipping_price.isdigit():
            self.ui.show_error_message("설정 오류", "배송비는 숫자만 입력해야 합니다.")
            return
        if chrome_ver and (not chrome_ver.isdigit() or int(chrome_ver) <= 0):
            self.ui.show_error_message("설정 오류", "Chrome 버전은 비워두거나 양수 정수로 입력해야 합니다.")
            return

        end_hour_fmt = f"{int(end_hour):02d}"
        end_min_fmt = f"{int(end_min):02d}"

        if not self.config.has_section('BROWSER'):
            self.config.add_section('BROWSER')
        if not self.config.has_section('ITEM_REG'):
            self.config.add_section('ITEM_REG')

        self.config.set('BROWSER', 'headless', 'true' if browser_dict['headless'] else 'false')
        self.config.set('BROWSER', 'chrome_version_main', chrome_ver)
        self.config.set('ITEM_REG', 'end_hour', end_hour_fmt)
        self.config.set('ITEM_REG', 'end_min', end_min_fmt)
        self.config.set('ITEM_REG', 'shipping_type', item_reg_dict['shipping_type'])
        self.config.set('ITEM_REG', 'shipping_price', shipping_price)

        with open(self.config_path, 'w', encoding='utf-8') as cf:
            self.config.write(cf)

        new_browser_opts = {
            'headless': browser_dict['headless'],
            'width': self.config.getint('BROWSER', 'window_width', fallback=1920),
            'height': self.config.getint('BROWSER', 'window_height', fallback=1080),
            'chrome_version_main': int(chrome_ver) if chrome_ver else None,
        }
        new_item_reg_opts = {
            'end_hour': end_hour_fmt,
            'end_min': end_min_fmt,
            'shipping_type': item_reg_dict['shipping_type'],
            'shipping_price': shipping_price,
        }
        self.logic.update_runtime_options(browser_options=new_browser_opts, item_reg_options=new_item_reg_opts)
        logging.info("사용자 설정이 저장 및 반영되었습니다.")
        self.ui.show_info_message("설정 저장", "설정이 저장되어 즉시 반영되었습니다.")

    def _check_heartbeat(self):
        is_valid = db.update_heartbeat(self.user_id, self.session_token)
        if is_valid is False:
            self.heartbeat_timer.stop()
            self.logic.stopScheduler()
            logging.warning("다른 위치에서 로그인되어 현재 세션을 종료합니다.")
            QMessageBox.warning(
                self.ui,
                "중복 로그인 감지",
                "다른 위치에서 로그인되어 현재 프로그램 세션을 종료합니다.",
            )
            self.app.quit()

    def _connect_signals(self):
        self.logic.error_signal.connect(self.ui.show_error_message)
        self.logic.info_signal.connect(self.ui.show_info_message)
        self.logic.scheduler_state_changed.connect(self.ui.set_scheduler_running)
        self.logic.backup_updated.connect(self._refresh_backup_ui)

        self.ui.id_combo.currentTextChanged.connect(self._on_id_selected)
        self.ui.re_reg_button.clicked.connect(lambda: self._start_task(self.logic.reReg, False))
        self.ui.expire_button.clicked.connect(lambda: self._start_task(self.logic.auctionExpire))
        self.ui.repair_button.clicked.connect(lambda: self._start_task(self.logic.repair))
        self.ui.resume_backup_button.clicked.connect(self._resume_from_backup)
        self.ui.save_settings_button.clicked.connect(self._save_settings)
        self.ui.loop_button.clicked.connect(lambda: self._start_scheduler(False))
        self.ui.div_loop_button.clicked.connect(lambda: self._start_scheduler(True))
        self.ui.stop_loop_button.clicked.connect(self._stop_scheduler)
        self.ui.title_bar.theme_button.clicked.connect(self._toggle_theme)
        self.ui.title_bar.tray_button.clicked.connect(self._minimize_to_tray)
        self.ui.title_bar.close_button.clicked.connect(self.app.quit)
        self.ui.add_to_list_button.clicked.connect(self._add_item_to_list)
        self.ui.clear_list_button.clicked.connect(self._clear_list)
        self.ui.add_db_button.clicked.connect(self._add_auction_account_db)
        self.ui.del_db_button.clicked.connect(self._delete_auction_account_db)
        self.ui.change_pw_button.clicked.connect(self._change_password)
        self.app.aboutToQuit.connect(self._on_quit)

    def _on_id_selected(self, selected_id):
        saved_pw = self._local_passwords.get(selected_id)
        if saved_pw:
            self.ui.password_entry.setText(saved_pw)
        else:
            self.ui.password_entry.clear()

    def _on_quit(self):
        logging.info("프로그램 종료 중... 스케줄러 정리 및 로그아웃을 처리합니다.")
        self.logic.stopScheduler()
        self.heartbeat_timer.stop()
        self.status_timer.stop()
        if self.thread is not None:
            try:
                if self.thread.isRunning():
                    self.thread.quit()
                    self.thread.wait(3000)
            except RuntimeError:
                pass
        if hasattr(self, 'tray_icon'):
            self.tray_icon.hide()
        db.logout(self.user_id, self.session_token)

    def _refresh_auction_id_list(self):
        logging.info("옥션 계정 목록을 새로고침합니다.")
        self.auction_accounts_data = db.get_auction_accounts(self.user_id)
        id_list = [acc['auction_id'] for acc in self.auction_accounts_data]
        current_selection = self.ui.id_combo.currentText()
        self.ui.id_combo.clear(); self.ui.id_combo.addItems(["ID를 선택하세요"] + id_list)
        if current_selection in id_list: self.ui.id_combo.setCurrentText(current_selection)
        logging.info(f"UI에 {len(id_list)}개의 계정을 로드했습니다.")

    def _add_item_to_list(self):
        selected_id = self.ui.id_combo.currentText()
        if selected_id == 'ID를 선택하세요': self.ui.show_error_message('경고', '추가할 계정을 선택해주세요.'); return
        items_in_list = [self.ui.ListB.item(i).text() for i in range(self.ui.ListB.count())]
        if selected_id not in items_in_list:
            self.ui.ListB.addItem(selected_id); logging.info(f"'{selected_id}' 계정을 작업 목록에 추가했습니다.")
        else: logging.warning(f"'{selected_id}' 계정은 이미 작업 목록에 있습니다.")

    def _clear_list(self):
        self.ui.ListB.clear(); logging.info("작업 목록을 모두 비웠습니다.")

    def _add_auction_account_db(self):
        auction_id, auction_password = self.ui.get_new_account_info()
        if not auction_id: return
        success, message = db.add_auction_account(self.user_id, auction_id)
        if success:
            if auction_password:
                local_cred.set_password(auction_id, auction_password)
                self._local_passwords[auction_id] = auction_password
            self.ui.show_info_message("성공", message)
            self._refresh_auction_id_list()
        else:
            self.ui.show_error_message("오류", message)

    def _delete_auction_account_db(self):
        selected_auction_id = self.ui.id_combo.currentText()
        if selected_auction_id == "ID를 선택하세요": self.ui.show_error_message("선택 오류", "삭제할 계정을 선택해주세요."); return
        account_to_delete = next((acc for acc in self.auction_accounts_data if acc['auction_id'] == selected_auction_id), None)
        if not account_to_delete: self.ui.show_error_message("오류", "선택된 계정 정보를 찾을 수 없습니다."); return
        account_db_id = account_to_delete['id']
        reply = QMessageBox.question(self.ui, '삭제 확인', f"정말로 '{selected_auction_id}' 계정을 DB에서 영구적으로 삭제하시겠습니까?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            success, message = db.delete_auction_account(account_db_id, self.user_id)
            if success:
                local_cred.delete_password(selected_auction_id)
                self._local_passwords.pop(selected_auction_id, None)
                self.ui.show_info_message("성공", message)
                self._refresh_auction_id_list()
            else:
                self.ui.show_error_message("오류", message)

    def _change_password(self):
        old_pw, new_pw, _ = self.ui.get_password_change_info()
        if not (old_pw and new_pw):
            return

        success, message = db.change_password(self.user_id, old_pw, new_pw)
        if success:
            self.ui.show_info_message("성공", message)
        else:
            self.ui.show_error_message("오류", message)

    def _toggle_theme(self):
        self.current_theme = 'dark' if self.current_theme == 'light' else 'light'
        self._apply_theme(self.current_theme)
        self.config.set('THEME', 'current_theme', self.current_theme)
        with open(self.config_path, 'w', encoding='utf-8') as configfile: self.config.write(configfile)

    def _apply_theme(self, theme_name):
        qss_file = f"{theme_name}_theme.qss"
        qss_path = qss_file if os.path.exists(qss_file) else resource_path(qss_file)
        try:
            with open(qss_path, "r", encoding='utf-8') as f:
                qss = f.read()
                self.app.setStyleSheet(qss)
            
            if theme_name == 'dark':
                title_icon_color, primary_icon_color, secondary_icon_color, danger_icon_color, theme_icon = '#C3CEE3', '#F78C6C', '#C3CEE3', '#FF5370', 'fa5s.sun'
            else: # light
                title_icon_color, primary_icon_color, secondary_icon_color, danger_icon_color, theme_icon = '#555555', '#78c2ad', '#495057', '#dc3545', 'fa5s.moon'

            self.ui.title_bar.icon_label.setPixmap(qta.icon('fa5s.cogs', color=title_icon_color).pixmap(14, 14))
            self.ui.title_bar.tray_button.setIcon(qta.icon('fa5s.compress-arrows-alt', color=title_icon_color))
            self.ui.title_bar.minimize_button.setIcon(qta.icon('fa5s.window-minimize', color=title_icon_color))
            self.ui.title_bar.close_button.setIcon(qta.icon('fa5s.times', color=title_icon_color))
            self.ui.title_bar.theme_button.setIcon(qta.icon(theme_icon, color=title_icon_color))
            
            self.ui.loop_button.setIcon(qta.icon('fa5s.play', color=primary_icon_color, color_off=primary_icon_color))
            self.ui.div_loop_button.setIcon(qta.icon('fa5s.play-circle', color=primary_icon_color, color_off=primary_icon_color))
            self.ui.save_settings_button.setIcon(qta.icon('fa5s.save', color=primary_icon_color, color_off=primary_icon_color))
            self.ui.stop_loop_button.setIcon(qta.icon('fa5s.stop-circle', color=danger_icon_color, color_off=danger_icon_color))

            self.ui.re_reg_button.setIcon(qta.icon('fa5s.redo-alt', color=secondary_icon_color, color_off=secondary_icon_color))
            self.ui.expire_button.setIcon(qta.icon('fa5s.calendar-times', color=secondary_icon_color, color_off=secondary_icon_color))
            self.ui.repair_button.setIcon(qta.icon('fa5s.tools', color=secondary_icon_color, color_off=secondary_icon_color))
            self.ui.resume_backup_button.setIcon(qta.icon('fa5s.history', color=secondary_icon_color, color_off=secondary_icon_color))
            self.ui.add_to_list_button.setIcon(qta.icon('fa5s.plus-square', color=secondary_icon_color, color_off=secondary_icon_color))
            self.ui.clear_list_button.setIcon(qta.icon('fa5s.trash-alt', color=secondary_icon_color, color_off=secondary_icon_color))
            self.ui.add_db_button.setIcon(qta.icon('fa5s.database', color=secondary_icon_color, color_off=secondary_icon_color))
            self.ui.del_db_button.setIcon(qta.icon('fa5s.minus-circle', color=secondary_icon_color, color_off=secondary_icon_color))
            self.ui.change_pw_button.setIcon(qta.icon('fa5s.key', color=secondary_icon_color, color_off=secondary_icon_color))

            logging.info(f"{theme_name} 테마가 적용되었습니다.")
        except FileNotFoundError: logging.error(f"{qss_file}을 찾을 수 없습니다.")

    def _collect_task_params(self):
        """백그라운드 스레드가 Qt 위젯에 직접 접근하지 않도록 메인 스레드에서 입력값 스냅샷을 생성합니다."""
        return {
            'user_id': self.ui.inputID.get(),
            'password': self.ui.inputPassword.get(),
            'error_date': self.ui.inputErrorDate.get().strip(),
            'price_change_str': self.ui.inputChangePrice.get().strip(),
            'period': self.ui.period_radio.get(),
        }

    def _start_scheduler(self, div_loop=False):
        if not self.logic.validate_price_change():
            return
        account_ids = [self.ui.ListB.item(i).text() for i in range(self.ui.ListB.count())]
        if not account_ids:
            self.ui.show_error_message("경고", "작업 대상 계정을 먼저 목록에 추가해주세요.")
            return

        fallback_pw = self.ui.inputPassword.get()
        selected_id = self.ui.inputID.get()
        if selected_id and selected_id != 'ID를 선택하세요' and fallback_pw:
            if self._local_passwords.get(selected_id) != fallback_pw:
                if local_cred.set_password(selected_id, fallback_pw):
                    self._local_passwords[selected_id] = fallback_pw

        accounts = [
            {'auction_id': aid, 'auction_password': self._local_passwords.get(aid) or fallback_pw}
            for aid in account_ids
        ]
        task_params = self._collect_task_params()
        if div_loop:
            interval = self.ui.get_div_loop_interval()
            self.logic.divLoopStart(interval=interval, accounts=accounts, task_params=task_params)
        else:
            interval = self.ui.get_loop_interval()
            self.logic.loopStart(interval=interval, accounts=accounts, task_params=task_params)

    def _stop_scheduler(self):
        self.logic.stopScheduler()

    def _start_task(self, logic_func, *args, preset_task_params=None, **kwargs):
        if not self.logic.validate_price_change():
            return

        task_params = preset_task_params if preset_task_params is not None else self._collect_task_params()
        if not task_params['user_id'] or task_params['user_id'] == 'ID를 선택하세요':
            self.ui.show_error_message("선택 오류", "작업할 옥션 계정을 선택해주세요.")
            return
        if task_params['password'] and self._local_passwords.get(task_params['user_id']) != task_params['password']:
            if local_cred.set_password(task_params['user_id'], task_params['password']):
                self._local_passwords[task_params['user_id']] = task_params['password']
        kwargs['task_params'] = task_params

        self.ui.set_controls_enabled(False)
        self.app.setOverrideCursor(QCursor(Qt.WaitCursor))
        self.thread = QThread()
        self.worker = Worker(logic_func, *args, **kwargs)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(self._task_finished)
        self.thread.start()

    @Slot()
    def _task_finished(self):
        self.ui.set_controls_enabled(True)
        if self.logic.get_scheduler_status().get('running'):
            self.ui.set_scheduler_running(True)
        self.app.restoreOverrideCursor()
        self._refresh_backup_ui()
        if self.worker is not None:
            self.worker.deleteLater()
            self.worker = None
        if self.thread is not None:
            self.thread.quit()
            self.thread.wait()
            self.thread.deleteLater()
            self.thread = None

class MainApplication:
    def __init__(self):
        self.app = QApplication(sys.argv)
        self.login_window = LoginWindow()
        self.main_controller = None
        self.login_window.login_button.clicked.connect(self.handle_login)
        self.login_window.signup_button.clicked.connect(self.handle_signup)

    def run(self):
        # --- 업데이트 확인 로직 ---
        # PyInstaller로 빌드된 .exe 파일에서 실행될 때만 업데이트 확인
        ensure_config_file('config.ini')
        if getattr(sys, 'frozen', False):
            try:
                current_version = get_app_version('config.ini')
                
                update_info = check_for_updates(current_version)
                if update_info:
                    reply = QMessageBox.question(
                        None, '업데이트 알림',
                        f"새로운 버전 {update_info['version']}이(가) 있습니다. 지금 업데이트하시겠습니까?\n\n"
                        f"릴리스 노트:\n{update_info['notes']}",
                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No
                    )
                    if reply == QMessageBox.Yes:
                        if run_updater(update_info['url']) is not False:
                            return # 업데이터가 앱을 재시작하므로 여기서 종료
            except Exception as e:
                logging.error(f"업데이트 확인 중 오류 발생: {e}")
                QMessageBox.warning(None, "업데이트 확인 오류", f"업데이트를 확인하는 중 문제가 발생했습니다: {e}")
        # --- 업데이트 확인 로직 끝 ---

        self.login_window.show()
        sys.exit(self.app.exec())

    def handle_login(self):
        username, password = self.login_window.get_credentials()
        if not username or not password:
            self.login_window.show_error("아이디와 비밀번호를 모두 입력해주세요.")
            return
        
        config = configparser.ConfigParser()
        config.read('config.ini', encoding='utf-8')
        current_theme = config.get('THEME', 'current_theme', fallback='light')

        user_id, session_token, status, message = db.login(username, password, force=False)
        if status == 'ACTIVE_SESSION':
            reply = QMessageBox.question(
                self.login_window,
                "중복 로그인 확인",
                "다른 곳에서 이미 실행 중이거나 이전 세션이 비정상 종료되었습니다.\n"
                "기존 세션을 종료하고 로그인하시겠습니까?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply == QMessageBox.Yes:
                user_id, session_token, status, message = db.login(username, password, force=True)
            else:
                return

        if status == 'OK' and user_id:
            self.login_window.close()
            auction_accounts = db.get_auction_accounts(user_id)
            self.main_controller = MainController(
                user_id=user_id,
                session_token=session_token,
                auction_accounts=auction_accounts,
                app_instance=self.app,
                theme=current_theme,
            )
            self.main_controller.run()
        else:
            self.login_window.show_error(message)

    def handle_signup(self):
        username, password = self.login_window.get_credentials()
        if not username or not password:
            self.login_window.show_error("아이디와 비밀번호를 모두 입력해주세요.")
            return
        success, message = db.sign_up(username, password)
        if success:
            self.login_window.show_message_popup("회원가입 성공", message, is_error=False)
        else:
            self.login_window.show_error(message)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
    # GUI 시작 전에 기본 로거 설정
    if not os.path.exists('auction_manager.log'):
        with open('auction_manager.log', 'w') as f:
            pass # 로그 파일 생성
            
    main_app = MainApplication()
    main_app.run()
