# 纸序 Word 排版工具 2.2.0

运行 python app.py 打开本机排版界面；无需连接公网。只启动服务、不打开浏览器：python app.py --serve --port 19263。退出服务可用 Ctrl+C。
测试：python -m unittest discover -v。构建单文件 Windows 版本：在此目录安装 PyInstaller 后运行 pyinstaller 纸序.spec；发布物和用户的输入输出文档不进仓库。

assets/sample.docx 是为这个源码仓库重新生成的、仅含虚构示例文字和图形的测试样章，不是历史安装包中原样章的二进制副本。可用 python tools/make_sample.py 再生成（仅该工具需要 python-docx 和 Pillow）。生产排版与测试走原有标准库代码，示例替换不改排版逻辑。web/ 只存本地界面，assets/icon.ico 为产品图标。
