# ui_pyside.py

import sys
import logging
import qtawesome as qta
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QLabel, QLineEdit, QComboBox, QPushButton, QRadioButton, QListWidget, QTextEdit, QMessageBox,
    QTabWidget, QProgressBar, QSpinBox, QInputDialog
)
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QFont, QColor


class CustomTitleBar(QWidget):
    # ... (이전과 동일) ...
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.setAutoFillBackground(True)
        self.setBackgroundRole(parent.backgroundRole())
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 0, 0)
        layout.setSpacing(10)
        self.icon_label = QLabel()
        self.icon_label.setPixmap(qta.icon('fa5s.cogs', color='#555').pixmap(14, 14))
        self.title_label = QLabel(parent.windowTitle())
        self.title_label.setObjectName("titleLabel")
        layout.addWidget(self.icon_label)
        layout.addWidget(self.title_label)
        layout.addStretch()
        self.theme_button = QPushButton(qta.icon('fa5s.moon'), "")
        self.theme_button.setObjectName("controlButton")
        self.theme_button.setFixedSize(36, 28)
        layout.addWidget(self.theme_button)
        self.minimize_button = QPushButton(qta.icon('fa5s.window-minimize'), "")
        self.maximize_button = QPushButton(qta.icon('fa5s.window-maximize'), "")
        self.close_button = QPushButton(qta.icon('fa5s.times'), "")
        self.minimize_button.setObjectName("controlButton")
        self.maximize_button.setObjectName("controlButton")
        self.close_button.setObjectName("closeButton")
        self.maximize_button.setVisible(False)
        for btn in [self.minimize_button, self.maximize_button, self.close_button]: btn.setFixedSize(36, 28)
        layout.addWidget(self.minimize_button)
        layout.addWidget(self.maximize_button)
        layout.addWidget(self.close_button)
        self.minimize_button.clicked.connect(self.parent.showMinimized)
        self.close_button.clicked.connect(self.parent.close)
        self.drag_position = None

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton: self.drag_position = event.globalPosition().toPoint() - self.parent.frameGeometry().topLeft(); event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self.drag_position: self.parent.move(
            event.globalPosition().toPoint() - self.drag_position); event.accept()

    def mouseReleaseEvent(self, event):
        self.drag_position = None
        event.accept()


class UIVariableAdapter:
    # ... (이전과 동일) ...
    def __init__(self, widget):
        self._widget = widget

    def get(self):
        if isinstance(self._widget, QLineEdit): return self._widget.text()
        if isinstance(self._widget, QComboBox): return self._widget.currentText()
        if isinstance(self._widget, list):
            for i, rb in enumerate(self._widget):
                if rb.isChecked(): return i
        return ""

    def set(self, value):
        if isinstance(self._widget, QLineEdit): self._widget.setText(value)
        if isinstance(self._widget, QComboBox): self._widget.setCurrentText(value)
        if isinstance(self._widget, list) and 0 <= value < len(self._widget):
            self._widget[value].setChecked(True)


class AuctionAppUIPySide(QWidget):
    def __init__(self, id_list):
        super().__init__()
        self.idList = id_list
        self.setWindowFlag(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self._create_widgets()
        self._apply_styles()
        self._setup_layouts()
        self._create_adapters()

    def _create_widgets(self):
        self.main_tab = QWidget()
        self.main_tab.setObjectName("mainTab")
        self.id_combo = QComboBox()
        self.id_combo.addItems(["ID를 선택하세요"] + self.idList)
        self.password_entry = QLineEdit()
        self.password_entry.setEchoMode(QLineEdit.Password)
        self.password_entry.setPlaceholderText("선택된 옥션 ID의 비밀번호")
        self.error_date_entry = QLineEdit()
        self.error_date_entry.setPlaceholderText("YYYY-MM-DD")
        self.change_price_entry = QLineEdit()
        self.change_price_entry.setPlaceholderText("예: 1000")
        self.period_radio_3 = QRadioButton("3일")
        self.period_radio_5 = QRadioButton("5일")
        self.period_radio_7 = QRadioButton("7일")
        self.period_radio_3.setChecked(True)
        self.period_radios = [self.period_radio_3, self.period_radio_5, self.period_radio_7]
        self.loop_interval_spinbox = QSpinBox()
        self.loop_interval_spinbox.setRange(1, 999)
        self.loop_interval_spinbox.setSuffix(" 분")
        self.div_loop_interval_spinbox = QSpinBox()
        self.div_loop_interval_spinbox.setRange(1, 999)
        self.div_loop_interval_spinbox.setSuffix(" 분")
        self.re_reg_button = QPushButton(qta.icon('fa5s.redo-alt'), " 재등록")
        self.expire_button = QPushButton(qta.icon('fa5s.calendar-times'), " 경매만료")
        self.repair_button = QPushButton(qta.icon('fa5s.tools'), " 에러복구")
        
        self.ListB = QListWidget()
        self.add_to_list_button = QPushButton(qta.icon('fa5s.plus-square'), " 작업 목록에 추가")
        self.clear_list_button = QPushButton(qta.icon('fa5s.trash-alt'), " 작업 목록 비우기")
        self.add_db_button = QPushButton(qta.icon('fa5s.database'), " 새 계정 등록 (DB)")
        self.del_db_button = QPushButton(qta.icon('fa5s.minus-circle'), " 선택 계정 삭제 (DB)")
        self.change_pw_button = QPushButton(qta.icon('fa5s.key'), " 비밀번호 변경")

        self.log_viewer = QTextEdit()
        self.log_viewer.setReadOnly(True)
        self.loop_button = QPushButton(qta.icon('fa5s.play'), " 연속 동작 시작")
        self.loop_button.setObjectName("primary")
        self.div_loop_button = QPushButton(qta.icon('fa5s.play-circle'), " 분할 동작 시작")
        self.div_loop_button.setObjectName("primary")
        self.stop_loop_button = QPushButton(qta.icon('fa5s.stop-circle'), " 스케줄러 중지")
        self.stop_loop_button.setObjectName("danger")
        self.stop_loop_button.setEnabled(False)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setVisible(False)
        self.controls = [
            self.id_combo, self.password_entry, self.error_date_entry, self.change_price_entry,
            self.period_radio_3, self.period_radio_5, self.period_radio_7,
            self.loop_interval_spinbox, self.div_loop_interval_spinbox,
            self.re_reg_button, self.expire_button, self.repair_button,
            self.add_to_list_button, self.clear_list_button, self.add_db_button, self.del_db_button, self.change_pw_button,
            self.loop_button, self.div_loop_button
        ]

    def _setup_layouts(self):
        self.central_widget = QWidget()
        self.central_widget.setObjectName("centralWidget")
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(10, 10, 10, 10)
        outer_layout.addWidget(self.central_widget)
        main_layout = QVBoxLayout(self.central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        self.title_bar = CustomTitleBar(self)
        main_layout.addWidget(self.title_bar)
        tabs = QTabWidget()
        main_layout.addWidget(tabs)
        main_tab_layout = QHBoxLayout(self.main_tab)
        main_tab_layout.setSpacing(16)
        main_tab_layout.setContentsMargins(20, 20, 20, 20)
        
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setSpacing(16)
        left_layout.setContentsMargins(0, 0, 0, 0)
        
        account_group = QGroupBox("옥션 계정 정보")
        account_grid = QGridLayout(account_group)
        account_grid.addWidget(QLabel("아이디"), 0, 0)
        account_grid.addWidget(self.id_combo, 0, 1)
        account_grid.addWidget(QLabel("비밀번호"), 1, 0)
        account_grid.addWidget(self.password_entry, 1, 1)
        account_grid.setColumnStretch(1, 1)

        db_manage_group = QGroupBox("계정 관리 (DB)")
        db_manage_layout = QGridLayout(db_manage_group)
        db_manage_layout.addWidget(self.add_db_button, 0, 0)
        db_manage_layout.addWidget(self.del_db_button, 0, 1)
        db_manage_layout.addWidget(self.change_pw_button, 1, 0, 1, 2)
        
        options_group = QGroupBox("실행 옵션")
        options_grid = QGridLayout(options_group)
        options_grid.addWidget(QLabel("오류 발생일"), 0, 0); options_grid.addWidget(self.error_date_entry, 0, 1)
        options_grid.addWidget(QLabel("가격 변경액"), 1, 0); options_grid.addWidget(self.change_price_entry, 1, 1)
        period_radio_layout = QHBoxLayout(); period_radio_layout.addStretch()
        period_radio_layout.addWidget(self.period_radio_3); period_radio_layout.addWidget(self.period_radio_5); period_radio_layout.addWidget(self.period_radio_7)
        options_grid.addWidget(QLabel("경매 기간"), 2, 0); options_grid.addLayout(period_radio_layout, 2, 1)
        options_grid.addWidget(QLabel("연속 간격"), 3, 0); options_grid.addWidget(self.loop_interval_spinbox, 3, 1)
        options_grid.addWidget(QLabel("분할 간격"), 4, 0); options_grid.addWidget(self.div_loop_interval_spinbox, 4, 1)
        options_grid.setColumnStretch(1, 1)

        actions_layout = QHBoxLayout()
        actions_layout.addWidget(self.re_reg_button)
        actions_layout.addWidget(self.expire_button)
        actions_layout.addWidget(self.repair_button)
        
        left_layout.addWidget(account_group)
        left_layout.addWidget(db_manage_group)
        left_layout.addWidget(options_group)
        left_layout.addLayout(actions_layout)
        left_layout.addStretch(1)

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setSpacing(16)

        list_group = QGroupBox("작업 대상 계정 목록")
        list_layout = QVBoxLayout(list_group)
        list_layout.addWidget(self.ListB, 1)
        list_button_layout = QHBoxLayout()
        list_button_layout.addWidget(self.add_to_list_button)
        list_button_layout.addWidget(self.clear_list_button)
        list_layout.addLayout(list_button_layout)
        
        right_layout.addWidget(list_group)
        right_layout.addStretch(1)
        right_layout.addWidget(self.progress_bar)
        right_layout.addWidget(self.loop_button)
        right_layout.addWidget(self.div_loop_button)
        right_layout.addWidget(self.stop_loop_button)
        right_layout.addStretch(1)
        
        footer_label = QLabel("Designed by 프레이져")
        footer_label.setObjectName("footerLabel")
        footer_label.setAlignment(Qt.AlignRight)
        right_layout.addWidget(footer_label)
        
        main_tab_layout.addWidget(left_panel, 1)
        main_tab_layout.addWidget(right_panel, 1)
        
        log_tab = QWidget()
        log_layout = QVBoxLayout(log_tab)
        log_layout.addWidget(self.log_viewer)
        tabs.addTab(self.main_tab, "메인")
        tabs.addTab(log_tab, "실시간 로그")

    def _apply_styles(self):
        self.setWindowTitle("Auction Manager")
        self.setMinimumSize(960, 620)
        self.setFont(QFont("Malgun Gothic", 9))

    def apply_stylesheet(self, qss):
        self.setStyleSheet(qss)

    def _create_adapters(self):
        self.inputID = UIVariableAdapter(self.id_combo)
        self.inputPassword = UIVariableAdapter(self.password_entry)
        self.inputErrorDate = UIVariableAdapter(self.error_date_entry)
        self.inputChangePrice = UIVariableAdapter(self.change_price_entry)
        self.period_radio = UIVariableAdapter(self.period_radios)

    def get_loop_interval(self): return self.loop_interval_spinbox.value()
    def get_div_loop_interval(self): return self.div_loop_interval_spinbox.value()
    def set_controls_enabled(self, enabled):
        for control in self.controls: control.setEnabled(enabled)
        self.progress_bar.setVisible(not enabled)

    def set_scheduler_running(self, running: bool):
        """스케줄러 실행 상태에 따라 동작 버튼·간격 스핀박스와 중지 버튼을 전환한다."""
        scheduler_targets = (
            self.loop_button,
            self.div_loop_button,
            self.re_reg_button,
            self.expire_button,
            self.repair_button,
            self.loop_interval_spinbox,
            self.div_loop_interval_spinbox,
        )
        for widget in scheduler_targets:
            widget.setEnabled(not running)
        self.stop_loop_button.setEnabled(running)

    def show_error_message(self, title, message): QMessageBox.critical(self, title, message)
    def show_info_message(self, title, message): QMessageBox.information(self, title, message)

    def append_log(self, message, level):
        if level == logging.WARNING: color = QColor(255, 193, 7)
        elif level >= logging.ERROR: color = QColor(220, 53, 69)
        else: color = self.palette().color(self.foregroundRole())
        self.log_viewer.setTextColor(color)
        self.log_viewer.append(message.strip())
        self.log_viewer.verticalScrollBar().setValue(self.log_viewer.verticalScrollBar().maximum())

    def get_new_account_info(self):
        dialog = QInputDialog(self)
        dialog.setWindowTitle("새 옥션 계정 등록")
        dialog.setLabelText("새로 등록할 옥션 아이디를 입력하세요:")
        dialog.setTextEchoMode(QLineEdit.Normal)
        ok = dialog.exec()
        auction_id = dialog.textValue()
        if ok and auction_id:
            dialog.setLabelText(f"'{auction_id}'의 비밀번호를 입력하세요:")
            dialog.setTextEchoMode(QLineEdit.Password)
            ok = dialog.exec()
            auction_password = dialog.textValue()
            if ok: return auction_id, auction_password
        return None, None

    def get_password_change_info(self):
        """비밀번호 변경 정보를 입력받는 대화상자를 띄웁니다."""
        old_pw, ok1 = QInputDialog.getText(self, "비밀번호 변경", "현재 비밀번호를 입력하세요:", QLineEdit.Password)
        if not ok1: return None, None, None

        new_pw, ok2 = QInputDialog.getText(self, "비밀번호 변경", "새 비밀번호를 입력하세요:", QLineEdit.Password)
        if not ok2: return None, None, None

        confirm_pw, ok3 = QInputDialog.getText(self, "비밀번호 변경", "새 비밀번호를 다시 한번 입력하세요:", QLineEdit.Password)
        if not ok3: return None, None, None

        if new_pw != confirm_pw:
            self.show_error_message("입력 오류", "새 비밀번호가 일치하지 않습니다.")
            return None, None, None
            
        return old_pw, new_pw, confirm_pw
