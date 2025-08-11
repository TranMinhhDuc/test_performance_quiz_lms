from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock
import time

BASE_URL = "http://192.168.30.176:8017"
SUB_URL = [
    "/web/login",
    "/slides/test1-31",
    "/slides/slide/1-200?fullscreen=1#",
    "/slides/slide/1-202?fullscreen=1#"
]

ANSWER_VALUE = [
    ["khanh odoo"],       # cho 1-200
    ["2", "9", "lms"]     # cho 1-202
]

# Biến đếm thread-safe
total_users_pass = 0
total_lock = Lock()

def build_users(start_user: int, end_user: int):
    """Tạo dict {username: password} | lấy cả user cuối (bao gồm end_user)."""
    return {f"hv{i}": f"hv{i}" for i in range(start_user, end_user + 1)}

def make_driver():
    chrome_options = Options()
    chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--window-size=1366,768")
    return webdriver.Chrome(options=chrome_options)

def wait_click_xpath(wait: WebDriverWait, xpath: str):
    el = wait.until(EC.element_to_be_clickable((By.XPATH, xpath)))
    el.click()
    return el

def answer_task(driver, username):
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

        # Chọn đáp án
        for ans in ANSWER_VALUE[idx]:
            ans_xpath = f"//a[contains(@class,'o_wslides_quiz_answer')][.//span[normalize-space()='{ans}']]"
            wait_click_xpath(wait, ans_xpath)

        # Nút nộp bài (dùng class thay vì text, dự phòng UI đổi chữ)
        submit_xpath = "//button[contains(@class,'o_wslides_js_lesson_quiz_submit')]"
        wait_click_xpath(wait, submit_xpath)

        # Đợi thông báo thành công (Hoàn thành!)
        success_xpath = ("//div[contains(concat(' ',normalize-space(@class),' '),' alert ') "
                         "and contains(concat(' ',normalize-space(@class),' '),' alert-success ')]"
                         "[.//b[normalize-space()='Hoàn thành!']]")
        try:
            wait.until(EC.visibility_of_element_located((By.XPATH, success_xpath)))
            print(f"[✓] {username}: Hoàn thành bài {sub_url}")
        except TimeoutException:
            print(f"[x] {username}: Không thấy xác nhận Hoàn thành ở {sub_url}")
            return False

        time.sleep(0.5)  # nho nhỏ để server thở

    # Tăng biến đếm an toàn luồng
    global total_users_pass
    with total_lock:
        total_users_pass += 1
    return True

def login_task(username, password):
    driver = make_driver()
    wait = WebDriverWait(driver, 20)
    try:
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
                EC.visibility_of_element_located((By.XPATH, "//p[contains(@class,'alert-danger')]"))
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

    except Exception as e:
        print(f"[!] {username} lỗi: {e}")
        return False
    finally:
        driver.quit()

if __name__ == "__main__":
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
