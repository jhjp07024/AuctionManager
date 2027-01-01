---
description: AuctionManager 프로젝트 전역 규칙, 기능별 에이전트 라우팅 및 토큰 최적화 가이드
---

# AuctionManager Project Guide

Windows용 옥션(`auction.co.kr`) 경매 상품 자동 재등록/복구 PySide6 데스크톱 앱.

## File Map (불필요한 전체 파일 읽기 금지)
- `main_pyside.py`: 진입점, `MainApplication`(업데이트/로그인), `MainController`(시그널/테마/QThread/하트비트)
- `ui_pyside.py`, `login_ui.py`: PySide6 메인 창·로그인 창·`UIVariableAdapter`
- `light_theme.qss`, `dark_theme.qss`: 라이트/다크 QSS 스타일시트
- `logic.py`: `AuctionLogic` (Selenium + `undetected_chromedriver`, `APScheduler`, 취소/재등록/만료/에러복구)
- `selectors.ini`: Selenium 선택자(`id:`, `css:`, `xpath:`)
- `database.py`: MariaDB(`PyMySQL`) 인증, 2분 하트비트 동시접속 제어, 옥션 계정 CRUD
- `updater.py`: GitHub Releases `.exe` 다운로드 및 교체 스크립트
- `config.ini`, `requirements.txt`: 앱 설정·버전 및 Python 의존성

## Domain Agent Routing
작업 영역에 맞는 전문 에이전트(`.agents/agents/`)를 우선 위임한다.
- **웹 자동화/선택자/스케줄러** (`logic.py`, `selectors.ini`) → `selenium-automation`
- **UI/레이아웃/QSS 테마** (`ui_pyside.py`, `login_ui.py`, `*.qss`) → `pyside-ui` (`flash`)
- **DB/인증/보안** (`database.py`, 로그인·하트비트) → `db-auth`
- **업데이터/빌드/의존성** (`updater.py`, `requirements.txt`, 버전) → `release-updater` (`flash`)
- **변경 후 빠른 검증/보안·스레드 점검** → `code-reviewer` (`flash`, 읽기 전용)

## Token Optimization Rules
1. **범위 지정 읽기**: 파일 전체를 습관적으로 읽지 말고, 위 File Map을 참고해 관련 파일만, 대용량 수정 시 `StartLine`/`EndLine`으로 필요한 구간만 읽는다.
2. **배치 호출**: 독립적인 파일 읽기·편집·명령은 한 턴에 병렬 호출한다.
3. **경량 작업 위임**: UI/QSS 수정, 패키징, 정적 리뷰처럼 추론 부담이 낮은 작업은 `flash` 티어 에이전트에 위임한다.
4. **온디맨드 스킬 활용**: 선택자 교체 절차는 `selector-maintenance`, 배포 체크는 `release-packaging` 스킬을 필요 시에만 로드한다.
5. **간결한 출력**: 코드 수정 시 변경된 핵심 라인과 검증 결과만 요약하고, 이미 읽은 파일 내용을 장황하게 반복하지 않는다.

## Critical Guardrails
- **Qt 스레드 안전성**: `QThread`/`APScheduler` 워커에서 `QMessageBox`나 위젯 메서드를 직접 호출하지 말고 Qt 시그널/슬롯으로 메인 스레드에 전달한다.
- **보안**: `database.py` 및 `config.ini`의 자격증명·계정 정보를 로그·응답·커밋에 추가 노출하지 않는다.
- **Windows 환경**: PowerShell 5.1 기준 명령을 사용하고, 경로 하드코딩(`D:/itemList.txt` 등)을 새로 추가하지 않는다.
