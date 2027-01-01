---
name: release-packaging
description: >-
  AuctionManager 새 버전 릴리스 전 버전 동기화, requirements.txt 검증,
  PyInstaller 패키징 및 updater.py 호환성 점검 체크리스트. 빌드·배포 작업 시 사용한다.
---

# Release Packaging Checklist

## Pre-Release Checks
1. **버전 업데이트**: `config.ini`의 `[VERSION] current_version`과 GitHub 릴리스 태그(`vX.Y.Z`)가 일치하는지 확인한다.
2. **의존성 점검**: `main_pyside.py`, `ui_pyside.py`, `login_ui.py`, `logic.py`, `database.py`, `updater.py`의 외부 import가 모두 `requirements.txt`에 있는지 확인한다(`psutil` 포함 여부 필수 확인).
3. **보안 점검**:
   - `database.py`에 운영 비밀번호가 평문으로 노출되어 있지 않은지 확인한다.
   - `config.ini`에 개인 계정 ID 목록이나 특정 PC 전용 경로(`D:/itemList.txt`)가 남아있지 않은지 확인한다.
4. **업데이터 호환성**:
   - `main_pyside.py`의 `GITHUB_REPO`가 올바른 저장소인지 확인한다.
   - `frozen`(`.exe`) 환경에서 `updater.py` 실행 방식이 `sys.executable` 자기 호출 문제를 일으키지 않는지 확인한다.
5. **문법 일괄 검증**:
   ```powershell
   python -m py_compile main_pyside.py ui_pyside.py login_ui.py logic.py database.py updater.py
   ```
