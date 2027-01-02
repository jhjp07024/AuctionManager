# logic.py

import json
import logging
import os
import re
import tempfile
import time
from datetime import datetime

import undetected_chromedriver as uc
from apscheduler.schedulers.background import BackgroundScheduler
from PySide6.QtCore import QObject, Signal
from selenium.common.exceptions import (
    NoSuchElementException,
    StaleElementReferenceException,
    TimeoutException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select
from selenium.webdriver.support.wait import WebDriverWait


class AuctionLogic(QObject):
    error_signal = Signal(str, str)
    info_signal = Signal(str, str)
    scheduler_state_changed = Signal(bool)
    backup_updated = Signal()

    def __init__(self, ui, file_path, selectors, browser_options, item_reg_options=None):
        super().__init__()
        self.ui = ui
        self.itemList = []
        self.filePath = self._resolve_file_path(file_path)
        self.selectors = selectors
        self.browser_options = browser_options
        default_item_reg_options = {
            'end_hour': '00',
            'end_min': '00',
            'shipping_type': '2',
            'shipping_price': '3000',
        }
        if item_reg_options:
            default_item_reg_options.update(item_reg_options)
        self.item_reg_options = default_item_reg_options
        self.loopStartDay = None
        self._scheduler_mode = None
        self._scheduler_run_count = 0
        self.sched = BackgroundScheduler(daemon=True)

    def update_runtime_options(self, browser_options=None, item_reg_options=None):
        """앱 재시작 없이 브라우저 및 재등록 옵션을 동적으로 갱신합니다."""
        if browser_options is not None:
            if isinstance(self.browser_options, dict):
                self.browser_options.update(browser_options)
            else:
                self.browser_options = dict(browser_options)
            logging.info("브라우저 런타임 옵션이 갱신되었습니다.")
        if item_reg_options is not None:
            self.item_reg_options.update(item_reg_options)
            logging.info("재등록 런타임 옵션이 갱신되었습니다.")

    @staticmethod
    def _resolve_file_path(file_path):
        fallback_path = os.path.join(tempfile.gettempdir(), 'auction_item_list.txt')
        if not file_path or not str(file_path).strip():
            return fallback_path
        parent_dir = os.path.dirname(os.path.abspath(file_path))
        if not os.path.isdir(parent_dir):
            logging.warning(
                f"임시 파일 경로 '{file_path}'의 상위 디렉터리가 존재하지 않아 기본 임시 경로({fallback_path})로 대체합니다."
            )
            return fallback_path
        return file_path

    def _get_by_value(self, key, **kwargs):
        raw_selector = self.selectors.get(key)
        if not raw_selector:
            raise ValueError(f"'{key}'에 해당하는 선택자를 selectors.ini 파일에서 찾을 수 없습니다.")
        selector_str = raw_selector.format(**kwargs)
        sel_type, sel_value = selector_str.split(':', 1)
        if sel_type == 'css':
            return (By.CSS_SELECTOR, sel_value)
        elif sel_type == 'xpath':
            return (By.XPATH, sel_value)
        elif sel_type == 'id':
            return (By.ID, sel_value)
        else:
            raise ValueError(f"지원하지 않는 선택자 타입: {sel_type}")

    def _wait_until(self, wait, condition, key, **kwargs):
        by, value = self._get_by_value(key, **kwargs)
        return wait.until(condition((by, value)))

    def _wait_and_find_elements(self, wait, key, **kwargs):
        by, value = self._get_by_value(key, **kwargs)
        try:
            return wait.until(EC.presence_of_all_elements_located((by, value)))
        except TimeoutException:
            return []

    @staticmethod
    def _safe_quit_driver(driver):
        if driver is None:
            return
        try:
            driver.quit()
            logging.info("WebDriver를 정상적으로 종료했습니다.")
        except Exception as e:
            logging.error(f"WebDriver 종료 중 예외 발생 (무시됨): {e}")

    def validate_price_change(self):
        """가격 변경액 입력값의 유효성을 검사합니다."""
        price_change_str = self.ui.inputChangePrice.get()
        if price_change_str:
            try:
                int(price_change_str)
            except ValueError:
                self.error_signal.emit("입력 오류", "가격 변경액은 숫자만 입력해야 합니다.")
                logging.error(f"잘못된 가격 변경액 입력: {price_change_str}")
                return False
        return True

    def loopStart(self, interval=None, accounts=None, task_params=None):
        if interval is None:
            interval = self.ui.get_loop_interval()
        account_list = list(accounts) if accounts is not None else []
        base_task_params = (
            dict(task_params)
            if task_params is not None
            else {
                'price_change_str': self.ui.inputChangePrice.get(),
                'period': self.ui.period_radio.get(),
            }
        )
        logging.info(f"===== '연속 동작' 스케줄링 시작 요청 (간격: {interval}분) =====")
        self.loopStartDay = datetime.now()
        self._scheduler_mode = '연속'
        self._scheduler_run_count = 0
        if self.sched.running:
            self.sched.shutdown(wait=False)
            logging.warning("기존 스케줄러를 종료합니다.")
        self.sched = BackgroundScheduler(daemon=True)
        self.sched.add_job(
            self.loopJob,
            'interval',
            minutes=interval,
            id='loop_job',
            next_run_time=datetime.now(),
            max_instances=1,
            coalesce=True,
            args=[account_list, base_task_params],
        )
        self.sched.start()
        self.scheduler_state_changed.emit(True)
        logging.info(f"스케줄러 시작됨: {interval}분 간격으로 '연속 동작' 작업을 반복합니다.")
        self.info_signal.emit("스케줄러 시작", f"연속 동작 스케줄러가 시작되었습니다.\n({interval}분 간격 반복)")

    def divLoopStart(self, interval=None, accounts=None, task_params=None):
        if interval is None:
            interval = self.ui.get_div_loop_interval()
        account_list = list(accounts) if accounts is not None else []
        base_task_params = (
            dict(task_params)
            if task_params is not None
            else {
                'price_change_str': self.ui.inputChangePrice.get(),
                'period': self.ui.period_radio.get(),
            }
        )
        logging.info(f"===== '분할 동작' 스케줄링 시작 요청 (간격: {interval}분) =====")
        self.loopStartDay = datetime.now()
        self._scheduler_mode = '분할'
        self._scheduler_run_count = 0
        if self.sched.running:
            self.sched.shutdown(wait=False)
            logging.warning("기존 스케줄러를 종료합니다.")
        self.sched = BackgroundScheduler(daemon=True)
        self.sched.add_job(
            self.divLoopJob,
            'interval',
            minutes=interval,
            id='div_loop_job',
            next_run_time=datetime.now(),
            max_instances=1,
            coalesce=True,
            args=[account_list, base_task_params],
        )
        self.sched.start()
        self.scheduler_state_changed.emit(True)
        logging.info(f"스케줄러 시작됨: {interval}분 간격으로 '분할 동작' 작업을 반복합니다.")
        self.info_signal.emit("스케줄러 시작", f"분할 동작 스케줄러가 시작되었습니다.\n({interval}분 간격 반복)")

    def stopScheduler(self):
        if self.sched and self.sched.running:
            self.sched.shutdown(wait=False)
            self._scheduler_mode = None
            self.scheduler_state_changed.emit(False)
            logging.info("스케줄러가 중지되었습니다.")
        else:
            self._scheduler_mode = None

    def get_scheduler_status(self):
        running = bool(self.sched and self.sched.running)
        next_run_time = None
        remaining_seconds = None
        if running:
            try:
                jobs = self.sched.get_jobs()
                if jobs:
                    next_run_time = jobs[0].next_run_time
            except Exception:
                next_run_time = None
            if self.loopStartDay is not None:
                elapsed = (datetime.now() - self.loopStartDay).total_seconds()
                remaining_seconds = max(0, int(86400 - elapsed))
        return {
            'running': running,
            'mode': self._scheduler_mode if running else None,
            'next_run_time': next_run_time,
            'remaining_seconds': remaining_seconds,
            'run_count': self._scheduler_run_count,
        }

    def divLoopJob(self, accounts=None, task_params=None):
        diff = datetime.now() - self.loopStartDay
        if diff.days > 0:
            if self.sched.running:
                self.sched.shutdown(wait=False)
            self._scheduler_mode = None
            self.scheduler_state_changed.emit(False)
            logging.warning("작업 시작일로부터 24시간이 경과하여 스케줄러를 영구적으로 중지합니다.")
            self.info_signal.emit("스케줄러 종료", "24시간이 경과하여 분할 동작 스케줄러가 자동으로 종료되었습니다.")
            return
        if not accounts:
            logging.warning("작업 대상 계정이 없어 분할 동작을 건너뜁니다.")
            return
        self._scheduler_run_count += 1
        base_params = dict(task_params) if task_params is not None else {}
        for account in accounts:
            job_params = dict(base_params)
            job_params['user_id'] = account.get('auction_id', '')
            job_params['password'] = account.get('auction_password', '')
            self.reReg(div_loop=True, task_params=job_params)

    def loopJob(self, accounts=None, task_params=None):
        diff = datetime.now() - self.loopStartDay
        if diff.days > 0:
            if self.sched.running:
                self.sched.shutdown(wait=False)
            self._scheduler_mode = None
            self.scheduler_state_changed.emit(False)
            logging.warning("작업 시작일로부터 24시간이 경과하여 스케줄러를 영구적으로 중지합니다.")
            self.info_signal.emit("스케줄러 종료", "24시간이 경과하여 연속 동작 스케줄러가 자동으로 종료되었습니다.")
            return
        if not accounts:
            logging.warning("작업 대상 계정이 없어 연속 동작을 건너뜁니다.")
            return
        self._scheduler_run_count += 1
        base_params = dict(task_params) if task_params is not None else {}
        for account in accounts:
            job_params = dict(base_params)
            job_params['user_id'] = account.get('auction_id', '')
            job_params['password'] = account.get('auction_password', '')
            self.reReg(div_loop=False, task_params=job_params)

    def _initialize_driver(self):
        """
        undetected_chromedriver를 사용하여 봇 탐지를 우회하는 WebDriver를 초기화합니다.
        """
        try:
            logging.info("Undetected WebDriver 초기화를 시작합니다...")
            options = uc.ChromeOptions()
            options.add_argument('--disable-popup-blocking')

            if self.browser_options['headless']:
                options.add_argument('--headless')
                options.add_argument(f"--window-size={self.browser_options['width']},{self.browser_options['height']}")
                options.add_argument("--disable-gpu")
            else:
                options.add_argument('--start-maximized')

            chrome_kwargs = {'options': options, 'use_subprocess': True}
            chrome_version_main = self.browser_options.get('chrome_version_main')
            if (
                not isinstance(chrome_version_main, bool)
                and isinstance(chrome_version_main, int)
                and chrome_version_main > 0
            ):
                chrome_kwargs['version_main'] = chrome_version_main

            driver = uc.Chrome(**chrome_kwargs)

            # 소멸자(destructor)를 덮어써서 가비지 컬렉션 시 quit()이 중복 호출되는 것을 방지
            def do_nothing():
                pass

            driver.__del__ = do_nothing

            logging.info("Undetected WebDriver가 성공적으로 초기화되었습니다.")
            return driver
        except Exception as e:
            logging.error(f"WebDriver 초기화 실패: {e}")
            self.error_signal.emit("WebDriver 오류", f"WebDriver를 시작하는 중 오류가 발생했습니다.\n\n{e}")
            return None

    def _login_and_navigate(self, driver, user_id, password):
        wait = WebDriverWait(driver, 15)
        try:
            driver.get('https://signin.auction.co.kr/Authenticate/MobileLogin.aspx')
            self._wait_until(wait, EC.presence_of_element_located, 'LOGIN.id_input').send_keys(user_id)
            self._wait_until(wait, EC.presence_of_element_located, 'LOGIN.password_input').send_keys(password)
            self._wait_until(wait, EC.element_to_be_clickable, 'LOGIN.login_button').click()

            # 로그인 완료(signin 페이지 이탈) 대기
            wait.until(lambda d: 'signin.auction.co.kr' not in d.current_url.lower())
            logging.info(f"계정 [{user_id}] 로그인 리다이렉트 완료: {driver.current_url}")

            # sell_plus_link가 존재하면 클릭하고, 페이지 구조 변경 등으로 없으면 바로 판매관리로 이동
            try:
                short_wait = WebDriverWait(driver, 3)
                self._wait_until(short_wait, EC.element_to_be_clickable, 'NAVIGATION.sell_plus_link').click()
            except TimeoutException:
                logging.info("sell_plus_link 미노출 — 판매관리 페이지로 직접 이동합니다.")

            driver.get('http://sell3.auction.co.kr/SellBasic/SellbasicDefault.aspx')
            main_handle = driver.window_handles[0]
            for handle in list(driver.window_handles[1:]):
                driver.switch_to.window(handle)
                driver.close()
            driver.switch_to.window(main_handle)

            iframe1 = self._wait_until(wait, EC.presence_of_element_located, 'NAVIGATION.main_iframe')
            driver.switch_to.frame(iframe1)
            iframe2 = self._wait_until(wait, EC.presence_of_element_located, 'NAVIGATION.item_list_iframe')
            driver.switch_to.frame(iframe2)
            return wait
        except TimeoutException as e:
            current_url = ""
            try:
                current_url = driver.current_url
            except Exception:
                pass
            error_msg = f"로그인 중 페이지 로딩 시간이 초과되었습니다.\n계정({user_id}) 정보를 확인해주세요."
            logging.error(f"계정 [{user_id}] 로그인 실패 (현재 URL: {current_url}): {e}")
            self.error_signal.emit("로그인 오류", error_msg)
            return None

    @staticmethod
    def _extract_item_no(href, func_name):
        if not href:
            return None
        match = re.search(rf"{re.escape(func_name)}\(\s*'([^']+)'", str(href))
        return match.group(1).strip() if match else None

    @staticmethod
    def _extract_date(text):
        if not text:
            return ""
        match = re.search(r"\d{4}-\d{2}-\d{2}", str(text))
        return match.group(0) if match else ""

    def _go_to_next_page(self, driver, wait, current_rows):
        """다음 페이지 버튼을 클릭하고 이전 페이지 DOM이 실제로 교체(stale)될 때까지 대기합니다."""
        try:
            next_btn = self._wait_until(wait, EC.element_to_be_clickable, 'ITEM_LIST.next_page_button')
        except (TimeoutException, NoSuchElementException):
            return False

        anchor_row = current_rows[0] if current_rows else None
        next_btn.click()

        if anchor_row is not None:
            try:
                WebDriverWait(driver, 10).until(EC.staleness_of(anchor_row))
            except TimeoutException:
                logging.warning("다음 페이지 클릭 후 목록 갱신이 감지되지 않아 수집을 종료합니다.")
                return False
        else:
            time.sleep(1.5)

        # 새 페이지 행이 렌더링될 때까지 대기
        self._wait_and_find_elements(wait, 'ITEM_LIST.item_rows')
        return True

    def reReg(self, div_loop=False, task_params=None):
        if task_params is not None:
            user_id = task_params.get('user_id', '')
            password = task_params.get('password', '')
            price_change_str = task_params.get('price_change_str', '')
            period = task_params.get('period')
        else:
            user_id = self.ui.inputID.get()
            password = self.ui.inputPassword.get()
            price_change_str = self.ui.inputChangePrice.get()
            period = self.ui.period_radio.get()

        logging.info(f"--- 계정 [{user_id}] 재등록 작업 시작 (분할: {div_loop}) ---")
        self.itemList.clear()
        driver = self._initialize_driver()
        if not driver:
            return

        try:
            wait = self._login_and_navigate(driver, user_id, password)
            if not wait:
                return

            page_count = 1
            max_pages = 10000
            max_stale_retries = 3
            stale_retries = 0
            total_rows_scanned = 0

            while page_count <= max_pages:
                logging.info(f"페이지 {page_count}에서 아이템 수집 중...")
                try:
                    item_rows = self._wait_and_find_elements(wait, 'ITEM_LIST.item_rows')
                    if not item_rows:
                        logging.info("페이지에 아이템이 없습니다. 수집을 종료합니다.")
                        break

                    total_rows_scanned += len(item_rows)
                    added_on_page = 0
                    for item_row in item_rows:
                        try:
                            bidding_status_elem = item_row.find_element(By.CSS_SELECTOR, "td.situation > strong")
                            if bidding_status_elem.text.strip() == "[경매] 입찰중":
                                try:
                                    stop_selling_link = item_row.find_element(
                                        By.XPATH, ".//a[contains(@href, 'StopSellingAuction')]"
                                    )
                                except NoSuchElementException:
                                    stop_selling_link = item_row.find_element(By.XPATH, ".//td[4]/div/a[1]")
                                item_no = self._extract_item_no(
                                    stop_selling_link.get_attribute('href'), 'StopSellingAuction'
                                )
                                if item_no and item_no not in self.itemList:
                                    self.itemList.append(item_no)
                                    added_on_page += 1
                                    logging.info(f"  > 아이템 추가: {item_no}")
                        except NoSuchElementException:
                            logging.warning("아이템 행의 구조가 예상과 다릅니다. 해당 행을 건너뜁니다.")
                            continue

                    logging.info(
                        f"페이지 {page_count} 스캔 완료 (전체 {len(item_rows)}행 중 {added_on_page}건 추가, 누적 {len(self.itemList)}건)"
                    )
                    stale_retries = 0

                    if div_loop and (len(self.itemList) >= 10):
                        logging.info("분할 동작: 아이템 10개 수집 완료.")
                        break

                    if not self._go_to_next_page(driver, wait, item_rows):
                        logging.info("더 이상 페이지가 없습니다. 수집을 종료합니다.")
                        break
                    page_count += 1

                except StaleElementReferenceException:
                    stale_retries += 1
                    if stale_retries > max_stale_retries:
                        logging.error(
                            f"페이지 {page_count}에서 Stale 에러가 {max_stale_retries}회 초과 발생하여 수집을 중단합니다."
                        )
                        break
                    logging.warning(
                        f"Stale 에러 발생 ({stale_retries}/{max_stale_retries}), 현재 페이지 아이템 수집을 재시도합니다."
                    )
                    time.sleep(1)
                    continue
                except (NoSuchElementException, TimeoutException) as e:
                    logging.error(f"페이지 처리 중 예상치 못한 오류 발생: {e}. 수집을 종료합니다.")
                    break

            logging.info(
                f"===== 목록 수집 완료 [{user_id}] : 총 {page_count}페이지 / {total_rows_scanned}행 검사 → 총 {len(self.itemList)}개 수집 ====="
            )

            if self.itemList:
                logging.info(f"총 {len(self.itemList)}개 아이템 취소/재등록 시작.")
                self.auctionCancel(driver, user_id=user_id)
                if self.itemList:
                    time.sleep(2)
                    self.itemReg(driver, price_change_str=price_change_str, period=period, user_id=user_id)
                else:
                    logging.warning(f"계정 [{user_id}] 취소 성공 아이템이 없어 재등록을 건너뜁니다.")
            else:
                logging.info(f"계정 [{user_id}]에 재등록할 아이템이 없습니다.")
        finally:
            self._safe_quit_driver(driver)

    def _collect_and_reregister_by_status(
        self, task_name, expected_status, link_selector_key, link_type_flag, empty_msg, task_params=None
    ):
        if task_params is not None:
            user_id = task_params.get('user_id', '')
            password = task_params.get('password', '')
            error_date = task_params.get('error_date', '')
            price_change_str = task_params.get('price_change_str', '')
            period = task_params.get('period')
        else:
            user_id = self.ui.inputID.get()
            password = self.ui.inputPassword.get()
            error_date = self.ui.inputErrorDate.get()
            price_change_str = self.ui.inputChangePrice.get()
            period = self.ui.period_radio.get()

        if not error_date:
            self.error_signal.emit('오류', '오류 발생일을 입력해주세요.')
            return

        logging.info(f"--- 계정 [{user_id}] {task_name} 작업 시작 (대상: {error_date}) ---")
        self.itemList.clear()
        driver = self._initialize_driver()
        if not driver:
            return

        try:
            wait = self._login_and_navigate(driver, user_id, password)
            if not wait:
                return

            page_count = 1
            max_pages = 10000
            max_stale_retries = 3
            stale_retries = 0
            total_rows_scanned = 0

            while page_count <= max_pages:
                try:
                    item_rows = self._wait_and_find_elements(wait, 'ITEM_LIST.item_rows')
                    if not item_rows:
                        logging.info("페이지에 아이템이 없습니다. 수집을 종료합니다.")
                        break

                    total_rows_scanned += len(item_rows)
                    added_on_page = 0
                    all_page_dates = []
                    for item_row in item_rows:
                        try:
                            bidding_status_elem = item_row.find_element(By.CSS_SELECTOR, "td.situation > strong")
                            expire_date_elem = item_row.find_element(By.CSS_SELECTOR, "td:nth-child(6)")
                            status_text = bidding_status_elem.text.strip()
                            expire_date_str = self._extract_date(
                                expire_date_elem.text.strip() or expire_date_elem.get_attribute('innerHTML')
                            )
                            if expire_date_str:
                                all_page_dates.append(expire_date_str)

                            if status_text == expected_status and expire_date_str == error_date:
                                try:
                                    link_elem = item_row.find_element(
                                        By.XPATH, ".//a[contains(@href, 'showRegistAgain')]"
                                    )
                                except NoSuchElementException:
                                    link_elem = item_row.find_element(By.XPATH, ".//td[4]/div/a[1]")
                                item_no = self._extract_item_no(
                                    link_elem.get_attribute('href'), 'showRegistAgain'
                                )
                                if item_no and item_no not in self.itemList:
                                    self.itemList.append(item_no)
                                    added_on_page += 1
                                    logging.info(f"  > {task_name} 아이템 추가: {item_no}")
                        except NoSuchElementException:
                            logging.warning("아이템 행의 구조가 예상과 다릅니다. 해당 행을 건너뜁니다.")
                            continue

                    logging.info(
                        f"페이지 {page_count} 스캔 완료 (전체 {len(item_rows)}행 중 {added_on_page}건 추가, 누적 {len(self.itemList)}건)"
                    )
                    stale_retries = 0

                    # 목록은 날짜 역순(최신→과거)이므로, 현재 페이지에서 대상일(error_date)보다 이전 날짜가 등장하면
                    # 현재 페이지의 대상 상품은 모두 수집한 뒤 즉시 검색을 종료한다.
                    if all_page_dates and min(all_page_dates) < error_date:
                        logging.info(
                            f"대상일({error_date}) 이전 날짜({min(all_page_dates)})에 도달하여 검색을 종료합니다."
                        )
                        break

                    if not self._go_to_next_page(driver, wait, item_rows):
                        logging.info("더 이상 페이지가 없습니다.")
                        break
                    page_count += 1

                except StaleElementReferenceException:
                    stale_retries += 1
                    if stale_retries > max_stale_retries:
                        logging.error(
                            f"페이지 {page_count}에서 Stale 에러가 {max_stale_retries}회 초과 발생하여 수집을 중단합니다."
                        )
                        break
                    logging.warning(
                        f"Stale 에러 발생 ({stale_retries}/{max_stale_retries}), 현재 페이지 아이템 수집을 재시도합니다."
                    )
                    time.sleep(1)
                    continue
                except (NoSuchElementException, TimeoutException) as e:
                    logging.error(f"페이지 처리 중 오류 발생: {e}. 수집을 종료합니다.")
                    break

            logging.info(
                f"===== {task_name} 목록 수집 완료 [{user_id}] : 총 {page_count}페이지 / {total_rows_scanned}행 검사 → 총 {len(self.itemList)}개 수집 ====="
            )

            if self.itemList:
                logging.info(f"총 {len(self.itemList)}개 {task_name} 아이템 재등록 시작.")
                self.itemNoExclude(driver, user_id=user_id)
                time.sleep(2)
                self.itemReg(driver, price_change_str=price_change_str, period=period, user_id=user_id)
            else:
                logging.info(empty_msg)
                self.info_signal.emit("알림", f"계정 [{user_id}]에 {empty_msg}")
        finally:
            self._safe_quit_driver(driver)

    def auctionExpire(self, task_params=None):
        self._collect_and_reregister_by_status(
            task_name="경매만료",
            expected_status="[경매] 판매기간만료",
            link_selector_key='ITEM_LIST.re_register_c_link',
            link_type_flag='C',
            empty_msg="해당 날짜에 만료된 아이템이 없습니다.",
            task_params=task_params,
        )

    def repair(self, task_params=None):
        self._collect_and_reregister_by_status(
            task_name="에러복구",
            expected_status="[경매] 판매취소",
            link_selector_key='ITEM_LIST.re_register_f_link',
            link_type_flag='F',
            empty_msg="해당 날짜에 취소된 아이템이 없습니다.",
            task_params=task_params,
        )

    def get_pending_backup(self):
        if not os.path.isfile(self.filePath):
            return None, []
        try:
            with open(self.filePath, mode='r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict):
                for uid, items in data.items():
                    if isinstance(items, list) and len(items) > 0:
                        return uid, list(items)
        except Exception as e:
            logging.error(f"백업 파일({self.filePath}) 읽기 오류: {e}")
        return None, []

    def clear_pending_backup(self):
        if os.path.isfile(self.filePath):
            try:
                os.remove(self.filePath)
                logging.info(f"{self.filePath} 임시 파일을 삭제했습니다.")
                self.backup_updated.emit()
            except Exception as e:
                logging.error(f"{self.filePath} 임시 파일 삭제 중 오류 발생: {e}")

    def resumeFromBackup(self, task_params=None):
        backup_uid, backup_items = self.get_pending_backup()
        if not backup_items:
            logging.info("복구할 대기 중인 백업 항목이 없습니다.")
            self.info_signal.emit("알림", "복구할 대기 중인 백업 항목이 없습니다.")
            return

        if task_params is not None:
            user_id = task_params.get('user_id') or backup_uid or ''
            password = task_params.get('password', '')
            price_change_str = task_params.get('price_change_str', '')
            period = task_params.get('period')
        else:
            user_id = backup_uid or self.ui.inputID.get()
            password = self.ui.inputPassword.get()
            price_change_str = self.ui.inputChangePrice.get()
            period = self.ui.period_radio.get()

        logging.info(f"--- 계정 [{user_id}] 백업 이어서 복구 시작 (대상: {len(backup_items)}건) ---")
        self.itemList = list(backup_items)
        driver = self._initialize_driver()
        if not driver:
            return

        try:
            wait = self._login_and_navigate(driver, user_id, password)
            if not wait:
                return
            self.itemReg(driver, price_change_str=price_change_str, period=period, user_id=user_id)
        finally:
            self._safe_quit_driver(driver)

    def fileWrite(self, item_list, user_id=None):
        uid = user_id if user_id is not None else self.ui.inputID.get()
        try:
            with open(self.filePath, mode='w', encoding='utf-8') as f:
                json.dump({uid: item_list}, f, ensure_ascii=False, indent=4)
            logging.info(f"아이템 목록을 {self.filePath}에 저장 (백업).")
            self.backup_updated.emit()
        except Exception as e:
            logging.error(f"{self.filePath} 파일 저장 오류: {e}")

    def auctionCancel(self, driver, user_id=None):
        logging.info("아이템 판매 취소 시작.")
        canceled_items = []
        failed_cancel = []
        for item_no in list(self.itemList):
            try:
                driver.get(f'http://sell3.auction.co.kr/SellBasic/Popup/DelistAuctionItem.aspx?itemNo={item_no}')
                wait = WebDriverWait(driver, 10)
                self._wait_until(wait, EC.presence_of_element_located, 'CANCEL_POPUP.reason_textarea').send_keys("끌어올림")
                self._wait_until(wait, EC.element_to_be_clickable, 'CANCEL_POPUP.submit_button').click()
                self._wait_until(wait, EC.element_to_be_clickable, 'CANCEL_POPUP.confirm_button').click()
                canceled_items.append(item_no)
                logging.info(f"  > 아이템 취소 성공: {item_no}")
            except Exception as e:
                failed_cancel.append(item_no)
                logging.error(f"아이템 {item_no} 취소 오류: {e}")

        self.itemList = canceled_items
        if canceled_items:
            self.fileWrite(canceled_items, user_id=user_id)
        else:
            self.clear_pending_backup()

        if failed_cancel:
            logging.warning(
                f"취소 실패 {len(failed_cancel)}건은 중복 등록 방지를 위해 재등록에서 제외됩니다: {', '.join(failed_cancel[:10])}"
            )

    def itemNoExclude(self, driver, user_id=None):
        logging.info("낙찰된 아이템 제외 작업을 시작합니다.")
        biddable_items = list(filter(lambda item: self._is_biddable(driver, item), self.itemList))
        for item in biddable_items:
            self.itemList.remove(item)
            logging.warning(f"  > 낙찰된 아이템 제외: {item}")
        self.fileWrite(self.itemList, user_id=user_id)

    def _is_biddable(self, driver, item_no):
        try:
            driver.get(f'https://itempage.auction.co.kr/DetailView.aspx?ItemNo={item_no}')
            bidding_count_text = self._wait_until(
                WebDriverWait(driver, 10), EC.presence_of_element_located, 'ITEM_PAGE.bid_count'
            ).text.strip()
            return int(bidding_count_text.replace(',', '')) > 0
        except Exception as e:
            logging.error(f"아이템 {item_no} 낙찰 정보 확인 오류: {e}")
            return False

    def itemReg(self, driver, price_change_str=None, period=None, user_id=None):
        items_to_register = list(self.itemList)
        logging.info(f"아이템 재등록을 시작합니다 (대상: {len(items_to_register)}개)")

        if price_change_str is None:
            price_change_str = self.ui.inputChangePrice.get()
        if period is None:
            period = self.ui.period_radio.get()

        price_change = 0
        if price_change_str:
            price_change = int(price_change_str)

        end_hour = str(self.item_reg_options.get('end_hour', '00'))
        end_min = str(self.item_reg_options.get('end_min', '00'))
        shipping_type = str(self.item_reg_options.get('shipping_type', '2'))
        shipping_price = str(self.item_reg_options.get('shipping_price', '3000'))

        succeeded = []
        failed = []

        for item_no in items_to_register:
            try:
                driver.get(f'http://sell3.auction.co.kr/SellBasic/SellBasicDetail.aspx?htxtCopyItemNo={item_no}')
                wait = WebDriverWait(driver, 5)
                sel = self._wait_until(wait, EC.presence_of_element_located, 'ITEM_DETAIL.shipping_info_container')
                driver.execute_script("arguments[0].removeAttribute('class'); return arguments[0];", sel)
                self._wait_until(wait, EC.element_to_be_clickable, 'ITEM_DETAIL.period_radio', period=period).click()
                hour_input = self._wait_until(wait, EC.presence_of_element_located, 'ITEM_DETAIL.end_hour_input')
                hour_input.clear()
                hour_input.send_keys(end_hour)
                min_input = self._wait_until(wait, EC.presence_of_element_located, 'ITEM_DETAIL.end_min_input')
                min_input.clear()
                min_input.send_keys(end_min)
                self._wait_until(wait, EC.element_to_be_clickable, 'ITEM_DETAIL.door_to_door_checkbox').click()

                if price_change_str:
                    start_price_elem = self._wait_until(
                        wait, EC.presence_of_element_located, 'ITEM_DETAIL.start_price_input'
                    )
                    current_price = int(start_price_elem.get_attribute('value').replace(',', ''))
                    start_price_elem.clear()
                    start_price_elem.send_keys(str(current_price + price_change))

                select_elem = self._wait_until(wait, EC.presence_of_element_located, 'ITEM_DETAIL.shipping_type_select')
                Select(select_elem).select_by_value(shipping_type)
                self._wait_until(wait, EC.presence_of_element_located, 'ITEM_DETAIL.shipping_price_input').send_keys(
                    shipping_price
                )
                self._wait_until(wait, EC.element_to_be_clickable, 'ITEM_DETAIL.add_item_button').click()
                succeeded.append(item_no)
                logging.info(f"  > 아이템 재등록 성공: {item_no}")
            except Exception as e:
                failed.append(item_no)
                logging.error(f"아이템 {item_no} 재등록 중 오류 발생: {e}")
                continue

        total_count = len(items_to_register)
        summary_lines = [
            f"총 {total_count}건 / 성공 {len(succeeded)}건 / 실패 {len(failed)}건"
        ]
        if failed:
            preview = ", ".join(str(x) for x in failed[:10])
            if len(failed) > 10:
                preview += f" 외 {len(failed) - 10}건"
            summary_lines.append(f"실패 상품번호: {preview}")
            summary_lines.append("실패한 항목은 백업 파일에 유지되어 추후 이어서 복구할 수 있습니다.")
        summary = "\n".join(summary_lines)
        logging.info(f"아이템 재등록 완료 요약: {summary.replace(chr(10), ' | ')}")
        self.info_signal.emit("작업 완료 요약", summary)

        if failed:
            self.fileWrite(failed, user_id=user_id)
        else:
            self.clear_pending_backup()
