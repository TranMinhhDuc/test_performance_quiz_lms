import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock
from typing import Dict, Optional

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException


import os
import shutil
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

from webdriver_manager.chrome import ChromeDriverManager
from webdriver_manager.core.os_manager import ChromeType

# ===================== CẤU HÌNH =====================
BASE_URL = "http://192.168.30.176:8017"
SUB_URL = [
    "/web/login",
    "/slides/test1-31",
    "/slides/slide/1-200?fullscreen=1#",
    "/slides/slide/1-202?fullscreen=1#",
]

# Đáp án theo thứ tự 2 slide quiz
ANSWER_VALUE = [
    ["khanh odoo"],        # cho 1-200
    ["2", "9", "lms"],     # cho 1-202
]

# ===================== BIẾN DÙNG CHUNG =====================
total_users_pass = 0
total_lock = Lock()

# ===================== HÀM TRỢ GIÚP =====================
def build_users(start_user: int, end_user: int) -> Dict[str, str]:
    """Tạo dict {username: password} | lấy cả user cuối (bao gồm end_user)."""
    return {f"hv{i}": f"hv{i}" for i in range(start_user, end_user + 1)}

def find_chrome_binary() -> Optional[str]:
    """
    Tự dò vị trí Chrome/Chromium phổ biến trên Ubuntu (kể cả snap).
    Nếu không tìm được cũng không sao: Chrome mặc định trên PATH sẽ được dùng.
    """
    candidates = [
        "/usr/bin/chromedriver",
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/snap/bin/chromium",
    ]
    # Cho phép override bằng biến môi trường
    env_path = os.environ.get("CHROME_BINARY")
    if env_path and os.path.exists(env_path):
        return env_path
    for p in candidates:
        if os.path.exists(p):
            return p
    return None

def _is_executable(path: str) -> bool:
    return os.path.isfile(path) and os.access(path, os.X_OK)

def _find_chromedriver() -> str | None:
    """
    Tìm chromedriver theo thứ tự:
    1) Biến môi trường: CHROMEDRIVER / GOOGLE_CHROME_DRIVER / CHROMEWEBDRIVER
       (chấp nhận path tới file hoặc tới thư mục chứa chromedriver)
    2) Trên PATH (shutil.which)
    3) Một số vị trí phổ biến theo hệ điều hành
    """
    exe = "chromedriver.exe" if os.name == "nt" else "chromedriver"

    # 1) Env vars
    for env in ("CHROMEDRIVER", "GOOGLE_CHROME_DRIVER", "CHROMEWEBDRIVER"):
        base = os.getenv(env)
        if not base:
            continue
        candidate = base
        if not candidate.lower().endswith(exe):
            candidate = os.path.join(base, exe)
        if _is_executable(candidate):
            return candidate

    # 2) PATH
    which = shutil.which("chromedriver")
    if which:
        return which

    # 3) Common locations
    candidates = [
        "/usr/lib/chromium-browser/chromedriver",
        "/usr/bin/chromedriver",
        "/usr/local/bin/chromedriver",
        "./chromedriver"
    ]
    if os.name == "nt":
        program_files = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        program_files_x86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
        localapp = os.environ.get("LOCALAPPDATA", r"C:\Users\%USERNAME%\AppData\Local")
        candidates += [
            os.path.join(program_files, "Google", "Chrome", "Application", "chromedriver.exe"),
            os.path.join(program_files_x86, "Google", "Chrome", "Application", "chromedriver.exe"),
            os.path.join(localapp, "Google", "Chrome", "Application", "chromedriver.exe"),
            r"C:\WebDriver\bin\chromedriver.exe",
        ]

    for c in candidates:
        if _is_executable(c):
            return c

    return None

def make_driver(fallback_to_manager: bool = True) -> webdriver.Chrome:
    opts = Options()
    # Các flag của bạn
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--window-size=1366,768")
    opts.add_argument("--lang=vi-VN")
    opts.add_argument("--disable-features=TranslateUI")
    opts.add_argument("--disable-infobars")
    opts.add_argument("--disable-notifications")

    path = _find_chromedriver()
    if path:
        service = Service(path)
        return webdriver.Chrome(service=service, options=opts)

    if fallback_to_manager:
        # Cho Selenium Manager tự xử lý nếu không tìm thấy binary
        return webdriver.Chrome(options=opts)

    raise FileNotFoundError(
        "Không tìm thấy chromedriver. Hãy cài chromedriver hoặc đặt biến môi trường "
        "CHROMEDRIVER/CHROMEWEBDRIVER tới file (hoặc thư mục chứa) chromedriver."
    )

def wait_click_xpath(wait: WebDriverWait, xpath: str):
    el = wait.until(EC.element_to_be_clickable((By.XPATH, xpath)))
    el.click()
    return el

# ===================== NGHIỆP VỤ =====================
def answer_task(driver: webdriver.Chrome, username: str) -> bool:
    wait = WebDriverWait(driver, 20)

    # Vào trang “test”
    driver.get(BASE_URL + SUB_URL[1])
    print(f"[>] {username} đã vào: {SUB_URL[1]}")
    time.sleep(2)

    # Lặp 2 slide quiz
    for idx, sub_url in enumerate(SUB_URL[2:]):
        driver.get(BASE_URL + sub_url)
        print(f"[>] {username} đã vào: {sub_url}")
        time.sleep(2)

        # Chọn đáp án cho slide hiện tại
        for ans in ANSWER_VALUE[idx]:
            ans_xpath = f"//a[contains(@class,'o_wslides_quiz_answer')][.//span[normalize-space()='{ans}']]"
            wait_click_xpath(wait, ans_xpath)

        # Nút nộp bài (dùng class để phòng UI đổi chữ)
        submit_xpath = "//button[contains(@class,'o_wslides_js_lesson_quiz_submit')]"
        wait_click_xpath(wait, submit_xpath)

        # Đợi thông báo thành công (Hoàn thành!)
        success_xpath = (
            "//div[contains(concat(' ',normalize-space(@class),' '),' alert ') "
            "and contains(concat(' ',normalize-space(@class),' '),' alert-success ')]"
            "[.//b[normalize-space()='Hoàn thành!']]"
        )
        try:
            wait.until(EC.visibility_of_element_located((By.XPATH, success_xpath)))
            print(f"[✓] {username}: Hoàn thành bài {sub_url}")
        except TimeoutException:
            print(f"[x] {username}: Không thấy xác nhận Hoàn thành ở {sub_url}")
            return False

        time.sleep(0.5)  # nghỉ nhẹ để server thở

    # Tăng biến đếm an toàn luồng
    global total_users_pass
    with total_lock:
        total_users_pass += 1
    return True

def login_task(username: str, password: str) -> bool:
    driver = None
    try:
        driver = make_driver()
        wait = WebDriverWait(driver, 20)

        driver.get(BASE_URL + SUB_URL[0])

        wait.until(EC.presence_of_element_located((By.ID, "login"))).send_keys(username)
        driver.find_element(By.ID, "password").send_keys(password)

        # Nút đăng nhập
        login_btn_xpath = "//button[contains(@class,'btn-primary')][normalize-space()='Đăng nhập']"
        wait_click_xpath(wait, login_btn_xpath)

        # Đợi 1 trong 2: dashboard hoặc alert lỗi
        try:
            wait.until(EC.any_of(
                EC.url_contains("/dashboard"),
                EC.visibility_of_element_located((By.XPATH, "//p[contains(@class,'alert-danger')]")),
            ))
        except TimeoutException:
            # Dù không khớp 2 điều kiện, vẫn tiếp tục check bên dưới
            pass

        # Nếu có cảnh báo lỗi: coi như sai mật khẩu
        err = driver.find_elements(By.XPATH, "//p[contains(@class,'alert-danger')]")
        if err:
            print(f"[!] {username} đăng nhập thất bại")
            return False

        print(f"[+] {username} đăng nhập thành công. URL: {driver.current_url}")
        return answer_task(driver, username)

    except WebDriverException as e:
        print(f"[!] {username} lỗi WebDriver: {e}")
        return False
    except Exception as e:
        print(f"[!] {username} lỗi: {e}")
        return False
    finally:
        if driver:
            driver.quit()

# ===================== MAIN =====================
if __name__ == "__main__":
    # Nhập tham số
    concurrent_user = int(input("Số lượng user mỗi lô duyệt: "))
    start_user = int(input("User đầu tiên: "))
    end_user = int(input("User cuối cùng: "))

    users = build_users(start_user, end_user)

    print("*" * 20 + " Các user được duyệt là " + "*" * 20)
    print(", ".join(users.keys()))

    # Chạy đa luồng
    results = []
    with ThreadPoolExecutor(max_workers=concurrent_user) as executor:
        futures = [executor.submit(login_task, u, p) for u, p in users.items()]
        for f in as_completed(futures):
            # Kéo exception ra ngoài thay vì nuốt
            results.append(bool(f.result()))

    print(f"\nTổng user hoàn thành: {total_users_pass}/{len(users)}")
