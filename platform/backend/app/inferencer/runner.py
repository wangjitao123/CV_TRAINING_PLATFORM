"""inferencer 容器入口。"""
import time
from app.core.db import init_db
from app.inferencer.manager import Manager


def main():
    print("🛰  Inferencer 启动")
    # 等 DB 就绪
    for _ in range(30):
        try:
            init_db()
            break
        except Exception as e:
            print(f"等 DB: {e}")
            time.sleep(2)

    Manager().loop()


if __name__ == "__main__":
    main()

