#!/usr/bin/env python3
"""
一键启动前端+后端：启动后浏览器访问 http://localhost:8000
在项目根目录执行：python start.py
"""
import sys
import time
import webbrowser

def main():
    port = 8000
    url = f"http://localhost:{port}"

    # 延迟 1.5 秒后自动打开浏览器
    def open_browser():
        time.sleep(1.5)
        webbrowser.open(url)

    import threading
    t = threading.Thread(target=open_browser, daemon=True)
    t.start()

    import uvicorn
    uvicorn.run(
        "backend:app",
        host="0.0.0.0",
        port=port,
        reload=True,
    )

if __name__ == "__main__":
    main()
