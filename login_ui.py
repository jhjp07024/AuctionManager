# login_ui.py
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QMessageBox, QApplication, QGridLayout
)
from PySide6.QtCore import Qt # QPoint는 mousePressEvent에서 사용 안하므로 제거

# qtawesome 및 관련 아이콘 설정 제거
# from PySide6.QtGui import QColor # QColor는 QGraphicsDropShadowEffect 제거로 필요 없음
# import qtawesome as qta 

class LoginWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Auction Manager - 로그인")
        self.setFixedSize(320, 180) # 기본 창 크기로 조정
        # 모든 커스텀 창 속성 제거
        # self.setWindowFlag(Qt.FramelessWindowHint)
        # self.setAttribute(Qt.WA_TranslucentBackground)
        # self.setObjectName("loginWindow")

        # --- 위젯 생성 ---
        # 모든 디자인 관련 위젯 제거
        # self.app_icon_label = QLabel()
        # self.app_title_label = QLabel("Auction Manager")
        # self.app_title_label.setObjectName("appTitle")

        self.username_label = QLabel("아이디:")
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("사용자 아이디")
        # self.username_input.setObjectName("inputField") # 제거

        self.password_label = QLabel("비밀번호:")
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("비밀번호")
        self.password_input.setEchoMode(QLineEdit.Password)
        # self.password_input.setObjectName("inputField") # 제거

        self.error_label = QLabel()
        # self.error_label.setObjectName("errorLabel") # 제거
        self.error_label.setAlignment(Qt.AlignCenter)
        self.error_label.hide()

        self.login_button = QPushButton("로그인")
        # self.login_button.setObjectName("primaryButton") # 제거
        self.signup_button = QPushButton("회원가입")
        # self.signup_button.setObjectName("linkButton") # 제거

        # --- 레이아웃 설정 ---
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(10) # 간격 조정

        # 아이디 입력 레이아웃
        username_layout = QHBoxLayout()
        # username_layout.addWidget(self.username_icon) # 제거
        username_layout.addWidget(self.username_label)
        username_layout.addWidget(self.username_input)
        main_layout.addLayout(username_layout)

        # 비밀번호 입력 레이아웃
        password_layout = QHBoxLayout()
        # password_layout.addWidget(self.password_icon) # 제거
        password_layout.addWidget(self.password_label)
        password_layout.addWidget(self.password_input)
        main_layout.addLayout(password_layout)

        main_layout.addWidget(self.error_label)
        main_layout.addSpacing(10)

        # 버튼 레이아웃
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        button_layout.addWidget(self.signup_button)
        button_layout.addWidget(self.login_button)
        main_layout.addLayout(button_layout)

        # --- 시그널 연결 ---
        self.username_input.returnPressed.connect(self.password_input.setFocus)
        self.password_input.returnPressed.connect(self.login_button.click)
        self.username_input.textChanged.connect(self.clear_error)
        self.password_input.textChanged.connect(self.clear_error)

        # --- 페이드 애니메이션 및 마우스 이벤트 제거 ---
        # self.opacity_effect = QGraphicsOpacityEffect(self)
        # self.setGraphicsEffect(self.opacity_effect)
        # self.animation = QPropertyAnimation(self.opacity_effect, b"opacity")
        # self.animation.setDuration(300)
        # self.animation.setEasingCurve(QEasingCurve.InOutQuad)
        # self.drag_position = None

    def get_credentials(self): return self.username_input.text().strip(), self.password_input.text()
    def show_error(self, message): self.error_label.setText(message); self.error_label.show()
    def clear_error(self): self.error_label.hide()
    def show_message_popup(self, title, message, is_error=True):
        msg_box = QMessageBox(self); msg_box.setWindowTitle(title); msg_box.setText(message)
        msg_box.setIcon(QMessageBox.Warning if is_error else QMessageBox.Information); msg_box.exec()

    # --- show/fade_out 메소드 기본 동작으로 복귀 ---
    def show(self):
        super().show()

    def fade_out(self): # fade_out은 이제 close()와 동일하게 동작
        self.close()

    # --- 마우스 이벤트 제거 ---
    # def mousePressEvent(self, event): ...
    # def mouseMoveEvent(self, event): ...
    # def mouseReleaseEvent(self, event): ...

# 테스트용 코드
if __name__ == '__main__':
    import sys
    app = QApplication(sys.argv)
    window = LoginWindow()
    window.show()
    sys.exit(app.exec())
