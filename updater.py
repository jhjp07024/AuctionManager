import sys
import os
import time
import requests
import subprocess
import psutil

def show_error(message):
    """ 간단한 오류 메시지를 파일로 기록 """
    with open("updater_error.log", "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} - {message}\n")

def main():
    download_path = None
    old_exe_path = None
    exe_path = None
    moved_to_old = False

    try:
        if len(sys.argv) != 5:
            show_error(f"잘못된 인자: {sys.argv}")
            return

        pid_to_wait = int(sys.argv[1])
        download_url = sys.argv[2]
        exe_path = sys.argv[3]
        exe_dir = sys.argv[4]

        # 1. 메인 프로세스가 종료될 때까지 대기
        try:
            if psutil.pid_exists(pid_to_wait):
                p = psutil.Process(pid_to_wait)
                p.wait(timeout=10) # 최대 10초 대기
        except psutil.NoSuchProcess:
            pass # 이미 종료된 경우
        except Exception as e:
            show_error(f"프로세스 대기 중 오류: {e}")
            time.sleep(2) # 안전을 위해 잠시 대기

        # 2. 새 버전 다운로드
        new_exe_name = os.path.basename(exe_path)
        download_path = os.path.join(exe_dir, f"{new_exe_name}.new")

        with requests.get(download_url, stream=True, timeout=30) as response:
            response.raise_for_status() # 오류가 있으면 예외 발생

            with open(download_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)

        if not os.path.exists(download_path) or os.path.getsize(download_path) == 0:
            raise ValueError("다운로드된 파일 크기가 0바이트입니다.")

        # 3. 기존 파일을 .old로 바꾸고 새 파일로 교체
        old_exe_path = f"{exe_path}.old"
        if os.path.exists(old_exe_path):
            os.remove(old_exe_path)

        os.rename(exe_path, old_exe_path)
        moved_to_old = True
        os.rename(download_path, exe_path)

        # 4. 새 프로그램 실행 (PyInstaller 부모 환경변수 상속 제거)
        clean_env = {
            k: v for k, v in os.environ.items()
            if not k.upper().startswith(('_PYI_', '_MEIPASS', 'PYTHON'))
        }
        subprocess.Popen([exe_path], env=clean_env)

    except Exception as e:
        show_error(f"업데이트 실패: {e}")
        # 임시 다운로드 파일(.new) 정리
        if download_path and os.path.exists(download_path):
            try:
                os.remove(download_path)
            except OSError as cleanup_err:
                show_error(f"임시 파일 삭제 실패: {cleanup_err}")
        # 실패 시 .old -> 원본 안전 복구 시도
        if moved_to_old and old_exe_path and exe_path and os.path.exists(old_exe_path):
            try:
                os.replace(old_exe_path, exe_path)
            except OSError as restore_err:
                show_error(f"원본 복구 실패: {restore_err}")

if __name__ == "__main__":
    main()
