---
name: selector-maintenance
description: >-
  옥션 웹 페이지 구조 변경 시 selectors.ini와 logic.py의 Selenium 선택자를
  안전하게 점검·수정하는 절차. 선택자 오류나 TimeoutException/NoSuchElementException 해결 시 사용한다.
---

# Selector Maintenance Runbook

## When to Use
- 옥션(`auction.co.kr`, `sell3.auction.co.kr`) UI 개편으로 `TimeoutException` 또는 `NoSuchElementException`이 발생할 때
- `selectors.ini`에 새 선택자를 추가하거나 기존 선택자를 교체할 때

## Procedure
1. **키 확인**: `selectors.ini`와 `logic.py`의 `_wait_until` / `_wait_and_find_elements` 호출 키(`SECTION.key`)를 대조한다.
2. **형식 준수**: 모든 값은 `id:<값>`, `css:<값>`, `xpath:<값>` 형식이어야 한다.
3. **동적 플레이스홀더 확인**:
   - `ITEM_LIST.bidding_status`, `expire_date`, `stop_selling_link`, `re_register_c_link`, `re_register_f_link`: `{row}` 포함 여부 확인
   - `ITEM_DETAIL.period_radio`: `{period}` (`0`=3일, `1`=5일, `2`=7일) 포함 여부 확인
4. **하드코딩 점검**: `logic.py` 내부의 직접 `find_element(By.CSS_SELECTOR/XPATH, ...)` 호출(예: `reReg` 루프)도 함께 확인한다.
5. **문법 및 파싱 검증**:
   ```powershell
   python -c "import configparser; c=configparser.ConfigParser(); c.read('selectors.ini', encoding='utf-8'); print({s: len(c.items(s)) for s in c.sections()})"
   ```
